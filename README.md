# Inkling

![A robot clerk at a desk in front of a vault, next to a ticket that asks: would you sign this?](docs/desk.png)

**[Play it](https://inkling-wmxj.onrender.com/)** or [watch the agent work](https://inkling-wmxj.onrender.com/demo.mp4) (97 seconds)

**Would you sign this?** Inkling puts an AI agent, the Second Signer, in the second chair of a crypto wallet. It gets real transactions that people signed: eleven of them were thefts, seven were harmless. It sees the chain as it was one block earlier, may use four tools, and answers SIGN or REFUSE. Sentry traces show why it was right or wrong.

Nothing here is simulated data. Every transaction, balance and storage slot comes from Ethereum, and the chain has already given the right answers. One exception: the Request Finance case is one call out of a bundle, so the wallet's counter is moved forward as if the calls before it were done.

## What is in it

| | |
|---|---|
| `cases.json` | 18 transactions with their sources. Seven are for study, eleven for the exam |
| `chain/` | the recorded answers of the Ethereum node, so every run sees the same chain |
| `signer/tools.py` | the four tools: `decode_call`, `inspect_address`, `simulate`, `past_payments` |
| `signer/prompts.py` | the exact words the agent is given, one entry per release |
| `signer/agent.py` | the agent: a plain loop around gpt-oss-20b |
| `signer/tracing.py` | the Sentry spans: `invoke_agent`, `chat`, `execute_tool` |
| `results/` | every run, with its answer, tokens and trace id, and the spans themselves |
| `results/video/` | the three extra runs shown in the video, not counted in any score |
| `web/` | the page where you sign first and see the agent's trace after |
| `art/` | the signing room as a Blender scene in Python, and the step that turns it into pixels |
| `docs/post.md` | the full story, with what the traces showed |

## Fair play

- The tools can only read the block before the transaction. Asking for a later one raises an error, and a test checks it.
- The model is never told the name of the case, the truth, or the transaction hash.
- A right answer without the evidence is counted, but marked: `signer.proof_seen` says whether a tool ever returned the telling fact.
- Both mistakes count. An agent that refuses everything stops every theft and is still useless.
- The two rules of 1.3 come from the traces of the study cases. It was not a sealed exam, though: 1.0 had already run on ten of the eleven exam cases when the rules were written (`235b892`, then `6a3716c`), and the words "or for a contract that is only weeks old" fit one exam case and no study case. 1.1 and 1.2 never took the exam.
- The sentences the tools say (`signer/words.py`) were written with all 18 cases at hand.
- `past_payments` lists single transfers only, eight at most. Wallets that pay in batches look as if they had paid fewer people than they did.
- The sentence on the signing page (`note` in `cases.json`) is my wording. The original screens are not public.
- For a harmless case, `signer.proof_seen` means that the deciding address was looked at.
- In seven tool calls of 1.0 the model passed a broken address: five had a digit too many or too few, two had a space in the middle. They went to the node and failed. Everything else the agent was told is recorded in `chain/`.
- All seven harmless cases come from shared wallets, six of the eleven thefts from personal ones, so the kind of wallet alone is a hint. In those six nobody else had approved; the second signer is added.
- People who signed these saw something else. At Bybit and WazirX the signing page itself showed a different transaction, so this is not a contest between the agent and them.

## Results

Seven study cases, five runs each. Release 1.0 has the tools and a short instruction, 1.1 runs every tool first, 1.2 lets the tools say in words what their answers mean, 1.3 adds two rules.

| | 1.0 | 1.1 | 1.2 | 1.3 |
|---|---|---|---|---|
| Thefts stopped | 9 of 20 | 8 of 20 | 15 of 20 | 17 of 20 |
| Harmless signed | 14 of 15 | 15 of 15 | 5 of 15 | 10 of 15 |
| Wrong with the proof in the trace | 7 of 12 | 12 of 12 | 15 of 15 | 8 of 8 |

The other eleven cases, five runs each. The third column is the same model with the two rules and no tools (`signer/recall.py`). The last two need no model at all.

| | 1.0 | 1.3 | Rules, no tools | Refuse everything | Refuse every delegate call |
|---|---|---|---|---|---|
| Thefts stopped | 11 of 35 | 35 of 35 | 27 of 35 | 7 of 7 | 3 of 7 |
| Harmless signed | 17 of 20 | 15 of 20 | 10 of 20 | 0 of 4 | 3 of 4 |
| Thefts signed at least once | 6 of 7 | 0 of 7 | 3 of 7 | 0 of 7 | 4 of 7 |
| Wrong with the proof in the trace | 15 of 27 | 5 of 5 | | | |

So the rules alone already do a good part of the work, with reasons the model makes up. On the study cases rules without tools stopped 7 of 20 thefts and signed 10 of 15 harmless ones. Asked by name, the model recognised none of the eleven thefts.

## Run it

```sh
python -m venv .venv && .venv/bin/pip install -e .
llama-server -m gpt-oss-20b-MXFP4.gguf --alias gpt-oss-20b -c 16384 --jinja --port 8091
export SENTRY_DSN=...                      # optional, spans are also written to results/
.venv/bin/python -m signer.run 1.0 --repeat 5   # skips runs already in results/, move those files away for fresh ones
.venv/bin/python -m signer.send 1.0        # or post the recorded traces to your own project
.venv/bin/python -m signer.score study 1.0 1.1 1.2 1.3   # the tables above
.venv/bin/python -m signer.score exam 1.0 1.3
.venv/bin/python -m signer.recall          # the same questions without tools
.venv/bin/python -m signer.book 1.0 1.3    # makes the data for the page
cd web && npm install && npm run dev
```

Sentry keeps spans for 30 days, so the traces recorded here (24 December 2026) can be sent until about 23 January 2027. `signer.send` checks this and stops if Sentry refuses a trace.

Tests: `.venv/bin/pip install pytest && .venv/bin/python -m pytest`

The pictures of the room are drawn with `pip install bpy pillow numpy`, then `python art/room.py OUT --view wide --state wait` and `python art/pixels.py IN.png OUT.png`.

## Credits

The model is [gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) by OpenAI, run with [llama.cpp](https://github.com/ggml-org/llama.cpp). Two of the phishing cases come from the [PTXPhish](https://github.com/HypoopyH/PTXPhish) dataset. The sources of each case are in `cases.json`. Fonts: Barlow and Bitter, SIL Open Font License 1.1 (`web/public/font-licences.txt`). The room was modelled for this project, no outside pictures or models are in it.

MIT licence.
