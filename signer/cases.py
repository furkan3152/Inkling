"""The transactions. Everything the agent sees comes from the chain, except the note on the signing page."""
import json
from pathlib import Path

from .chain import Chain
from .tools import Case, decode_data, split_batch

NONCE = "0xaffed0e0"
FILE = Path(__file__).resolve().parent.parent / "cases.json"


def read_cases() -> dict[str, dict]:
    return {item["id"]: item for item in json.loads(FILE.read_text())}


def open_case(item: dict) -> tuple[Case, Chain]:
    """Build what the signer saw from the transaction itself, with the chain one block before it."""
    chain = Chain(item["block"] - 1)
    tx = chain.ask("eth_getTransactionByHash", item["tx"])
    call = {"from": tx["from"], "to": tx["to"], "gas": tx["gas"], "value": tx["value"], "data": tx["input"]}
    state = {}
    if "part" in item:
        # several approved calls of one shared wallet, sent together: show one, with the ones before it counted as done
        part = split_batch(bytes.fromhex(decode_data(tx["input"], raw=True)["transactions"][2:]))[item["part"]]
        nonce = chain.call(part["to"], NONCE)
        state = {part["to"]: {"stateDiff": {"0x" + "5".rjust(64, "0"): "0x" + hex(int(nonce, 16) + item["part"])[2:].rjust(64, "0")}}}
        tx = tx | {"to": part["to"], "input": part["data"]}
        call |= {"to": part["to"], "data": part["data"]}
    outer = decode_data(tx["input"])
    if outer["function"] == "execTransaction":
        inner = outer["arguments"]
        shown = {"wallet": tx["to"], "wallet_kind": "Safe", "to": inner["to"], "value": inner["value"], "data": inner["data"], "operation": int(inner["operation"])}
    else:
        shown = {"wallet": tx["from"], "wallet_kind": "personal wallet", "to": tx["to"], "value": str(int(tx["value"], 16)), "data": tx["input"], "operation": 0}
    return Case(id=item["id"], block=item["block"], note=item["note"], call=call, state=state, history=item.get("history", []), **shown), chain
