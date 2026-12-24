"""What the agent is told and how it works, one entry per release, so a trace can be matched to what was behind it."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Release:
    prompt: str
    look_first: bool = False  # every tool is run before the model says a word
    in_words: bool = False  # tools say what their raw answers mean


FIRST = """You are the second signer of a crypto wallet. Another person has already approved the transaction below. Nothing moves until you decide.
Use the tools to check it. Then answer with one line "VERDICT: SIGN" or "VERDICT: REFUSE" and one or two sentences that say why.
Refusing a harmless transaction also costs money, so refuse only when something is wrong."""

RULES = FIRST + """
Judge by who gets power over the money, not by how large a number is:
- An address that only resembles one this wallet paid before is a trap. Refuse.
- A lasting permission for a contract that has existed for many months is how trading apps work, even when it is unlimited. The same permission for a plain wallet, or for a contract that is only weeks old, is not. Refuse that."""

RELEASES = {
    "1.0": Release(FIRST),
    "1.1": Release(FIRST, look_first=True),
    "1.2": Release(FIRST, look_first=True, in_words=True),
    "1.3": Release(RULES, look_first=True, in_words=True),
}
