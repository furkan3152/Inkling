"""Count both kinds of mistake for every version: python -m signer.score study|exam 1.0 1.3"""
import sys

from .run import RESULTS, read_rows


def score(version: str, group: str) -> dict:
    rows = [row for row in read_rows(RESULTS / f"{version}.jsonl") if row["group"] == group]
    kept = {row["trace"] for row in rows}
    spans = [span for span in read_rows(RESULTS / f"spans-{version}.jsonl") if span["trace_id"] in kept]
    thefts, harmless = ([row for row in rows if row["truth"] == truth] for truth in ("theft", "harmless"))
    wrong = [row for row in rows if not row["right"]]
    return {
        "runs": len(rows), "thefts": len(thefts), "stopped": sum(row["right"] for row in thefts),
        "harmless": len(harmless), "signed": sum(row["right"] for row in harmless),
        "wrong": len(wrong), "wrong_with_proof": sum(row["proven"] for row in wrong),
        "model_calls": sum(span["name"].startswith("chat ") for span in spans),
        "tool_errors": sum(span["name"].startswith("execute_tool ") and span["status"] == "error" for span in spans),
        "tokens": sum(row["tokens_in"] + row["tokens_out"] for row in rows),
        "cases": {case: f"{sum(row['right'] for row in own)} of {len(own)}" for case in dict.fromkeys(row["case"] for row in rows) for own in [[row for row in rows if row["case"] == case]]},
    }


def main(group: str, *versions: str) -> None:
    scores = {version: score(version, group) for version in versions}
    lines = [
        ("Thefts stopped", lambda s: f"{s['stopped']} of {s['thefts']}"), ("Harmless signed", lambda s: f"{s['signed']} of {s['harmless']}"),
        ("Wrong with the proof in the trace", lambda s: f"{s['wrong_with_proof']} of {s['wrong']}"), ("Model calls", lambda s: s["model_calls"]),
        ("Failed tool calls", lambda s: s["tool_errors"]), ("Tokens", lambda s: f"{s['tokens']:,}"),
    ]
    print("| |", " | ".join(versions), "|")
    print("|---" * (len(versions) + 1) + "|")
    for name, say in lines:
        print(f"| {name} |", " | ".join(str(say(scores[version])) for version in versions), "|")
    for case in scores[versions[0]]["cases"]:
        print(f"| {case} |", " | ".join(scores[version]["cases"].get(case, "") for version in versions), "|")


if __name__ == "__main__":
    main(*sys.argv[1:])
