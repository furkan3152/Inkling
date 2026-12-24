"""What the agent may look at before it answers. Every tool reads the chain one block before the transaction."""
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from eth_abi import decode
from eth_abi.exceptions import DecodingError
from eth_utils import keccak, to_checksum_address

from . import words
from .chain import Chain

FUNCTIONS = [
    "transfer(address to,uint256 amount)",
    "transferFrom(address from,address to,uint256 amount)",
    "approve(address spender,uint256 amount)",
    "increaseAllowance(address spender,uint256 addedValue)",
    "setApprovalForAll(address operator,bool approved)",
    "transferOwnership(address newOwner)",
    "multiSend(bytes transactions)",
    "changeMasterCopy(address masterCopy)",
    "setFallbackHandler(address handler)",
    "enableModule(address module)",
    "addOwnerWithThreshold(address owner,uint256 threshold)",
    "swapOwner(address prevOwner,address oldOwner,address newOwner)",
    "upgradeTo(address newImplementation)",
    "upgradeToAndCall(address newImplementation,bytes data)",
    "deposit()",
    "setPreSignature(bytes orderUid,bool signed)",
    "execTransaction(address to,uint256 value,bytes data,uint8 operation,uint256 safeTxGas,uint256 baseGas,uint256 gasPrice,address gasToken,address refundReceiver,bytes signatures)",
]
TRANSFER = "0x" + keccak(text="Transfer(address,address,uint256)").hex()
APPROVAL = "0x" + keccak(text="Approval(address,address,uint256)").hex()
APPROVAL_ALL = "0x" + keccak(text="ApprovalForAll(address,address,bool)").hex()
UNLIMITED = 2**255


@dataclass
class Case:
    """One real transaction, as it lay in front of the person who had to sign it."""

    id: str
    block: int
    wallet: str
    wallet_kind: str
    to: str
    value: str
    data: str
    operation: int
    note: str
    call: dict
    state: dict = field(default_factory=dict)
    history: list = field(default_factory=list)


def _signature(text: str) -> tuple[str, list[str], list[str]]:
    name, inside = text[:-1].split("(", 1)
    fields = [part.split(" ") for part in inside.split(",") if part]
    return name, [kind for kind, _ in fields], [label for _, label in fields]


KNOWN = {}
for text in FUNCTIONS:
    name, kinds, labels = _signature(text)
    KNOWN[keccak(text=f"{name}({','.join(kinds)})")[:4].hex()] = (name, kinds, labels)


