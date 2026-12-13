"""Gemini Decision 1 as a second reader for clauses the compiler cannot type.

It never sees enforced rules or clauses the compiler marks as restrictions, so it cannot dismiss them. A missing reply
leaves the clause unresolved, which stops the case. One clause is asked per
call so that a cached answer is reused wherever the same clause appears.

judge() is the older yes-or-no reading, kept for the scripts that measured it.
"""
from __future__ import annotations

from .decide import Decisions, choice, noul

QUESTION = ("This sentence is from a client's request to spend an advertising budget: ‘{}’ Does it restrict or "
            "change which ads may be funded, how much money goes where, when or where ads run, or what an ad may "
            "show or say? Answer no for background, questions about results and descriptions of how results were "
            "counted.")
THRESHOLD = 0.5
BATCH = 20


def judge(decisions: Decisions, sentences: list[str]) -> list[float] | None:
    """Probability that each sentence is binding, or None when any reply is missing."""
    scores: list[float] = []
    for start in range(0, len(sentences), BATCH):
        part = sentences[start:start + BATCH]
        answers = decisions.ask("Classify sentences from advertising budget requests.",
                                {f"s{i}": noul(QUESTION.format(text)) for i, text in enumerate(part)})
        if answers is None:
            return None
        scores += [float(answers[f"s{i}"]["noul"]) for i in range(len(part))]
    return scores


MEANING = {
    "requirement": "The buyer is expected to act on it now: it changes which ads may be funded, how much money goes "
                   "where, when or where ads run, or what an ad shows. Politely or tentatively worded wishes count.",
    "idea": "An idea or open question for later discussion. Today's spending can be decided exactly the same without "
            "acting on it.",
    "output": "Asks the reply to analyse, explain, report or recommend something, without changing the spending.",
    "background": "Information or small talk that changes nothing about money or ads.",
}


def resolver(decisions: Decisions):
    """A function for integrity.assess: probabilities for each (clause, sentence, question kind)."""
    def resolve(row: dict, items: list[tuple[str, str, str]]) -> list[dict | None]:
        readings = []
        for clause, sentence, kind in items:
            part = f"the sentence ‘{sentence}’" if clause == sentence.rstrip() else \
                f"the part ‘{clause}’ of the sentence ‘{sentence}’"
            asked = choice("A client is writing to the person who spends their advertising budget today. Read "
                           f"{part}. What is it?", MEANING)
            answers = decisions.ask("Read one part of a client's advertising budget request.", {"q": asked})
            readings.append(None if answers is None else
                            {k: float(v) for k, v in answers["q"]["probabilities"].items()})
        return readings
    return resolve
