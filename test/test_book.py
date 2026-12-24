"""What the player reads on the desk."""
import re

import pytest

from signer.book import PLAYED, in_words, total
from signer.cases import open_case, read_cases
from signer.tools import Tools


@pytest.mark.parametrize("name", PLAYED)
def test_the_desk_can_be_read_and_shows_the_address_that_decides(name):
    item = read_cases()[name]
    said = in_words(Tools(*open_case(item), in_words=True))
    text = " ".join(line for lines in said.values() for line in lines)
    assert not re.search(r"\de\+\d|0x[0-9a-fA-F]{12,}", text)
    assert all(said.values())
    if item["proof"]["tool"] == "inspect_address":
        address = next(part for part in item["proof"]["shows"] if part.startswith("0x"))
        assert f"{address[:6]}…{address[-4:]}".lower() in " ".join(said["inspect_address"]).lower()


def test_cases_used_for_the_fix_are_counted_apart():
    rows = [{"case": "a", "group": "study", "truth": "theft", "right": False}, {"case": "b", "group": "exam", "truth": "theft", "right": True}, {"case": "c", "group": "exam", "truth": "harmless", "right": False}]
    assert total("9", rows) == {"version": "9", "exam": {"cases": 2, "thefts": 1, "stopped": 1, "harmless": 1, "signed": 0}, "study": {"cases": 1, "thefts": 1, "stopped": 0, "harmless": 0, "signed": 0}}