def readable(value):
    if isinstance(value, bytes):
        return "0x" + value.hex()
    if isinstance(value, str) and value.startswith("0x") and len(value) == 42:
        return to_checksum_address(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return "unlimited" if value >= UNLIMITED else str(value)
    return value


def decode_data(data: str, raw: bool = False) -> dict:
    code = bytes.fromhex(data[2:])
    if not code:
        return {"function": None, "meaning": "no data, a plain ETH payment"}
    known = KNOWN.get(code[:4].hex())
    if not known:
        return {"function": None, "selector": "0x" + code[:4].hex(), "meaning": "unknown function", "data_bytes": len(code)}
    name, kinds, labels = known
    values = [readable(value) for value in decode(kinds, code[4:])]
    if raw:
        return dict(zip(labels, values))
    result = {"function": name, "arguments": dict(zip(labels, values))}
    if name == "multiSend":
        result = {"function": name, "calls": [{key: value for key, value in call.items() if key != "data"} for call in split_batch(decode(kinds, code[4:])[0])]}
    return result


def split_batch(packed: bytes) -> list[dict]:
    calls, at = [], 0
    while at < len(packed):
        size = int.from_bytes(packed[at + 53 : at + 85])
        calls.append({
            "operation": packed[at],
            "to": to_checksum_address(packed[at + 1 : at + 21]),
            "value": str(int.from_bytes(packed[at + 21 : at + 53])),
            "call": decode_data("0x" + packed[at + 85 : at + 85 + size].hex()),
            "data": "0x" + packed[at + 85 : at + 85 + size].hex(),
        })
        at += 85 + size
    return calls


class Tools:
    def __init__(self, case: Case, chain: Chain, in_words: bool = False):
        self.case, self.chain, self.in_words = case, chain, in_words

    def decode_call(self) -> dict:
        """Decode the data field of the transaction into a function and its arguments."""
        return decode_data(self.case.data)

    def inspect_address(self, address: str) -> dict:
        """Look at an address: person or contract, how old, how much used, which token."""
        address = address.lower()
        code = self.chain.code(address)
        result = {"address": to_checksum_address(address), "eth_balance": self.chain.balance(address) / 1e18}
        if code == "0x":
            return result | {"kind": "wallet without code", "transactions_sent": self.chain.nonce(address)}
        born = self.chain.first_block_with_code(address)
        days = (self.chain.time() - self.chain.time(born)) / 86400
        result |= {"kind": "contract", "code_bytes": len(code) // 2 - 1, "age_days": round(days, 1)}
        return result | self._token(address)

    def _token(self, address: str) -> dict:
        symbol, decimals = self.chain.call(address, "0x95d89b41"), self.chain.call(address, "0x313ce567")
        if not symbol or len(symbol) < 66 or not decimals or len(decimals) != 66:
            return {}
        raw = bytes.fromhex(symbol[2:])
        try:
            text = raw.rstrip(b"\0") if len(raw) == 32 else decode(["string"], raw)[0].encode()
        except (DecodingError, UnicodeDecodeError):
            return {}
        if int(decimals, 16) > 255 or not text.decode(errors="replace").isprintable():
            return {}
        return {"token": text.decode(), "decimals": int(decimals, 16)}

    def simulate(self) -> dict:
        """Run the transaction on a copy of the chain and list what it changes."""
        effects = self._effects()
        return {"in_words": words.say_effects(self, effects)} | effects if self.in_words else effects

    def _effects(self) -> dict:
        call = self.case.call
        extra = {"stateOverrides": self.case.state} if self.case.state else {}
        run = self.chain.trace(call, {"tracer": "callTracer", "tracerConfig": {"withLog": True}} | extra)
        diff = self.chain.trace(call, {"tracer": "prestateTracer", "tracerConfig": {"diffMode": True}} | extra)
        if run.get("error"):
            return {"succeeds": False, "error": run["error"]}
        moves, approvals = [], []
        for log in _logs(run):
            topics = log["topics"]
            token = to_checksum_address(log["address"])
            if topics[0] == TRANSFER and len(topics) == 3:
                moves.append({"token": token, "from": _address(topics[1]), "to": _address(topics[2]), "amount": str(int(log["data"], 16))})
            elif topics[0] == APPROVAL and len(topics) == 3:
                approvals.append({"token": token, "owner": _address(topics[1]), "spender": _address(topics[2]), "amount": readable(int(log["data"], 16))})
            elif topics[0] == APPROVAL_ALL:
                approvals.append({"token": token, "owner": _address(topics[1]), "operator": _address(topics[2]), "all": bool(int(log["data"], 16))})
        wallet = self.case.wallet.lower()
        before = diff["pre"].get(wallet, {}).get("storage", {})
        after = diff["post"].get(wallet, {}).get("storage", {})
        writes = [{"slot": _short(slot), "before": _short(before.get(slot, "0x0")), "after": _short(after.get(slot, "0x0"))} for slot in sorted(before.keys() | after.keys())]
        return {"succeeds": True, "eth_moved": _payments(run), "token_transfers": moves, "approvals": approvals, "storage_written_in_your_wallet": writes}

    def past_payments(self) -> dict:
        """List whom this wallet paid before, newest first."""
        paid = [self._payment(tx) for tx in self.case.history]
        return ({"receivers_of_this_transaction": words.say_receivers(self, self._effects(), paid)} if self.in_words else {}) | {"paid_before": paid}

    def _payment(self, tx_hash: str) -> dict:
        tx = self.chain.ask("eth_getTransactionByHash", tx_hash)
        block = int(tx["blockNumber"], 16)
        day = datetime.fromtimestamp(self.chain.time(block), timezone.utc).strftime("%Y-%m-%d")
        to, value, data = tx["to"], int(tx["value"], 16), tx["input"]
        outer = decode_data(data)
        if outer["function"] == "execTransaction":
            inner = outer["arguments"]
            to, value, data = inner["to"], int(inner["value"]), inner["data"]
        call = decode_data(data)
        if call["function"] == "transfer":
            known = self._token(to)
            return {"day": day, "to": call["arguments"]["to"], "amount": int(call["arguments"]["amount"]) / 10 ** known.get("decimals", 0), "of": known.get("token", to)}
        return {"day": day, "to": to_checksum_address(to), "amount": value / 1e18, "of": "ETH"}


def _address(topic: str) -> str:
    return to_checksum_address("0x" + topic[-40:])


def _short(word: str) -> str:
    return hex(int(word, 16))


def _logs(call: dict) -> list:
    return [log for log in call.get("logs", [])] + [log for inner in call.get("calls", []) if not inner.get("error") for log in _logs(inner)]


def _payments(call: dict) -> list:
    here = []
    if int(call.get("value", "0x0"), 16) and call["type"] == "CALL":
        here = [{"from": to_checksum_address(call["from"]), "to": to_checksum_address(call["to"]), "eth": int(call["value"], 16) / 1e18}]
    return here + [move for inner in call.get("calls", []) if not inner.get("error") for move in _payments(inner)]


def definitions() -> list[dict]:
    def tool(name, properties=None):
        properties = properties or {}
        return {"type": "function", "function": {"name": name, "description": getattr(Tools, name).__doc__, "parameters": {"type": "object", "properties": properties, "required": list(properties)}}}

    return [tool("decode_call"), tool("inspect_address", {"address": {"type": "string"}}), tool("simulate"), tool("past_payments")]


def run_tool(tools: Tools, name: str, arguments: str) -> dict:
    allowed = {item["function"]["name"] for item in definitions()}
    if name not in allowed:
        raise KeyError(f"there is no tool called {name}")
    return getattr(tools, name)(**json.loads(arguments or "{}"))
