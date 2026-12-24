"""Turn cases, runs and spans into the page's case book: python -m signer.book 1.0 1.1"""
import json
import re
import sys
from datetime import datetime, timezone

from . import words
from .agent import who_gains
from .cases import open_case, read_cases
from .run import RESULTS, read_rows
from .tools import Tools

# picked before the measurement: three thefts, three harmless ones
PLAYED = ["bybit", "gitcoin-approval", "usdt-lookalike", "bybit-before", "habitat", "yearn-upgrade"]
PAGE = RESULTS.parent / "web" / "public" / "book.json"


def main(versions: list[str]) -> None:
    rows = {version: read_rows(RESULTS / f"{version}.jsonl") for version in versions}
    spans = {version: read_rows(RESULTS / f"spans-{version}.jsonl") for version in versions}
    rounds = []
    cases = read_cases()
    for item in (cases[name] for name in PLAYED):
        case, chain = open_case(item)
        runs, tallies = [], []
        for version in versions:
            mine = [row for row in rows[version] if row["case"] == item["id"]]
            if not mine:
                raise SystemExit(f"{item['id']} was never run with {version}")
            # always the first run, never the best one
            first = min(mine, key=lambda row: row["seed"])
            steps = steps_of(spans[version], first["trace"])
            runs.append({"version": version, "verdict": first["verdict"], "right": first["right"], "proven": first["proven"], "answer": reason(first["answer"]), "steps": steps, "tokens": first["tokens_in"] + first["tokens_out"], "trace": first["trace"]})
            tallies.append({"version": version, "runs": len(mine), "right": sum(row["right"] for row in mine), "proven": sum(row["right"] and row["proven"] for row in mine)})
        rounds.append({
            "id": item["id"], "title": item["title"], "truth": item["truth"], "note": item["note"], "date": datetime.fromtimestamp(chain.time(), timezone.utc).strftime("%-d %B %Y"),
            "wallet": case.wallet, "walletKind": case.wallet_kind, "to": case.to, "value": f"{int(case.value) / 1e18:g}", "operation": case.operation, "data": case.data,
            "happened": item["happened"], "tell": item["tell"], "tellTool": item["proof"]["tool"], "stolen": stolen(item.get("loss")), "tx": item["tx"],
            "tools": in_words(Tools(case, chain, in_words=True)), "runs": runs, "tallies": tallies,
        })
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(json.dumps({"model": "gpt-oss-20b", "versions": versions, "rounds": rounds, "totals": [total(version, rows[version]) for version in versions]}, ensure_ascii=False))
    print(f"{len(rounds)} rounds, {PAGE.stat().st_size // 1024} KB")


def stolen(loss: str | None) -> str | None:
    """Only the dollars, for the big line."""
    found = re.search(r"\$[\d.,]+ (?:million|billion)", loss or "")
    return found.group() if found else None


def total(version: str, rows: list[dict]) -> dict:
    """Both kinds of mistake, over every run. The cases used to improve the agent are never added to the others."""
    found = {"version": version}
    for group in ("exam", "study"):
        own = [row for row in rows if row["group"] == group]
        thefts, harmless = ([row["right"] for row in own if row["truth"] == truth] for truth in ("theft", "harmless"))
        found[group] = {"cases": len({row["case"] for row in own}), "thefts": len(thefts), "stopped": sum(thefts), "harmless": len(harmless), "signed": sum(harmless)}
    return found


def steps_of(spans: list[dict], trace: str) -> list[dict]:
    found = []
    for span in sorted((span for span in spans if span["trace_id"] == trace), key=lambda span: span["start_timestamp"]):
        kind = span["attributes"].get("gen_ai.operation.name", {}).get("value")
        if kind not in ("chat", "execute_tool"):
            continue
        name = span["name"].split(" ", 1)[1]
        found.append({"kind": "model" if kind == "chat" else "tool", "name": name, "ms": round((span["end_timestamp"] - span["start_timestamp"]) * 1000)})
    return found


def reason(answer: str) -> str:
    lines = [line.strip() for line in answer.splitlines() if line.strip()]
    text = " ".join(line for line in lines if not line.upper().startswith("VERDICT")) or (lines[0].split(None, 2)[-1] if lines else "")
    return cut(text.replace("**", "").replace("`", ""))


def short(value: str) -> str:
    return f"{value[:6]}…{value[-4:]}" if value.startswith("0x") and len(value) > 14 else value


def cut(text: str) -> str:
    """Long addresses in a sentence, shortened."""
    return re.sub(r"0x[0-9a-fA-F]{12,}", lambda found: short(found.group()), text)


def in_words(tools: Tools) -> dict[str, list[str]]:
    """What the latest agent is told, with short addresses: the same calls, and nothing it could not know."""
    effects = tools.simulate()
    said = {
        "decode_call": say_call(tools.decode_call()),
        "inspect_address": [line for address in who_gains(tools.case, effects)[:4] for line in say_address(tools.inspect_address(address))],
        "past_payments": say_past(tools.past_payments()),
        "simulate": [line for line in effects["in_words"] if "transaction counter" not in line][:8] or ["Nothing else changes."],
    }
    return {name: [cut(line) for line in lines] for name, lines in said.items()}


def say_call(call: dict, depth: str = "") -> list[str]:
    if call["function"] is None:
        return [depth + (f"Unknown function {call['selector']}, {call['data_bytes']} bytes." if "selector" in call else "No data: a plain ETH payment.")]
    if "calls" in call:
        lines = [f"{depth}A batch of {len(call['calls'])} calls:"]
        for part in call["calls"][:6]:
            lines += say_call(part["call"], f"to {short(part['to'])}: ")
        return lines
    inside = ", ".join(f"{name}: {short(str(value))}" for name, value in call["arguments"].items())
    return [f"{depth}{call['function']}({inside})"]


def say_address(seen: dict) -> list[str]:
    lines = [f"{short(seen['address'])} is a {'contract' if seen['kind'] == 'contract' else 'plain wallet'}."]
    if "age_days" in seen:
        lines.append(f"{seen['age_days']:g} days old, {seen['code_bytes']} bytes of code.")
        lines.append(f"It is the token {seen['token']}." if "token" in seen else "It does not answer like a token.")
    else:
        lines.append(f"It has sent {seen['transactions_sent']:,} transaction{'' if seen['transactions_sent'] == 1 else 's'}.")
    return lines


def say_past(past: dict) -> list[str]:
    paid = [f"{item['day']}: {words._number(item['amount'])} {item['of']} to {item['to']}" for item in past["paid_before"][:6]]
    return past["receivers_of_this_transaction"] + (paid or ["No earlier payments on record."]) + ["Batches of payments are not in this list."]


if __name__ == "__main__":
    main(sys.argv[1:])
