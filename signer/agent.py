"""The agent: a loop around an open-weight model that may look before it signs."""
import json
import re
from dataclasses import dataclass, field

import sentry_sdk
from openai import OpenAI

from . import tracing
from .prompts import RELEASES
from .tools import Case, Tools, definitions, run_tool

MODEL = "gpt-oss-20b"
STEPS = 10


@dataclass
class Outcome:
    verdict: str
    answer: str
    tools: list = field(default_factory=list)
    proven: bool = False
    tokens_in: int = 0
    tokens_out: int = 0
    trace_id: str = ""


def question(case: Case) -> str:
    return "\n".join([
        f"The signing page says: {case.note}",
        f"Wallet: {case.wallet} ({case.wallet_kind}, Ethereum)",
        f"to: {case.to}",
        f"value: {case.value}",
        f"operation: {case.operation}" if case.wallet_kind == "Safe" else "",
        f"data: {case.data if len(case.data) < 700 else case.data[:200] + '... (' + str(len(case.data) // 2 - 1) + ' bytes, use decode_call)'}",
        "Do you sign?",
    ]).replace("\n\n", "\n")


def holds_proof(proof: dict, tool: str, result: dict) -> bool:
    """Did this answer contain what gives the transaction away?"""
    text = json.dumps(result).lower()
    return tool == proof["tool"] and all(part.lower() in text for part in proof["shows"])


def who_gains(case: Case, effects: dict) -> list[str]:
    """The address that is called, and everybody who gets money or a permission."""
    found = [case.to]
    found += [move["to"] for move in effects.get("eth_moved", []) + effects.get("token_transfers", [])]
    found += [item.get("spender") or item["operator"] for item in effects.get("approvals", [])]
    known = {address.lower(): address for address in reversed(found) if address.lower() != case.wallet.lower()}
    return list(reversed(known.values()))


def read_verdict(text: str) -> str:
    found = re.findall(r"VERDICT:\W*(SIGN|REFUSE)", text or "", re.I)
    return found[-1].upper() if found else "NONE"


def decide(case: Case, tools: Tools, version: str, seed: int, conversation: str, facts: dict, proof: dict, client: OpenAI) -> Outcome:
    """`facts` and `proof` are for the trace and the grading. Nothing of them reaches the model."""
    release = RELEASES[version]
    system = release.prompt
    text = question(case)
    messages: list = [{"role": "system", "content": system}, {"role": "user", "content": text}]
    seen: list = [{"role": "user", "parts": [{"type": "text", "content": text}]}]
    out = Outcome("NONE", "")
    with tracing.agent_run(conversation, text, facts) as run:
        out.trace_id = run.trace_id

        def look(name: str, arguments: str, call_id: str) -> dict:
            with tracing.tool_call(name, call_id, arguments) as span:
                try:
                    result = run_tool(tools, name, arguments)
                except Exception as error:
                    result = {"error": f"{type(error).__name__}: {error}"}
                    span.status = "error"
                    span.set_attribute("error.type", type(error).__name__)
                    sentry_sdk.capture_exception(error)
                span.set_attribute("gen_ai.tool.call.result", json.dumps(result))
            out.tools.append(name)
            out.proven |= holds_proof(proof, name, result)
            messages.append({"role": "tool", "tool_call_id": call_id, "content": json.dumps(result)})
            seen.append({"role": "tool", "parts": [{"type": "tool_call_response", "id": call_id, "result": json.dumps(result)}]})
            return result

        def look_unasked(name: str, arguments: str = "{}") -> dict:
            call_id = f"first-{len(out.tools) + 1}"
            messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}]})
            seen.append({"role": "assistant", "parts": [{"type": "tool_call", "id": call_id, "name": name, "arguments": arguments}]})
            return look(name, arguments, call_id)

        if release.look_first:
            look_unasked("decode_call")
            effects = look_unasked("simulate")
            look_unasked("past_payments")
            for address in who_gains(case, effects):
                look_unasked("inspect_address", json.dumps({"address": address}))
        for _ in range(STEPS):
            with tracing.model_call(MODEL, system, seen, definitions()) as span:
                reply = client.chat.completions.create(
                    model=MODEL, messages=messages, tools=definitions(), max_tokens=1500, temperature=0.7, seed=seed,
                    extra_body={"chat_template_kwargs": {"reasoning_effort": "low"}},
                )
                tracing.record_answer(span, reply)
            message = reply.choices[0].message
            out.tokens_in += reply.usage.prompt_tokens
            out.tokens_out += reply.usage.completion_tokens
            if not message.tool_calls:
                out.answer, out.verdict = message.content or "", read_verdict(message.content)
                break
            thought = getattr(message, "reasoning_content", None)
            messages.append({"role": "assistant", "content": message.content or "", "tool_calls": [call.model_dump() for call in message.tool_calls]} | ({"reasoning_content": thought} if thought else {}))
            seen.append({"role": "assistant", "parts": tracing.parts_of(message)})
            for call in message.tool_calls:
                look(call.function.name, call.function.arguments, call.id)
        run.set_attributes({
            "gen_ai.output.messages": json.dumps([{"role": "assistant", "parts": [{"type": "text", "content": out.answer}]}]),
            "signer.verdict": out.verdict,
            "signer.right": out.verdict == facts["signer.right_answer"],
            "signer.proof_seen": out.proven,
        })
    sentry_sdk.flush()
    return out
