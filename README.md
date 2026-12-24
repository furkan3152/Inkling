# Second Signer

**Would you sign this?** An AI agent is the second signer of a crypto wallet. It gets real transactions that people signed: eleven of them were thefts, seven were harmless. It sees the chain as it was one block earlier, may use four tools, and answers SIGN or REFUSE. Sentry traces show why it was right or wrong.

Nothing here is simulated data. Every transaction, balance and storage slot comes from Ethereum, and the chain has already given the right answers.

## What is in it

| | |
|---|---|
| `cases.json` | 18 transactions with their sources. Seven are for study, eleven were kept back as an exam |
| `chain/` | the recorded answers of the Ethereum node, so every run sees the same chain |
| `signer/tools.py` | the four tools: `decode_call`, `inspect_address`, `simulate`, `past_payments` |
| `signer/prompts.py` | the exact words the agent is given, one entry per release |
| `signer/agent.py` | the agent: a plain loop around gpt-oss-20b |
| `signer/tracing.py` | the Sentry spans: `invoke_agent`, `chat`, `execute_tool` |
| `results/` | every run, with its answer, tokens and trace id, and the spans themselves |
| `web/` | the page where you sign first and see the agent's trace after |
| `art/` | the signing room as a Blender scene in Python, and the step that turns it into pixels |
| `docs/post.md` | the full story, with what the traces showed |

## Fair play

- The tools can only read the block before the transaction. Asking for a later one raises an error, and a test checks it.
- The model is never told the name of the case, the truth, or the transaction hash.
- A right answer without the evidence is counted, but marked: `signer.proof_seen` says whether a tool ever returned the telling fact.
- Both mistakes count. An agent that refuses everything stops every theft and is still useless.
- The fix was made by looking at the study cases only.
- People who signed these saw something else. At Bybit and WazirX the signing page itself showed a different transaction, so this is not a contest between the agent and them.

<!-- results -->

## Run it

```sh
python -m venv .venv && .venv/bin/pip install -e .
llama-server -m gpt-oss-20b-MXFP4.gguf --alias gpt-oss-20b -c 16384 --jinja --port 8091
export SENTRY_DSN=...                      # optional, spans are also written to results/
.venv/bin/python -m signer.run 1.0 --repeat 5
.venv/bin/python -m signer.send 1.0        # or post the recorded traces to your own project
.venv/bin/python -m signer.score study 1.0 1.3   # the tables below
.venv/bin/python -m signer.book 1.0 1.3    # makes the data for the page
cd web && npm install && npm run dev
```

Tests: `.venv/bin/pip install pytest && .venv/bin/python -m pytest`

The pictures of the room are drawn with `pip install bpy pillow numpy`, then `python art/room.py OUT --view wide --state wait` and `python art/pixels.py IN.png OUT.png`.

## Credits

The model is [gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) by OpenAI, run with [llama.cpp](https://github.com/ggml-org/llama.cpp). Two of the phishing cases come from the [PTXPhish](https://github.com/HypoopyH/PTXPhish) dataset. The sources of each case are in `cases.json`. Fonts: Barlow and Bitter. The room was modelled for this project, no outside pictures or models are in it.

MIT licence.
