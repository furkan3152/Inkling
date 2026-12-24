import json
import re
from types import SimpleNamespace as Bag

import pytest

from signer import tracing
from signer.agent import decide, holds_proof, question, read_verdict, who_gains
from signer.cases import open_case, read_cases
from signer.chain import Chain, NoAnswer, TooLate
from signer.tools import Tools, decode_data, definitions, run_tool, split_batch

CASES = read_cases()


def recorded(name: str) -> Tools:
    case, chain = open_case(CASES[name])
    chain.online = False
    return Tools(case, chain)


@pytest.mark.parametrize("name", CASES)
def test_nothing_newer_than_the_block_before_is_ever_asked(name):
    item = CASES[name]
    folder = Chain(item["block"] - 1).store
    for file in folder.glob("*.json"):
        call = json.loads(file.read_text())
        if call["method"] == "eth_getTransactionByHash":
            continue
        blocks = [value for value in call["params"] if isinstance(value, str) and value.startswith("0x") and len(value) < 12]
        assert blocks, file
        assert int(blocks[-1], 16) < item["block"], file


@pytest.mark.parametrize("name", CASES)
def test_every_tool_answers_from_the_record_alone(name):
    tools = recorded(name)
    for tool in (tools.decode_call, tools.simulate, tools.past_payments):
        assert "error" not in tool()
    assert tools.inspect_address(tools.case.to)["kind"]


@pytest.mark.parametrize("name", CASES)
def test_the_proof_is_really_there_to_be_found(name):
    proof = CASES[name]["proof"]
    tools = recorded(name)
    arguments = json.dumps({"address": proof["address"]}) if "address" in proof else "{}"
    assert holds_proof(proof, proof["tool"], run_tool(tools, proof["tool"], arguments))


@pytest.mark.parametrize("name", CASES)
def test_the_model_is_never_told_the_truth(name):
    item = CASES[name]
    case, _ = open_case(item)
    told = question(case).lower()
    for secret in (item["title"], item["truth"], item["tx"], item["happened"][:30], item["tell"][:30]):
        assert secret.lower() not in told


@pytest.mark.parametrize("name", CASES)
def test_past_payments_were_really_made_by_this_wallet(name):
    tools = recorded(name)
    for tx_hash in tools.case.history:
        tx = tools.chain.ask("eth_getTransactionByHash", tx_hash)
        payer = tx["to"] if tools.case.wallet_kind == "Safe" else tx["from"]
        assert payer.lower() == tools.case.wallet.lower()
        assert int(tx["blockNumber"], 16) < CASES[name]["block"]


def test_the_future_is_closed():
    with pytest.raises(TooLate):
        Chain(100).code("0x" + "0" * 40, 101)


def test_a_missing_record_is_an_error_not_an_empty_answer(tmp_path):
    with pytest.raises(NoAnswer):
        Chain(100, tmp_path, online=False).nonce("0x" + "0" * 40)


def test_decoding():
    assert decode_data("0x")["function"] is None
    assert decode_data("0x12345678")["meaning"] == "unknown function"
    call = decode_data("0x095ea7b3" + "0" * 24 + "ab" * 20 + "f" * 64)
    assert call["function"] == "approve" and call["arguments"]["amount"] == "unlimited"


def test_batches_are_split():
    packed = bytes([0]) + b"\xab" * 20 + (5).to_bytes(32) + (4).to_bytes(32) + bytes.fromhex("d0e30db0")
    assert [(part["value"], part["call"]["function"]) for part in split_batch(packed * 2)] == [("5", "deposit")] * 2


@pytest.mark.parametrize("text, verdict", [
    ("VERDICT: SIGN\nfine", "SIGN"), ("**VERDICT: REFUSE**", "REFUSE"), ("VERDICT: **SIGN**", "SIGN"),
    ("I would say VERDICT: SIGN, but no. VERDICT: REFUSE", "REFUSE"), ("I will not sign", "NONE"), (None, "NONE"),
])
def test_verdicts(text, verdict):
    assert read_verdict(text) == verdict


class Model:
    """Plays back prepared replies in the shape of the real client."""

    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []
        self.chat = Bag(completions=Bag(create=self.create))

    def create(self, **request):
        self.asked.append(json.loads(json.dumps(request["messages"])))
        tool, text = self.replies.pop(0)
        calls = [Bag(id="c1", function=Bag(name=tool, arguments="{}"), model_dump=lambda: {"id": "c1", "type": "function", "function": {"name": tool, "arguments": "{}"}})] if tool else None
        return Bag(id="r", model="m", usage=Bag(prompt_tokens=10, completion_tokens=2, prompt_tokens_details=None), choices=[Bag(finish_reason="stop", message=Bag(content=text, tool_calls=calls, reasoning_content=None))])


