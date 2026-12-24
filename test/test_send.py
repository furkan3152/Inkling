"""Recorded traces must reach Sentry in the same form as live ones."""
import gzip
import json
import os
import subprocess
import sys
import threading
import time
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


class Inbox(list):
    """What a server accepted. `answers` holds the codes it gives before it starts to accept."""


@pytest.fixture
def sentry():
    got, answers = Inbox(), []
    got.answers = answers

    class Door(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            got.append(Envelope.deserialize(gzip.decompress(body) if self.headers.get("Content-Encoding") == "gzip" else body))
            code = answers.pop(0) if answers else 200
            if code != 200:
                got.pop()
            self.send_response(code)
            self.send_header("Retry-After", "0.05")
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


@pytest.fixture
def one_recorded_trace(sentry, tmp_path, monkeypatch):
    dsn, got = sentry
    span = {"trace_id": "a" * 32, "span_id": "b" * 16, "name": "chat m", "start_timestamp": time.time() - 60}
    (tmp_path / "spans-test.jsonl").write_text(json.dumps(span))
    monkeypatch.setattr(send, "RESULTS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["send", "test"])
    monkeypatch.setenv("SENTRY_DSN", dsn)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    return got, tmp_path / "spans-test.jsonl", span


def test_a_busy_server_gets_the_trace_again(one_recorded_trace):
    got, _, _ = one_recorded_trace
    got.answers += [429, 429]
    send.main()
    assert len(got) == 1


def test_a_refused_trace_is_not_called_sent(one_recorded_trace, capsys):
    got, _, _ = one_recorded_trace
    got.answers += [403]
    with pytest.raises(SystemExit, match="HTTP 403"):
        send.main()
    assert not got and "took" not in capsys.readouterr().out


def test_spans_that_are_too_old_are_not_sent(one_recorded_trace):
    got, file, span = one_recorded_trace
    file.write_text(json.dumps(span | {"start_timestamp": time.time() - 31 * 86400}))
    with pytest.raises(SystemExit, match="older than 30 days"):
        send.main()
    assert not got
