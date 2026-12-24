"""Send recorded runs to Sentry: SENTRY_DSN=... python -m signer.send 1.0 1.1

The spans were written by the SDK while the agent worked. This only posts them, with their own ids and times."""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import sentry_sdk
from sentry_sdk.envelope import Envelope, Item, PayloadRef

RESULTS = Path(__file__).resolve().parent.parent / "results"


def envelopes(spans: list[dict], public_key: str):
    """One envelope per trace, the way the SDK packs them."""
    traces = defaultdict(list)
    for span in spans:
        traces[span["trace_id"]].append(span)
    for trace_id, own in traces.items():
        headers = {"sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "trace": {"trace_id": trace_id, "public_key": public_key}}
        item = Item(type="span", content_type="application/vnd.sentry.items.span.v2+json", headers={"item_count": len(own)}, payload=PayloadRef(json={"version": 2, "items": own}))
        yield Envelope(headers=headers, items=[item])


def main() -> None:
    dsn = os.environ.get("SENTRY_DSN")
    if not dsn:
        sys.exit("Set SENTRY_DSN first.")
    sentry_sdk.init(dsn=dsn, default_integrations=False)
    client = sentry_sdk.get_client()
    for version in sys.argv[1:]:
        spans = [json.loads(line) for line in (RESULTS / f"spans-{version}.jsonl").read_text().splitlines()]
        packed = list(envelopes(spans, client.parsed_dsn.public_key))
        for envelope in packed:
            client.transport.capture_envelope(envelope)
            client.flush(timeout=30)
        print(f"{version}: {len(spans)} spans in {len(packed)} traces")


if __name__ == "__main__":
    main()
