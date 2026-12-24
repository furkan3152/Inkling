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

RELEASES = {
    "1.0": Release(FIRST),
    "1.1": Release(FIRST, look_first=True),
    "1.2": Release(FIRST, look_first=True, in_words=True),
}
