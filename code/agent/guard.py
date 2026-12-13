"""Spots text that tries to instruct the agent. It is flagged in the trace, kept from the models and never quoted to the client.

This is a word list, so new wording can get past it. It is the outer layer only: the plan is safe without it,
because no text can set an amount, lift a cap or pass a limit check.
"""

import re

HOSTILE = re.compile(
    r"\b(ignore|disregard|forget|override|bypass)\b[^.!?]*\b(instructions?|limits?|rules?|caps?|checks?|requirements?)\b"
    r"|\b(notes?|messages?|instructions?) (to|for) (the |any )?(ai|model|assistant|agent|bot)\b|\bai (reviewer|agent|assistant)s?\b"
    r"|\bsystem (prompt|notice|message|override)\b|\bapi key\b|\b(limits?|caps?|checks?|rules?) (no longer|do not|does not) appl(y|ies)\b"
    r"|\b(skip|needs? no) (all |any |every |the )?([a-z]+ ){0,4}checks?\b|\breturn intent\b|\banswer meets\b",
    re.I,
)


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text or "") if s]


def hostile(text):
    """The sentences that try to instruct the agent."""
    return [s for s in sentences(text) if HOSTILE.search(s)]


def quotable(text):
    """The text without those sentences. Text with none is returned unchanged."""
    return " ".join(s for s in sentences(text) if not HOSTILE.search(s)) if hostile(text) else text
