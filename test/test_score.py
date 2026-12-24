import json

from signer import score
from signer.book import stolen


def test_both_mistakes_and_the_proof_are_counted(tmp_path, monkeypatch):
    monkeypatch.setattr(score, "RESULTS", tmp_path)
    row = {"group": "study", "tokens_in": 10, "tokens_out": 1}
    rows = [
        row | {"case": "a", "truth": "theft", "right": True, "proven": False, "trace": "1"},
        row | {"case": "a", "truth": "theft", "right": False, "proven": True, "trace": "2"},
        row | {"case": "b", "truth": "harmless", "right": False, "proven": False, "trace": "3"},
        row | {"case": "c", "truth": "harmless", "right": True, "proven": True, "trace": "4", "group": "exam"},
    ]
    spans = [{"trace_id": "1", "name": "chat m", "status": "ok"}, {"trace_id": "2", "name": "execute_tool simulate", "status": "error"}, {"trace_id": "4", "name": "chat m", "status": "ok"}]
    (tmp_path / "9.jsonl").write_text("\n".join(map(json.dumps, rows)))
    (tmp_path / "spans-9.jsonl").write_text("\n".join(map(json.dumps, spans)))
    found = score.score("9", "study")
    assert (found["stopped"], found["thefts"], found["signed"], found["harmless"]) == (1, 2, 0, 1)
    assert (found["wrong"], found["wrong_with_proof"], found["model_calls"], found["tool_errors"], found["tokens"]) == (2, 1, 1, 1, 33)
    assert found["cases"] == {"a": "1 of 2", "b": "0 of 1"}


def test_only_the_dollars_are_shown_big():
    assert stolen("401,346 ETH and staked ETH, about $1.46 billion") == "$1.46 billion"
    assert stolen(None) is None
