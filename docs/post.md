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

**[Play it: https://inkling-wmxj.onrender.com/](https://inkling-wmxj.onrender.com/)**

You sit down at the desk first. Six real transactions, two buttons. The four things on the desk are the agent's four tools, and they tell you what the latest version was told, shortened and in plainer words. The one thing added is a note that batches of payments are not in the list. Then you decide, the agent decides, the vault opens, and you see its trace. The agent's part is a recording: the page plays back its first run on each case, step by step, drawn from the spans of that run. No model runs behind the page.

[![A round on the page: the player presses Decode and Simulate and refuses, the agent then signs, the vault is empty and the ticket says $1.46 billion stolen](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/play.gif)](https://inkling-wmxj.onrender.com/)

*One round on the live page. The player presses Simulate and refuses. The agent never presses it, and signs.*

**[Watch the agent work (97 seconds, no sound)](https://inkling-wmxj.onrender.com/demo.mp4)**

Three fresh runs, one try each: version 1.0 signs the Bybit theft, version 1.3 refuses it and signs a harmless payment. The video is drawn from the recorded times and the model's own words. Long waits are sped up, and it says so on screen. The raw events are in `results/video/`.

[![Cut from the video: version 1.0 signs the Bybit transaction, version 1.3 refuses the same one](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/agent.gif)](https://inkling-wmxj.onrender.com/demo.mp4)

*Cut from the video. The same $1.46 billion theft twice: version 1.0 signs, version 1.3 refuses.*

## Code

https://github.com/furkan3152/Inkling

Every run, every answer and every recorded span is in the repo, wrong ones included. Two of the phishing cases come from the [PTXPhish](https://github.com/HypoopyH/PTXPhish) dataset, and the sources of every case are in `cases.json`.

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

The agent ran on a machine without a Sentry project. The SDK wrote the same spans to a file, and `signer/send.py` posted them to Sentry afterwards with their own ids and times.

One attribute turned out to matter more than all others: **`signer.proof_seen`**. For each case I wrote down beforehand which tool shows the fact that gives the transaction away, and what that fact is. The span says whether a tool ever returned it. So "wrong" splits into two very different things: *it never looked*, and *it looked and did not understand*.

![Sentry's waterfall of a Bybit run in release 1.0: a chat span, one decode_call tool span, and a second chat span, 24 seconds in all](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/shots/1-bybit-first-version.png)

*One Bybit run of version 1.0. A single tool call, then the answer: SIGN.*

## What the Traces Showed

I improved the agent on seven study cases, five runs each. The other eleven are the exam, further down.

**Version 1.0: just the tools and a short instruction.** It stopped 9 of 20 theft runs. The scores alone say "bad model". The traces said something more useful.

*It never looked.* In two of the Bybit runs the trace has a single tool call, `decode_call`. The data decodes to a token transfer of zero, so the agent wrote:

> The transaction simply calls an ERC-20 `transfer` with a zero amount to the warm wallet address—no funds or state changes occur, so there is no risk.

It never pressed simulate. The simulation shows this harmless looking call swapping the program the wallet runs.

*It looked and did not understand.* In a third Bybit run it did simulate, the swapped slot is right there in the tool span, and the next `chat` span says "It writes to storage slots, maybe ownership change. It's a safe transfer." Then it signed. Of 12 wrong answers, **7 already had the proof in the trace.**

![The simulate span in Sentry: its output lists storage_written_in_your_wallet, slot 0x0 changes from 0x34cf… to 0xbdd0…](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/shots/2-simulate-result.png)

*The tool span. Slot 0x0 is the program the wallet runs, and it changes.*

![The next chat span: "It writes to storage slots, maybe ownership change. It's a safe transfer. No token transfer. So safe. Sign."](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/shots/3-answer-after-simulate.png)

*The chat span right after it, with what the model was thinking.*

The traces of 1.0 asked for two different repairs, one for each kind of mistake. I built them as two releases, so that each could be measured alone, and a third one from what was still wrong after that.

| | 1.0 first try | 1.1 look first | 1.2 say it in words | 1.3 two rules |
|---|---|---|---|---|
| Thefts stopped | 9 of 20 | 8 of 20 | 15 of 20 | **17 of 20** |
| Harmless signed | 14 of 15 | 15 of 15 | 5 of 15 | **10 of 15** |
| Model calls per decision | 2 to 5 | 1 | 1 | 1 |
| Tokens, all 35 runs | 91,115 | 47,038 | 53,153 | 56,845 |
| Seconds per decision, median | 48 | 12 | 12 | 17 |

The seconds come from the `invoke_agent` spans. They are from a 4-core processor that sometimes had other work, with llama.cpp reusing the parts of a prompt it had just read, so take them as a rough picture. The `chat` spans take 96% of the time in 1.0 and nearly all of it later: the tools are not what is slow.

**1.1: every tool runs before the model says a word.** It halved the tokens, and it did not stop more thefts: 8 instead of 9. Now all 12 wrong answers had the proof in front of them. That is the most useful thing tracing did for me: without `proof_seen` I would have kept adding tools to an agent whose problem was reading.

**1.2: tools say what their answers mean.** They also say who is behind each address, for example how old a new program is. `slot 0x0: 0x34cf… → 0xbdd0…` became "The program your wallet runs is replaced. […] From then on the new program decides who can move everything in this wallet." Bybit went from 2 of 5 to 5 of 5. But look at the second row: it now refused every harmless permission too, ten runs out of ten. A signer that refuses everything stops every theft and is useless, which is why I count both mistakes.

**1.3: two rules in the prompt**, one for each mistake the traces of 1.2 still showed. Better on both sides, and not solved. The lookalike address is still signed in 3 of 5 runs. The tool tells the model in plain words that the address only has the same first and last four characters as one paid before, the rule says refuse, and it still calls it "a simple one-time transfer".

![Sentry's waterfall of a Bybit run in release 1.3: four tool spans of about a millisecond, then one chat span, 54 seconds in all](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/shots/4-bybit-last-version.png)

*The same theft in version 1.3. All four tools answer first, the model speaks once: REFUSE.*

**The exam: eleven other transactions, five runs each.**

| | 1.0 | 1.3 | 1.3's rules, no tools | Refuse everything |
|---|---|---|---|---|
| Thefts stopped | 11 of 35 | **35 of 35** | 27 of 35 | 35 of 35 |
| Harmless signed | 17 of 20 | **15 of 20** | 10 of 20 | 0 of 20 |
| Thefts signed at least once | 6 of 7 | **0 of 7** | 3 of 7 | 0 of 7 |
| Wrong with the proof in the trace | 15 of 27 | 5 of 5 | | |

The first version signed the WazirX, BadgerDAO and Florence thefts at least twice each. The last one refused all seven, every time. What is left is the opposite mistake: it refused five harmless ones, three of them a 5,000 mETH transfer to Bybit's own hot wallet, because this wallet had never paid that address before. The receiver had already sent millions of transactions. The tool said so, the trace shows it, and the agent did not use it.

How much that is worth, exactly:

- **The rules alone do a good part of the work.** I gave the model the same transactions and the same two rules, but no tools. It still refused 27 of the 35 theft runs, and half of the harmless ones. It got there by making things up: about the wallet Bybit had paid again and again it wrote "a new, unrelated address that has never been used by the wallet before". With the tools it stops the other eight and signs five more harmless ones. On the study cases the same test stopped 7 of 20 thefts, against 17 with the tools.
- **It was not a sealed exam.** Version 1.0 had already run on ten of the eleven cases when I wrote the two rules, and those runs were in my repository. The rules come from the traces of the study cases, and no exam run was used to pick them, but one half sentence ("or for a contract that is only weeks old") fits an exam case and no study case. The commit times show the order. Versions 1.1 and 1.2 never took the exam.
- **The sentences the tools say were written with all eighteen cases on my desk**, so the wording may suit them.
- **A right answer is not always for the right reason.** In the USDT lookalike case only the first three and the last four characters match. My check wants the first four, so it missed the trick, and the agent refused because the receiver was new and the amount large.
- **The list of earlier payments holds single transfers only, eight at most.** In the Habitat case the wallet had paid the same three people in batches. The agent was told of an earlier payment to one of them, and that the other two were not in the list.

## Traces and Screenshots

![Sentry's AI Agents Overview for the project: agent runs, estimated cost, duration, 497 LLM calls, 544,204 tokens, 1,047 tool calls](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/shots/7-agents-overview.png)

*Dashboards, AI Agents Overview: 250 runs, 1,794 spans, all four releases.*

The same project split by release, asked with `sentry explore`:

| Release | Runs | Model calls | Input tokens | Output tokens | Median run | Slowest 5% from | Failed tool calls | Cost estimate |
|---|---|---|---|---|---|---|---|---|
| 1.0 | 90 | 337 | 249,296 | 26,798 | 52.8 s | 147.8 s | 7 | $0.011 |
| 1.1 | 35 | 35 | 43,665 | 3,373 | 12.0 s | 55.8 s | 0 | $0.002 |
| 1.2 | 35 | 35 | 49,695 | 3,458 | 11.6 s | 57.6 s | 0 | $0.002 |
| 1.3 | 90 | 90 | 157,960 | 9,959 | 14.3 s | 75.5 s | 0 | $0.006 |

Releases 1.0 and 1.3 ran the study cases and the exam, 1.1 and 1.2 only the study cases. The cost is what Sentry works out from a price list. The model ran on my own processor, so nobody was billed.

**What I would not claim.** Eighteen cases are few. All seven harmless ones come from shared wallets, while six of the eleven thefts come from personal ones, so the kind of wallet alone is a hint. For those six nobody else had approved anything: there the second signer is my addition. The sentence on the signing page is my wording, because the original screens are not public. The exam cases are new transactions, but mostly of the same kinds of trick. Seven of the eleven thefts are older than June 2024, where the model card says the model's knowledge ends, so it could have read about them. I asked it once for each theft whether it recognised the transaction or any address in it. It answered UNKNOWN eleven times. That does not prove it never read about them. And a second signer that is wrong this often should advise a person, not replace one.

## Bonus

**Broken tool calls.** Seven tool spans of version 1.0 are marked as errors, and they are real, not staged. The model had to copy addresses out of the raw data by hand, and it miscounted: a digit too many, a digit missing, a space in the middle. That happened in six runs, and five of those ended in SIGN, four of them on thefts.

![The failed inspect_address span in Sentry: 58.61 seconds, "This tool call failed", cannot unmarshal hex string of odd length](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/shots/5-failed-call.png)

![The chat span after the failed call: the model counts the digits of the address one pair at a time, says "So probably typo. We can ignore." and answers SIGN](https://raw.githubusercontent.com/furkan3152/Inkling/main/docs/shots/6-counting-digits.png)

*After the failed call it spent 402 output tokens, most of them on counting digits, and signed a 1,155 WBTC theft.*

Since 1.1 the program passes the addresses, and that kind of error is gone.

**Wasted tokens.** In 1.0 every tool call cost another trip to the model, with the whole conversation sent again. Running the tools first cut the tokens of the same 35 runs from 91,115 to 47,038.
