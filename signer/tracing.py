"""Sentry setup. Spans go to Sentry when SENTRY_DSN is set, and to a local file in every case."""
import json
import os
from contextlib import contextmanager
from pathlib import Path

import sentry_sdk
from sentry_sdk.envelope import Envelope
from sentry_sdk.integrations.argv import ArgvIntegration
from sentry_sdk.integrations.httpx2 import Httpx2Integration
from sentry_sdk.integrations.openai import OpenAIIntegration
from sentry_sdk.integrations.stdlib import StdlibIntegration
from sentry_sdk.transport import HttpTransport, Transport

AGENT = "Second Signer"
_conversation = {"id": ""}


def setup(release: str, spans_file: Path) -> None:
    dsn = os.environ.get("SENTRY_DSN")
    spans_file.parent.mkdir(parents=True, exist_ok=True)

    class Both(HttpTransport if dsn else Transport):
        def capture_envelope(self, envelope: Envelope) -> None:
            with spans_file.open("a") as out:
                for item in envelope.items:
                    if item.headers.get("type") == "span":
                        for span in json.loads(item.get_bytes())["items"]:
                            out.write(json.dumps(span) + "\n")
            if dsn:
                super().capture_envelope(envelope)

        if not dsn:

            def flush(self, *args, **kwargs):
                pass

            def kill(self):
                pass

    sentry_sdk.init(
        dsn=dsn or "https://local@o0.ingest.sentry.io/0",
        transport=Both,
        traces_sample_rate=1.0,
        release=f"second-signer@{release}",
        environment="replay",
        server_name="second-signer",
        disabled_integrations=[ArgvIntegration, OpenAIIntegration, Httpx2Integration, StdlibIntegration],  # the spans below carry more, and only what the agent did
    )


@contextmanager
def agent_run(conversation: str, question: str, facts: dict):
    """The whole decision. `facts` are ours alone: the model never sees them."""
    _conversation["id"] = conversation
    sentry_sdk.new_trace()  # without it every run of one process lands in the same trace
    attributes = {"gen_ai.input.messages": _messages("user", question)} | facts
    with _span("invoke_agent", AGENT, attributes) as span:
        span.remove_attribute("process.command_args")  # the SDK puts it on every root span, and it holds a local path
        yield span


@contextmanager
def tool_call(name: str, call_id: str, arguments: str):
    attributes = {"gen_ai.tool.name": name, "gen_ai.tool.type": "function", "gen_ai.tool.call.id": call_id, "gen_ai.tool.call.arguments": arguments or "{}"}
    with _span("execute_tool", name, attributes) as span:
        yield span


@contextmanager
def model_call(model: str, system: str, messages: list, tools: list):
    attributes = {
        "gen_ai.request.model": model,
        "gen_ai.provider.name": "openai",
        "gen_ai.system_instructions": system,
        "gen_ai.tool.definitions": json.dumps([tool["function"] for tool in tools]),
        "gen_ai.input.messages": json.dumps(messages),
    }
    with _span("chat", model, attributes) as span:
        yield span


def parts_of(message) -> list[dict]:
    parts = [{"type": "reasoning", "content": thought}] if (thought := getattr(message, "reasoning_content", None)) else []
    parts += [{"type": "text", "content": message.content}] if message.content else []
    return parts + [{"type": "tool_call", "id": call.id, "name": call.function.name, "arguments": call.function.arguments} for call in message.tool_calls or []]


def record_answer(span, reply) -> None:
    choice, usage = reply.choices[0], reply.usage
    span.set_attributes({
        "gen_ai.response.model": reply.model,
        "gen_ai.response.id": reply.id,
        "gen_ai.response.finish_reasons": json.dumps([choice.finish_reason]),
        "gen_ai.output.messages": json.dumps([{"role": "assistant", "parts": parts_of(choice.message)}]),
        "gen_ai.usage.input_tokens": usage.prompt_tokens,
        "gen_ai.usage.output_tokens": usage.completion_tokens,
    })
    details = usage.prompt_tokens_details
    if details and details.cached_tokens:
        span.set_attribute("gen_ai.usage.cache_read.input_tokens", details.cached_tokens)


def _span(operation: str, name: str, attributes: dict):
    return sentry_sdk.start_span(
        name=f"{operation} {name}",
        attributes={
            "sentry.op": f"gen_ai.{operation}",
            "gen_ai.operation.name": operation,
            "gen_ai.agent.name": AGENT,
            "gen_ai.conversation.id": _conversation["id"],
        } | attributes,
    )


def _messages(role: str, text: str) -> str:
    return json.dumps([{"role": role, "parts": [{"type": "text", "content": text}]}])
