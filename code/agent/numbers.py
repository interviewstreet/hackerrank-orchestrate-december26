"""Checks the numbers in a text. Each one must come from the fact sheet or from a checked calculation."""

from __future__ import annotations

import ast
import calendar
import operator
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}
MONTHS |= {name.lower(): number for number, name in enumerate(calendar.month_abbr) if name} | {"sept": 9}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))

ISO_DATE = re.compile(r"\b\d{4}-(\d\d)-(\d\d)\b")
SPOKEN_DATE = re.compile(rf"\b({_MONTH})\.? (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? \d{{4}})?", re.I)
RECORD_ID = re.compile(r"\b[a-z][a-z-]*_\d+\b")
CLOCK = re.compile(r"\b(\d{1,2}):(\d\d(?:\.\d+)?)\b")
NUMBER = re.compile(r"(?<![\w.])(-?)(\$?)(\d[\d,]*(?:\.\d+)?)(\s?%| percent\b)?")
WORDS = {
    name: value
    for value, name in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())
}
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
ALWAYS_ALLOWED = {Fraction(1), Fraction(2), Fraction(100)}  # in formulas


class NumberError(ValueError):
    """A text uses a number, date or record that the evidence does not support."""


@dataclass(frozen=True)
class Found:
    """What a text contains, by type."""

    money: frozenset[Fraction]
    percents: frozenset[Fraction]
    plain: frozenset[Fraction]
    dates: frozenset[tuple[int, int]]
    records: frozenset[str]
    shown: tuple[tuple[str, str, Fraction, int], ...]  # (as written, type, value, decimals)


def _value(text: str) -> Fraction:
    return Fraction(text.rstrip(",").replace(",", ""))


def read(text: str) -> Found:
    """Find every number, date and record ID in a text."""
    records = frozenset(RECORD_ID.findall(text))
    text = RECORD_ID.sub(" ", text)
    dates = {(int(month), int(day)) for month, day in ISO_DATE.findall(text)}
    text = ISO_DATE.sub(" ", text)
    dates |= {(MONTHS[month.lower()], int(day)) for month, day in SPOKEN_DATE.findall(text)}
    text = SPOKEN_DATE.sub(" ", text)

    shown = []
    for minutes, seconds in CLOCK.findall(text):
        shown.append((f"{minutes}:{seconds}", "plain", int(minutes) * 60 + Fraction(seconds), 3))
    text = CLOCK.sub(" ", text)
    for _, dollar, digits, unit in NUMBER.findall(text):
        digits = digits.rstrip(",")
        kind = "money" if dollar else "percent" if unit else "plain"
        decimals = len(digits.partition(".")[2])
        shown.append((f"{dollar}{digits}{unit}", kind, _value(digits), decimals))
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in WORDS:
            shown.append((word, "word", Fraction(WORDS[word]), 0))

    def of(kind: str) -> frozenset[Fraction]:
        return frozenset(value for _, found, value, _ in shown if found == kind)

    return Found(of("money"), of("percent"), of("plain") | of("word"), frozenset(dates), records, tuple(shown))


def _known(value: Fraction, decimals: int, allowed: Iterable[Fraction]) -> bool:
    """Accept the exact value, or the value correctly rounded to at least two decimals."""
    if value in allowed:
        return True
    return decimals >= 2 and any(round(item, decimals) == value for item in allowed)


def check(text: str, facts: Found, extra: Sequence[Found] = ()) -> None:
    """Raise `NumberError` if the text contains anything that the facts do not."""
    sources = (facts, *extra)
    money = frozenset().union(*(item.money for item in sources))
    percents = frozenset().union(*(item.percents for item in sources))
    everything = frozenset().union(*(item.plain for item in sources), money, percents)
    found = read(text)
    for written, kind, value, decimals in found.shown:
        if kind == "word" and value <= 2:
            continue  # "one", "both" and "two" are ordinary words
        allowed = {"money": money, "percent": percents}.get(kind, everything)
        if not _known(value, decimals, allowed):
            raise NumberError(f"{written!r} is not in the facts or in a calculation")
    if unknown := found.dates - frozenset().union(*(item.dates for item in sources)):
        month, day = sorted(unknown)[0]
        raise NumberError(f"The date {calendar.month_name[month]} {day} is not in the facts")
    if unknown := found.records - facts.records:
        raise NumberError(f"{sorted(unknown)[0]} is not in the facts")


def calculate(formula: str, facts: Found) -> Fraction:
    """Work out a formula such as 100 * 2 / 16. Every input must be in the facts."""
    allowed = facts.money | facts.percents | facts.plain | ALWAYS_ALLOWED

    def work(node: ast.AST) -> Fraction:
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](work(node.left), work(node.right))
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = Fraction(str(node.value))
            if value not in allowed:
                raise NumberError(f"{node.value} in the formula {formula!r} is not in the facts")
            return value
        raise NumberError(f"Only numbers and + - * / are possible in a formula: {formula!r}")

    try:
        return work(ast.parse(formula.strip(), mode="eval").body)
    except (SyntaxError, ZeroDivisionError) as error:
        raise NumberError(f"This formula does not work: {formula!r}") from error


def check_calculation(formula: str, result: str, facts: Found) -> Found:
    """Recalculate a formula, and return its result as an allowed number."""
    value = calculate(formula, facts)
    stated = read(result)
    if len(stated.shown) != 1:
        raise NumberError(f"A result must be one number: {result!r}")
    written, _, number, decimals = stated.shown[0]
    if round(abs(value), max(decimals, 2)) != round(number, max(decimals, 2)) and round(abs(value), 2) != number:
        raise NumberError(f"{formula} is {float(value):.2f}, not {written}")
    return stated
