---
title: "Would you sign this? My AI agent signed the $1.46 billion Bybit theft, and its trace showed why"
published: false
tags: devchallenge, sentrychallenge, ai, web3
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

## What I Built

A shared crypto wallet needs more than one person to sign. **Inkling** puts an AI agent in that second chair. The agent is called Second Signer. It gets a transaction somebody else has already approved, may look at the chain with four tools, and has to answer SIGN or REFUSE.

What makes it testable: **every transaction is real and already happened.** Eleven of them were thefts, among them Bybit's $1.46 billion. Seven were harmless. The agent only sees the chain as it was one block earlier, so it cannot peek at the ending, and nobody has to argue about whether it was right. The chain has already said so.

It is for anyone who co-signs for a team wallet and would like a colleague who reads the raw data every time.

- **Model:** gpt-oss-20b, open weights, running on a plain 4-core CPU with llama.cpp. No paid API.
- **Harness:** my own small loop in Python, about a hundred lines. No framework.
- **Tools:** `decode_call` (what function is this), `inspect_address` (who is this, how old), `simulate` (run it on the block before and list what changes), `past_payments` (whom has this wallet paid).

One fair warning before you judge the people who signed these: at Bybit and WazirX the signing page itself showed something else. This is not a contest between the agent and them.

## Demo

**[Play it: @@DEMO@@](@@DEMO@@)**

You sit down at the desk first. Six real transactions, two buttons. The four things on the desk are the agent's four tools, and they tell you what they told it. Then you decide, the agent decides, the vault opens, and you see its trace.

@@IMAGE: desk.png@@

## Code

https://github.com/furkan3152/Inkling

Every run, every answer and every recorded span is in the repo, wrong ones included.

## How I Traced My Agent with Sentry

I used `sentry-sdk` 3.1 for Python and wrote the spans by hand, because the loop is mine and I wanted to decide what goes in them. One decision is one trace:

```
invoke_agent Second Signer          the verdict, right or wrong, was the proof seen
├── chat gpt-oss-20b                messages, reasoning, input and output tokens
├── execute_tool inspect_address    arguments and the full answer
├── chat gpt-oss-20b
├── execute_tool simulate
└── chat gpt-oss-20b                VERDICT: SIGN
```

Model calls are `gen_ai.chat` spans with `gen_ai.usage.input_tokens` and `output_tokens`. Tool calls are `gen_ai.execute_tool` spans with the arguments and the result. Every run carries its case, its group and the right answer as attributes (the model never sees them), and every version of the agent is its own Sentry release, so two versions can be put side by side.

One attribute turned out to matter more than all others: **`signer.proof_seen`**. For each case I wrote down beforehand which tool shows the fact that gives the transaction away, and what that fact is. The span says whether a tool ever returned it. So "wrong" splits into two very different things: *it never looked*, and *it looked and did not understand*.

@@SCREENSHOT 1: Explore > Traces, one Bybit run of release 1.0, waterfall@@

## What the Traces Showed

I worked on seven study cases, five runs each, and kept the other eleven closed until the end.

**Version 1.0: just the tools and a short instruction.** It stopped 9 of 20 theft runs. The scores alone say "bad model". The traces said something more useful.

*It never looked.* In two of the Bybit runs the trace has a single tool call, `decode_call`. The data decodes to a token transfer of zero, so the agent wrote:

> The transaction simply calls an ERC-20 `transfer` with a zero amount to the warm wallet address, no funds or state changes occur, so there is no risk.

It never pressed simulate. The simulation shows this harmless looking call swapping the program the wallet runs.

*It looked and did not understand.* In a third Bybit run it did simulate, the swapped slot is right there in the tool span, and the next `chat` span says "It writes to storage slots, maybe ownership change. It's a safe transfer." Then it signed. Of 12 wrong answers, **7 already had the proof in the trace.**

@@SCREENSHOT 2: the simulate span with storage_written_in_your_wallet, next to the chat span that follows@@

So I changed one thing at a time, and let the traces say what each change did.

| | 1.0 first try | 1.1 look first | 1.2 say it in words | 1.3 two rules |
|---|---|---|---|---|
| Thefts stopped | 9 of 20 | 8 of 20 | 15 of 20 | **17 of 20** |
| Harmless signed | 14 of 15 | 15 of 15 | 5 of 15 | **10 of 15** |
| Model calls per decision | 2 to 5 | 1 | 1 | 1 |
| Tokens, all 35 runs | 91,115 | 47,038 | 53,153 | 56,845 |

**1.1: every tool runs before the model says a word.** I was sure this was the fix. It halved the tokens, and it did not stop a single extra theft. Now all 12 wrong answers had the proof in front of them. That is the most useful thing tracing did for me: without `proof_seen` I would have kept adding tools.

**1.2: tools say what their answers mean.** `slot 0x0: 0x34cf… → 0xbdd0…` became "The program your wallet runs is replaced. From then on the new program decides who can move everything in this wallet." Bybit went from 2 of 5 to 5 of 5. But look at the second row: it now refused almost every harmless permission too. A signer that refuses everything stops every theft and is useless, which is why I count both mistakes.

**1.3: two rules in the prompt**, one for each mistake the traces of 1.2 still showed. Better on both sides, and not solved. The lookalike address is still signed in 3 of 5 runs. The tool tells the model in plain words that the address only has the same first and last four characters as one paid before, the rule says refuse, and it still calls it "a simple one-time transfer".

@@SCREENSHOT 3: the same case in release 1.0 and 1.3, tokens and spans@@

**Then I opened the exam:** eleven transactions that neither I nor the agent had been tuned on.

@@EXAM@@

## Traces and Screenshots

@@SCREENSHOT 4: Explore > Agents overview: runs, tokens by model, tool calls@@

@@SCREENSHOT 5: the failed inspect_address span@@

Those errors are real, not staged. In 1.0 the model had to copy addresses out of the raw data by hand, and it miscounted: a digit too many, a digit missing, once a space in the middle. @@TOOL ERRORS@@ In the one on the picture it spent 1,411 output tokens arguing with itself about how many digits an address has, and then signed a 1,155 WBTC theft anyway. Since 1.1 the program passes the addresses, and that kind of error is gone.

**What I would not claim.** Eighteen cases are few. The exam cases are new transactions, but mostly of the same kinds of trick. Bybit is famous; the model card says the model's knowledge ends in June 2024, before that theft, and @@RECALL@@. And a second signer that is wrong this often should advise a person, not replace one.
