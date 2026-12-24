"""Recorded traces must reach Sentry in the same form as live ones."""
import gzip
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from sentry_sdk.envelope import Envelope

from signer import send

ROOT = Path(__file__).resolve().parent.parent
LIVE = """
import sys
from pathlib import Path
from signer import tracing
tracing.setup("test", Path(sys.argv[1]))
for number in range(2):
    with tracing.agent_run(f"talk-{number}", "Do you sign?", {"signer.case": "x"}):
        with tracing.tool_call("simulate", "1", "{}") as span:
            span.set_attribute("gen_ai.tool.call.result", "{}")
import sentry_sdk
sentry_sdk.flush()
"""


@pytest.fixture
def sentry():
    got = []

    class Door(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            got.append(Envelope.deserialize(gzip.decompress(body) if self.headers.get("Content-Encoding") == "gzip" else body))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Door)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://public@127.0.0.1:{server.server_port}/1", got
    server.shutdown()


def spans_in(envelopes):
    found = {}
    for envelope in envelopes:
        for item in envelope.items:
            if item.headers.get("type") != "span":
                continue
            assert item.headers["content_type"] == "application/vnd.sentry.items.span.v2+json"
            body = json.loads(item.get_bytes())
            assert body["version"] == 2 and item.headers["item_count"] == len(body["items"])
            assert {span["trace_id"] for span in body["items"]} == {envelope.headers["trace"]["trace_id"]}
            assert envelope.headers["trace"]["public_key"] == "public"
            found |= {span["span_id"]: span for span in body["items"]}
    return found


def test_a_recorded_trace_arrives_like_a_live_one(sentry, tmp_path, monkeypatch):
    dsn, got = sentry
    subprocess.run([sys.executable, "-c", LIVE, str(tmp_path / "spans-test.jsonl")], cwd=ROOT, env=os.environ | {"SENTRY_DSN": dsn, "NO_PROXY": "127.0.0.1"}, check=True, timeout=40)
    live = spans_in(got)
    assert len(live) == 4
    got.clear()
    monkeypatch.setattr(send, "RESULTS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["send", "test"])
    monkeypatch.setenv("SENTRY_DSN", dsn)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    send.main()
    assert spans_in(got) == live


def test_no_trace_says_where_the_program_lives(tmp_path):
    subprocess.run([sys.executable, "-c", LIVE, str(tmp_path / "spans-test.jsonl"), "--from=/home/somebody"], cwd=ROOT, env={k: v for k, v in os.environ.items() if k != "SENTRY_DSN"}, check=True, timeout=40)
    written = (tmp_path / "spans-test.jsonl").read_text()
    assert "Do you sign?" in written
    assert "/home/somebody" not in written and str(tmp_path) not in written


def test_the_published_traces_hold_no_local_path():
    for file in (ROOT / "results").glob("spans-*.jsonl"):
        assert "/home/" not in file.read_text() and "process.command" not in file.read_text(), file.name
