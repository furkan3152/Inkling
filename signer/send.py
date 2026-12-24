"""Send recorded runs to Sentry: SENTRY_DSN=... python -m signer.send 1.0 1.1

The spans were written by the SDK while the agent worked. This only posts them, with their own ids and times."""
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sentry_sdk.envelope import Envelope, Item, PayloadRef
from sentry_sdk.utils import Dsn

RESULTS = Path(__file__).resolve().parent.parent / "results"
KEPT_DAYS = 30  # Sentry drops spans older than this without telling the sender


def envelopes(spans: list[dict], public_key: str):
    """One envelope per trace, the way the SDK packs them."""
    traces = defaultdict(list)
    for span in spans:
        traces[span["trace_id"]].append(span)
    for trace_id, own in traces.items():
        headers = {"sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "trace": {"trace_id": trace_id, "public_key": public_key}}
        item = Item(type="span", content_type="application/vnd.sentry.items.span.v2+json", headers={"item_count": len(own)}, payload=PayloadRef(json={"version": 2, "items": own}))
        yield Envelope(headers=headers, items=[item])


def post(envelope: Envelope, dsn: Dsn) -> None:
    """Every trace is confirmed by the server, or the program stops."""
    auth = dsn.to_auth("second-signer.send/1")
    headers = {"content-type": "application/x-sentry-envelope", "content-encoding": "gzip", "x-sentry-auth": auth.to_header(), "user-agent": "second-signer.send/1"}
    for _ in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(auth.get_api_url(), gzip.compress(envelope.serialize()), headers), timeout=30):
                return
        except urllib.error.HTTPError as error:
            if error.code != 429:
                sys.exit(f"Sentry refused a trace: HTTP {error.code}. Nothing after it was sent.")
            time.sleep(min(float(error.headers.get("Retry-After") or 10), 120))
    sys.exit("Sentry keeps asking to slow down. Nothing after this trace was sent.")


def main() -> None:
    if not os.environ.get("SENTRY_DSN"):
        sys.exit("Set SENTRY_DSN first.")
    dsn = Dsn(os.environ["SENTRY_DSN"])
    for version in sys.argv[1:]:
        spans = [json.loads(line) for line in (RESULTS / f"spans-{version}.jsonl").read_text().splitlines()]
        if min(span["start_timestamp"] for span in spans) < time.time() - KEPT_DAYS * 86400:
            sys.exit(f"The spans of {version} are older than {KEPT_DAYS} days, and Sentry would drop them. Run the agent again for fresh ones.")
        packed = list(envelopes(spans, dsn.public_key))
        for envelope in packed:
            post(envelope, dsn)
        print(f"{version}: Sentry took {len(spans)} spans in {len(packed)} traces")


if __name__ == "__main__":
    main()