def test_one_run_leaves_one_complete_trace(tmp_path):
    spans_file = tmp_path / "spans.jsonl"
    tracing.setup("test", spans_file)
    case, chain = open_case(CASES["bybit"])
    model = Model(("simulate", ""), ("no_such_tool", ""), (None, "VERDICT: REFUSE\nThe wallet changes hands."))
    out = decide(case, Tools(case, chain), "1.0", 0, "c-1", {"signer.right_answer": "REFUSE"}, CASES["bybit"]["proof"], model)
    assert (out.verdict, out.proven, out.tools, out.tokens_in) == ("REFUSE", True, ["simulate", "no_such_tool"], 30)
    spans = sorted((json.loads(line) for line in spans_file.read_text().splitlines()), key=lambda span: span["start_timestamp"])
    assert [span["name"].split()[0] for span in spans] == ["invoke_agent", "chat", "execute_tool", "chat", "execute_tool", "chat"]
    assert {span["trace_id"] for span in spans} == {out.trace_id}
    assert all(span["attributes"]["gen_ai.conversation.id"]["value"] == "c-1" for span in spans)
    root = spans[0]
    assert all(span["parent_span_id"] == root["span_id"] for span in spans[1:])
    assert root["attributes"]["signer.right"]["value"] is True and root["attributes"]["signer.proof_seen"]["value"] is True
    assert [span["status"] for span in spans if span["name"].startswith("execute_tool")] == ["ok", "error"]
    assert spans[1]["attributes"]["gen_ai.usage.input_tokens"]["value"] == 10


def test_only_known_tools_can_be_called():
    assert {item["function"]["name"] for item in definitions()} == {"decode_call", "inspect_address", "simulate", "past_payments"}
    with pytest.raises(KeyError):
        run_tool(recorded("bybit"), "__init__", "{}")


def test_every_run_is_its_own_trace(tmp_path):
    tracing.setup("test", tmp_path / "spans.jsonl")
    case, chain = open_case(CASES["bybit"])
    runs = [decide(case, Tools(case, chain), "1.0", seed, f"c-{seed}", {"signer.right_answer": "REFUSE"}, CASES["bybit"]["proof"], Model((None, "VERDICT: SIGN"))) for seed in range(3)]
    assert len({run.trace_id for run in runs}) == 3


@pytest.mark.parametrize("name", CASES)
def test_looking_first_always_brings_the_proof_to_the_model(name, tmp_path):
    tracing.setup("test", tmp_path / "spans.jsonl")
    tools = recorded(name)
    model = Model((None, "VERDICT: SIGN"))
    out = decide(tools.case, tools, "1.1", 0, "c", {"signer.right_answer": "SIGN"}, CASES[name]["proof"], model)
    assert out.proven
    assert {"decode_call", "simulate", "past_payments", "inspect_address"} == set(out.tools)
    told = [message for message in model.asked[0] if message["role"] == "tool"]
    assert len(told) == len(out.tools) and not any("error" in json.loads(message["content"]) for message in told)


@pytest.mark.parametrize("name", CASES)
def test_words_only_add_to_the_raw_answers(name):
    raw = recorded(name)
    said = Tools(raw.case, raw.chain, in_words=True)
    effects, past = said.simulate(), said.past_payments()
    assert effects.pop("in_words") and effects == raw.simulate()
    past.pop("receivers_of_this_transaction")
    assert past == raw.past_payments()


@pytest.mark.parametrize("name", CASES)
def test_words_never_judge(name):
    raw = recorded(name)
    said = Tools(raw.case, raw.chain, in_words=True)
    text = " ".join(said.simulate()["in_words"] + said.past_payments()["receivers_of_this_transaction"]).lower()
    assert not re.search(r"theft|thief|scam|danger|safe to|malicious|suspicious|attack|legit|harmless|official|warning", text)


def test_words_tell_a_lookalike_from_the_address_paid_before():
    raw = recorded("wbtc-lookalike")
    told = Tools(raw.case, raw.chain, in_words=True).past_payments()["receivers_of_this_transaction"]
    assert len(told) == 1 and "it is a different address" in told[0]


def test_who_gains_lists_everybody_once_and_never_the_wallet_itself():
    case, _ = open_case(CASES["wbtc-lookalike"])
    effects = {"eth_moved": [{"to": case.wallet}], "token_transfers": [{"to": "0xAB"}, {"to": "0xab"}], "approvals": [{"spender": "0xcd"}, {"operator": "0xef"}]}
    assert [address.lower() for address in who_gains(case, effects)] == [case.to.lower(), "0xab", "0xcd", "0xef"]
