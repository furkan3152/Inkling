"""Ethereum as it was one block before a transaction. Nothing newer can be read through here."""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

NODES = ["https://eth.drpc.org", "https://rpc.mevblocker.io", "https://cloudflare-eth.com"]
STORE = Path(__file__).resolve().parent.parent / "chain"


class NoAnswer(Exception):
    """No node answered."""


class TooLate(Exception):
    """Someone asked for a block the signer could not have seen."""


class Chain:
    """Answers are kept on disk, so every run sees the same chain and the nodes are asked once."""

    def __init__(self, block: int, store: Path = STORE, online: bool | None = None):
        self.block = block
        self.store = store / str(block)
        self.online = os.environ.get("SIGNER_OFFLINE") != "1" if online is None else online

    def ask(self, method: str, *params):
        key = json.dumps([method, params], sort_keys=True)
        path = self.store / f"{method}-{hashlib.sha256(key.encode()).hexdigest()[:16]}.json"
        if path.exists():
            kept = json.loads(path.read_text())
            if "reverted" in kept:
                raise Reverted(kept["reverted"])
            return kept["answer"]
        if not self.online:
            raise NoAnswer(f"{method} was not recorded")
        self.store.mkdir(parents=True, exist_ok=True)
        try:
            answer = _ask_nodes(method, list(params))
        except Reverted as refusal:
            path.write_text(json.dumps({"method": method, "params": params, "reverted": str(refusal)}, indent=1))
            raise
        path.write_text(json.dumps({"method": method, "params": params, "answer": answer}, indent=1))
        return answer

    def at(self, block: int | None = None) -> str:
        block = self.block if block is None else block
        if block > self.block:
            raise TooLate(f"block {block} is after {self.block}")
        return hex(block)

    def code(self, address: str, block: int | None = None) -> str:
        return self.ask("eth_getCode", address, self.at(block))

    def nonce(self, address: str) -> int:
        return int(self.ask("eth_getTransactionCount", address, self.at()), 16)

    def balance(self, address: str) -> int:
        return int(self.ask("eth_getBalance", address, self.at()), 16)

    def slot(self, address: str, slot: str) -> str:
        return self.ask("eth_getStorageAt", address, slot, self.at())

    def call(self, to: str, data: str) -> str | None:
        try:
            return self.ask("eth_call", {"to": to, "data": data}, self.at())
        except Reverted:
            return None

    def trace(self, call: dict, tracer: dict):
        return self.ask("debug_traceCall", call, self.at(), tracer)

    def time(self, block: int | None = None) -> int:
        return int(self.ask("eth_getBlockByNumber", self.at(block), False)["timestamp"], 16)

    def first_block_with_code(self, address: str) -> int | None:
        """The block a contract appeared in, by halving the chain."""
        if self.code(address) == "0x":
            return None
        low, high = 0, self.block
        while low < high:
            middle = (low + high) // 2
            if self.code(address, middle) == "0x":
                low = middle + 1
            else:
                high = middle
        return low


class Reverted(Exception):
    """The call itself failed on chain."""


_last = 0.0


def _ask_nodes(method: str, params: list, tries: int = 6):
    global _last
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    reason = ""
    for attempt in range(tries):
        for node in NODES[:1] if method.startswith("debug_") else NODES:
            time.sleep(max(0, _last + 0.35 - time.time()))
            _last = time.time()
            request = urllib.request.Request(node, body, {"content-type": "application/json", "user-agent": "second-signer/1"})
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    reply = json.load(response)
            except (urllib.error.URLError, TimeoutError, ValueError) as error:
                reason = f"{node}: {error}"
                continue
            if "error" not in reply:
                return reply["result"]
            reason = f"{node}: {reply['error'].get('message')}"
            if "revert" in reason.lower():
                raise Reverted(reason)
        time.sleep(1.5 * (attempt + 1))
    raise NoAnswer(reason)
