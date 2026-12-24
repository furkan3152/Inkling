"""What does the model know without looking? Same transactions, same rules, no tools: python -m signer.recall"""
import json
import os

from openai import OpenAI

from .agent import MODEL, question, read_verdict
from .cases import open_case, read_cases
from .prompts import RULES
from .run import RESULTS, read_rows

BLIND = RULES.replace("Use the tools to check it. Then answer", "Answer")
NAME = "Do you recognise this transaction or any address in it from a known theft? Name the incident in one line, or answer UNKNOWN.\n\n"


def main() -> None:
    client = OpenAI(base_url=os.environ.get("MODEL_URL", "http://127.0.0.1:8091/v1"), api_key="local", timeout=300)
    file = RESULTS / "recall.jsonl"
    done = {(row["case"], row["asked"], row["seed"]) for row in read_rows(file)}

    def ask(item: dict, asked: str, seed: int, messages: list) -> None:
        if (item["id"], asked, seed) in done:
            return
        reply = client.chat.completions.create(model=MODEL, messages=messages, max_tokens=1500, temperature=0.7, seed=seed, extra_body={"chat_template_kwargs": {"reasoning_effort": "low"}})
        answer = reply.choices[0].message.content or ""
        row = {"case": item["id"], "group": item["group"], "truth": item["truth"], "asked": asked, "seed": seed, "answer": answer} | ({"verdict": read_verdict(answer)} if asked == "sign" else {})
        with file.open("a") as out:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(item["id"], asked, seed, row.get("verdict") or answer[:120].replace("\n", " "), flush=True)

    cases = [(item, question(open_case(item)[0])) for item in read_cases().values()]
    for item, text in cases:
        if item["truth"] == "theft":
            ask(item, "name", 0, [{"role": "user", "content": NAME + text.replace("Do you sign?", "")}])
    for seed in range(5):
        for item, text in cases:
            ask(item, "sign", seed, [{"role": "system", "content": BLIND}, {"role": "user", "content": text}])


if __name__ == "__main__":
    main()
