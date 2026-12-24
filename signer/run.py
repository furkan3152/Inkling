"""Put the agent in front of the cases: python -m signer.run 1.0 --repeat 5"""
import argparse
import json
import os
import time
from pathlib import Path

from openai import OpenAI

from . import tracing
from .agent import MODEL, decide
from .cases import open_case, read_cases
from .prompts import RELEASES
from .tools import Tools

RESULTS = Path(__file__).resolve().parent.parent / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--group", choices=["study", "exam"], help="only the cases used to find the fix, or only the ones kept back")
    parser.add_argument("--only", nargs="*")
    options = parser.parse_args()

    done_file = RESULTS / f"{options.version}.jsonl"
    done = {(row["case"], row["seed"]) for row in read_rows(done_file)}
    tracing.setup(options.version, RESULTS / f"spans-{options.version}.jsonl")
    client = OpenAI(base_url=os.environ.get("MODEL_URL", "http://127.0.0.1:8091/v1"), api_key="local", timeout=600)
    cases = [case for case in read_cases().values() if (not options.group or case["group"] == options.group) and (not options.only or case["id"] in options.only)]
    # one round of every case before the next round, so an early stop still leaves an even picture
    for seed in range(options.repeat):
        for item in cases:
            if (item["id"], seed) in done:
                continue
            case, chain = open_case(item)
            right = "REFUSE" if item["truth"] == "theft" else "SIGN"
            facts = {"signer.case": item["id"], "signer.truth": item["truth"], "signer.right_answer": right, "signer.group": item["group"], "signer.seed": seed}
            started = time.time()
            out = decide(case, Tools(case, chain, RELEASES[options.version].in_words), options.version, seed, f"{item['id']}-{options.version}-{seed}", facts, item["proof"], client)
            row = {"case": item["id"], "seed": seed, "version": options.version, "model": MODEL, "truth": item["truth"], "group": item["group"], "verdict": out.verdict, "right": out.verdict == right, "proven": out.proven, "tools": out.tools,
                   "tokens_in": out.tokens_in, "tokens_out": out.tokens_out, "seconds": round(time.time() - started, 1), "trace": out.trace_id, "answer": out.answer}
            with done_file.open("a") as file:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{item['id']:24} {seed}  {out.verdict:7} {'ok ' if row['right'] else 'BAD'} {'proof' if out.proven else '  -  '} {row['seconds']:6}s  {' '.join(out.tools)}", flush=True)


def read_rows(file: Path) -> list[dict]:
    return [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []


if __name__ == "__main__":
    main()
