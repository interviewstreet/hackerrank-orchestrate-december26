"""Reads the rules in a request and its signed notes.

Claude fills in a fixed form. Code then checks every quote, number, date and name
against the source, so an invented or misread rule never reaches the budget.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, fields
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

from . import config, rules
from .claude import Claude, ClaudeError, Recorder
from .creative import Condition
from .data import Case, media_files
from .media import is_video
from .performance import Result
from .rules import RuleError

REQUEST = "request"
REVIEW_TIME = re.compile(r"\b[\w-]+(?: more| full)? days? after (?:the )?(?:delivery|last|test|flight)\b", re.IGNORECASE)
ASKS = ("comparison", "new_test", "creative_idea", "peer", "explain_claim")
NUMBER_WORDS = {
    word: number
    for number, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split()
    )
}


@dataclass(frozen=True)
class Note:
    """A signed note in force, and the placements it applies to."""

    label: str
    text: str
    limit_ids: tuple[str, ...]
    placements: tuple[tuple[str, str], ...]  # (ad_id, scope_id)

    @property
    def ad_ids(self) -> set[str]:
        return {ad_id for ad_id, _ in self.placements}


@dataclass(frozen=True)
class TestTerms:
    """The stated price, size and dates of one possible test. None means not stated."""

    quote: str
    source_id: str
    name: str
    media_per_arm_usd: Fraction | None
    setup_fee_usd: Fraction | None
    total_cost_usd: Fraction | None
    people_needed_per_arm: int | None
    people_available_per_arm: int | None
    people_per_arm_per_day: int | None
    start_date: str | None
    review_days: int | None
    results_due: str | None


@dataclass(frozen=True)
class Reading:
    """Everything the request and its notes ask for, after all checks."""

    rules: list[rules.Rule] = field(default_factory=list)
    conditions: dict[tuple[str, str], list[Condition]] = field(default_factory=dict)  # by placement
    crops: dict[tuple[str, str], int] = field(default_factory=dict)  # by placement, top percent
    test_terms: list[TestTerms] = field(default_factory=list)
    asks: dict[str, str] = field(default_factory=dict)  # topic -> quote
    unhandled: list[dict[str, str]] = field(default_factory=list)
    problem: str | None = None

    @property
    def is_flagged(self) -> bool:
        """A flagged case needs a closer look before its plan can be trusted."""
        return self.problem is not None or bool(self.unhandled)


def notes_in_force(results: Sequence[Result]) -> list[Note]:
    """Collect the notes in force for fundable placements. Identical notes are merged.

    Two notes also count as identical if one only adds a sentence before the other.
    """
    found: dict[str, list[Result]] = {}
    for row in results:
        if row.can_be_funded and row.limit:
            found.setdefault(row.limit.note, []).append(row)
    merged: dict[str, list[Result]] = {}
    for text in sorted(found, key=len):
        base = next((other for other in merged if text.endswith(" " + other)), text)
        merged.setdefault(base, []).extend(found[text])
    return [
        Note(
            label=f"note_{number}",
            text=text,
            limit_ids=tuple(dict.fromkeys(row.limit.source_id for row in rows)),
            placements=tuple(dict.fromkeys((row.ad_id, row.scope_id) for row in rows)),
        )
        for number, (text, rows) in enumerate(merged.items(), 1)
    ]


def _safe(text: str | None) -> str:
    """Stop text in the data from closing its tag early."""
    return (text or "").replace("</", "< /")


def request_content(case: Case, results: Sequence[Result], notes: Sequence[Note]) -> str:
    """Build the message. Hidden records are never mentioned."""
    request = case.request
    ads, scopes, metrics = {}, {}, set()
    for item in case.deliveries:
        if item.scope["eligible"] == 1:
            ads[item.ad["ad_id"]] = item.ad
            scopes[item.scope["scope_id"]] = item.scope
    for row in results:
        metrics |= {rate.metric for rate in row.other_rates if row.can_be_funded}

    lines = [
        f"Decision date: {request['as_of']}",
        f"Goal: {request['objective']}",
        f"Main limit: {request['secondary_metric']} {request['secondary_operator']} {request['secondary_limit_pct']}%",
        f"Budget: ${request['budget_usd']}",
        f"Incentive paid per outcome: ${request['incentive_cost_usd'] or 0}",
        f"Other audited metrics: {', '.join(sorted(metrics)) or 'none'}",
        "",
        "Approved placements:",
    ]
    for scope_id, scope in sorted(scopes.items()):
        place = ", ".join(str(scope[name]) for name in ("region", "country", "audience", "channel", "device") if scope[name])
        cap = scope["max_spend_usd"]
        room = "no cap" if cap is None else f"cap ${cap:g}{', so nothing can be spent here' if not cap else ''}"
        lines.append(f"- {scope_id}: {place}; {room}")
    lines += ["", "Ads:"]
    for ad_id, ad in sorted(ads.items()):
        files = media_files(ad)
        kind = "text only" if not files else "video" if is_video(files[0]) else "image" if len(files) == 1 else "carousel"
        lines.append(f"- {ad_id} ({kind}), button: {_safe(ad['cta']) or 'none'}\n  <caption>{_safe(ad['ad_copy'])}</caption>")
    lines += ["", f"<request>{_safe(request['question'])}</request>"]
    for note in notes:
        where = "; ".join(f"{ad_id} in {scope_id}" for ad_id, scope_id in note.placements)
        lines.append(f'<note label="{note.label}" applies_to="{where}">{_safe(note.text)}</note>')
    return "\n".join(lines)


# --- The answer format ---

TEXT: dict[str, Any] = {"type": "string"}
WHOLE: dict[str, Any] = {"type": "integer"}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _list(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


def _one_of(values: Sequence[str]) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


MONEY_FIELDS = {"amount_usd", "value_usd", "limit_pct", "media_per_arm_usd", "setup_fee_usd", "total_cost_usd"}
WHOLE_FIELDS = {
    "count", "counted", "unresolved", "total", "review_days",
    "people_needed_per_arm", "people_available_per_arm", "people_per_arm_per_day",
}  # fmt: skip
LIST_FIELDS = {"ad_ids", "overlaps"}
RULE_FIELDS = {
    kind: [item.name for item in fields(form) if item.name not in ("quote", "source_id")]
    for kind, form in rules.KINDS.items()
}
BUY_FIELDS = [item.name for item in fields(rules.Buy)]
TERM_FIELDS = [item.name for item in fields(TestTerms) if item.name not in ("quote", "source_id", "name")]


def _entry(**extra: dict[str, Any]) -> dict[str, Any]:
    """A quote with a list of details, each with a name and a value."""
    return _object({**extra, "quote": TEXT, "source": TEXT, "details": _list(_object({"item": TEXT, "value": TEXT}))})


# The API refuses large forms, so Claude gives details as plain names and values.
# `unpack` rebuilds the full form and refuses anything that does not belong in it.
SCHEMA = _object(
    {
        "rules": _list(_entry(kind=_one_of(list(rules.KINDS)))),
        "creative_conditions": _list(_object({"quote": TEXT, "source": TEXT})),
        "approved_crop": _list(_object({"quote": TEXT, "source": TEXT, "top_percent": WHOLE})),
        "test_terms": _list(_entry(name=TEXT)),
        "asks": _list(_object({"topic": _one_of(ASKS), "quote": TEXT})),
        "unhandled": _list(_object({"quote": TEXT, "source": TEXT, "why": TEXT})),
    }
)


def _value(name: str, text: str) -> Any:
    """Convert one detail from text. Money stays as text, because `rules.money` reads it exactly."""
    text = text.strip()
    if name in WHOLE_FIELDS:
        try:
            return int(text)
        except ValueError:
            raise RuleError(f"{name} is not a whole number: {text!r}") from None
    if name in MONEY_FIELDS:
        return text.removeprefix("$").removesuffix("%").replace(",", "")
    if name in LIST_FIELDS:
        return [part.strip() for part in text.split(",") if part.strip()]
    if name == "buys":
        parts = [part.strip() for part in text.split(",")]
        if len(parts) != len(BUY_FIELDS):
            raise RuleError(f"A buy needs {len(BUY_FIELDS)} values: {', '.join(BUY_FIELDS)}")
        try:
            return [*parts[:2], parts[2].removeprefix("$"), *map(int, parts[3:])]
        except ValueError:
            raise RuleError(f"A buy has a count that is not a whole number: {text!r}") from None
    return text


def _details(raw: Mapping[str, Any], allowed: Sequence[str], what: str) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for detail in raw["details"]:
        name = detail["item"]
        if name not in allowed:
            raise RuleError(f"{what} has no detail called {name!r}. It has: {', '.join(allowed) or 'none'}")
        value = _value(name, detail["value"])
        if name == "buys":
            found.setdefault("buys", []).append(dict(zip(BUY_FIELDS, value)))
        elif name in found:
            raise RuleError(f"{what}: {name} is given twice")
        else:
            found[name] = value
    return found


def unpack(answer: Mapping[str, Any]) -> dict[str, Any]:
    """Turn Claude's flat answer into the full form that the checks use."""
    crops = answer["approved_crop"]
    if len(crops) > 1:
        raise RuleError("Only one approved crop is possible")

    def entry(raw: Mapping[str, Any], allowed: Sequence[str], what: str) -> dict[str, Any]:
        base = {name: value for name, value in raw.items() if name != "details"}
        return base | _details(raw, allowed, what)

    return {
        **answer,
        "rules": [entry(raw, RULE_FIELDS[raw["kind"]], raw["kind"]) for raw in answer["rules"]],
        "approved_crop": crops[0] if crops else None,
        "test_terms": [
            dict.fromkeys(TERM_FIELDS) | entry(raw, TERM_FIELDS, "test_terms") for raw in answer["test_terms"]
        ],
    }


# --- The checks ---


def numbers_in(text: str) -> set[Fraction]:
    """Return every number in a text, written as digits or as a word."""
    found = {Fraction(item.replace(",", "")) for item in re.findall(r"\d[\d,]*(?:\.\d+)?", text.rstrip(","))}
    found |= {Fraction(NUMBER_WORDS[word]) for word in re.findall(r"[a-z]+", text.lower()) if word in NUMBER_WORDS}
    return found


def _has_date(text: str, value: str) -> bool:
    """Accept 2026-01-31 and January 31."""
    if value in text:
        return True
    day = date.fromisoformat(value)
    return re.search(rf"\b{calendar.month_name[day.month]} {day.day}\b", text) is not None


def _later_dates(text: str, cutoff: str) -> list[str]:
    """Dates in a text that come after the decision date, such as 2026-01-31 or January 31."""
    start = date.fromisoformat(cutoff)
    days = (start + timedelta(days=number) for number in range(1, 366))
    return [day.isoformat() for day in days if _has_date(text, day.isoformat())]


def _require_numbers(values: Sequence[Fraction | int | None], quote: str, what: str) -> None:
    present = numbers_in(quote)
    for value in values:
        if value is not None and Fraction(value) not in present:
            raise RuleError(f"{what}: {float(value):g} is not in its quote")


class _Checker:
    """Checks one answer from Claude against the sources it was given."""

    def __init__(self, case: Case, results: Sequence[Result], notes: Sequence[Note]) -> None:
        self.case = case
        self.notes = {note.label: note for note in notes}
        self.placements = list(dict.fromkeys((row.ad_id, row.scope_id) for row in results if row.can_be_funded))
        self.ad_ids = {ad_id for ad_id, _ in self.placements}
        self.regions = {row.scope_id: row.scope["region"] for row in results if row.can_be_funded}
        self.metrics = {rate.metric for row in results if row.can_be_funded for rate in row.other_rates}

    def source(self, item: Mapping[str, Any]) -> tuple[str, list[tuple[str, str]]]:
        """Check the quote. Return the record ID behind it, and the placements it covers."""
        label, quote = item.get("source", REQUEST), item["quote"]
        if label == REQUEST:
            text, source_id, placements = self.case.request["question"], self.case.id, self.placements
        elif label in self.notes:
            note = self.notes[label]
            text, source_id, placements = note.text, note.limit_ids[0], list(note.placements)
        else:
            raise RuleError(f"Unknown source: {label!r}")
        if not quote.strip() or quote not in text:
            raise RuleError(f"This quote is not in {label}, word for word: {quote!r}")
        return source_id, placements

    def rule(self, raw: Mapping[str, Any]) -> rules.Rule:
        source_id, placements = self.source(raw)
        values = {name: value for name, value in raw.items() if name != "source"}
        rule = rules.parse_rule(values | {"source_id": source_id})
        quote, kind = rule.quote, raw["kind"]
        covered = {ad_id for ad_id, _ in placements}

        match rule:
            case rules.MinimumOutcomes():
                _require_numbers([rule.count], quote, kind)
            case rules.SharedCap():
                self.known_ads(rule.ad_ids)
                for ad_id in rule.ad_ids:
                    self.named(ad_id, quote, kind)
                # Remove the dates and IDs, so that their digits cannot pass for an amount.
                _require_numbers([rule.amount_usd], _without_codes(quote), kind)
                for day in (rule.published_on, rule.effective_on):
                    if not _has_date(quote, day):
                        raise RuleError(f"{kind}: the date {day} is not in its quote")
            case rules.SignedValue():
                self.known_ads([rule.ad_id])
                if raw["source"] == REQUEST:
                    self.named(rule.ad_id, quote, kind)
                    pair = rf"\$?{float(rule.value_usd):g}0*(?:\.0+)?(?: per [a-z ]+)? for {rule.ad_id}\b"
                    if not re.search(pair, quote):
                        raise RuleError(f"{kind}: the quote does not give {float(rule.value_usd):g} to {rule.ad_id}")
                elif rule.ad_id not in covered:
                    raise RuleError(f"{kind}: this note does not apply to {rule.ad_id}")
                _require_numbers([rule.value_usd], _without_codes(quote), kind)
            case rules.OtherLimit():
                if rule.metric not in self.metrics:
                    raise RuleError(f"{kind}: {rule.metric!r} is not one of the other audited metrics")
                _require_numbers([rule.limit_pct], quote, kind)
            case rules.BookingOption():
                for buy in rule.buys:
                    self.known_ads([buy.ad_id])
                    self.named(buy.ad_id, quote, kind)
                    if (buy.ad_id, buy.scope_id) not in self.placements:
                        raise RuleError(f"{kind}: {buy.ad_id} has no approved placement {buy.scope_id}")
                    if self.regions[buy.scope_id] not in quote:
                        raise RuleError(f"{kind}: {self.regions[buy.scope_id]} is not in the quote")
                    counts = [buy.amount_usd, buy.outcomes, buy.numerator, buy.denominator]
                    _require_numbers(counts, _without_codes(quote), kind)
            case rules.MarketLimit():
                _require_numbers([rule.limit_pct], quote, kind)
            case rules.TestOnlyIfZero():
                self.known_ads([rule.ad_id])
                self.named(rule.ad_id, quote, kind)
            case rules.WorstCase():
                self.known_ads([rule.ad_id])
                _require_numbers([rule.counted, rule.unresolved, rule.total], quote, kind)
        return rule

    def known_ads(self, ad_ids: Sequence[str]) -> None:
        if unknown := set(ad_ids) - self.ad_ids:
            raise RuleError(f"These ads cannot be funded in this case: {sorted(unknown)}")

    @staticmethod
    def named(ad_id: str, quote: str, kind: str) -> None:
        if not re.search(rf"\b{ad_id}\b", quote):
            raise RuleError(f"{kind}: {ad_id} is not in its quote")

    def terms(self, raw: Mapping[str, Any]) -> TestTerms:
        source_id, _ = self.source(raw)
        quote = raw["quote"]
        values = {name: raw[name] for name in TERM_FIELDS}
        for name in MONEY_FIELDS & values.keys():
            values[name] = None if values[name] is None else rules.money(values[name])
        dates = {"start_date", "results_due"}
        _require_numbers([value for name, value in values.items() if name not in dates], quote, "test_terms")
        for name in dates:
            if values[name] is not None and not _has_date(quote, rules.day(values[name])):
                raise RuleError(f"test_terms: the date {values[name]} is not in its quote")
        # A skipped review time would silently give a result date that is too early.
        if values["start_date"] and values["review_days"] is None:
            label = raw.get("source", REQUEST)
            text = self.case.request["question"] if label == REQUEST else self.notes[label].text
            if stated := REVIEW_TIME.search(text):
                raise RuleError(f"test_terms: the source states a review time: {stated[0]!r}. Quote it and fill in review_days")
        return TestTerms(quote=quote, source_id=source_id, name=raw["name"], **values)

    def read(self, answer: Mapping[str, Any]) -> Reading:
        found = Reading(rules=[self.rule(raw) for raw in answer["rules"]])
        for number, raw in enumerate(answer["creative_conditions"], 1):
            _, placements = self.source(raw)
            for placement in placements:
                found.conditions.setdefault(placement, []).append(Condition(f"c{number}", raw["quote"]))
        if crop := answer["approved_crop"]:
            _, placements = self.source(crop)
            if not 0 < crop["top_percent"] < 100:
                raise RuleError(f"Invalid crop: {crop['top_percent']}%")
            _require_numbers([crop["top_percent"]], crop["quote"], "approved_crop")
            found.crops.update({placement: crop["top_percent"] for placement in placements})
        found.test_terms.extend(self.terms(raw) for raw in answer["test_terms"])
        if any(item.start_date for item in found.test_terms) and not any(item.results_due for item in found.test_terms):
            if dates := _later_dates(self.case.request["question"], self.case.request["as_of"]):
                raise RuleError(
                    f"test_terms: the request names {', '.join(dates)}. Add a separate entry, quoted from the request, "
                    "with results_due as the date by which the client needs the result"
                )
        for raw in answer["asks"]:
            self.source(raw)
            found.asks.setdefault(raw["topic"], raw["quote"])
        for raw in answer["unhandled"]:
            source_id, _ = self.source(raw)
            found.unhandled.append({"quote": raw["quote"], "source_id": source_id, "why": raw["why"]})
        rules.signed_values(found.rules)
        rules.shared_caps_in_force(found.rules, self.case.request["as_of"])
        return found


def _without_codes(text: str) -> str:
    """Remove ad IDs and ISO dates."""
    return re.sub(r"\bad_\d+\b|\b\d{4}-\d\d-\d\d\b", " ", text)


def read_request(
    claude: Claude,
    case: Case,
    results: Sequence[Result],
    record: Recorder,
    report: Callable[[str], None] = lambda text: None,
) -> Reading:
    """Read the rules of one request. A wrong answer gets two corrections, then a flag."""
    notes = notes_in_force(results)
    checker = _Checker(case, results, notes)
    system = (config.PROMPTS_DIR / "read_request.md").read_text(encoding="utf-8")
    content = [request_content(case, results, notes)]
    problem, rejected = "", []
    for attempt in (1, 2, 3):
        try:
            answer = claude.ask(f"read request {case.id}", system, content, SCHEMA, record, max_tokens=6_000)
            return checker.read(unpack(answer))
        except RuleError as error:
            problem = str(error)
        except ClaudeError as error:
            if error.is_temporary:
                raise
            problem = str(error)
        report(f"{case.id}, attempt {attempt}: {problem}")
        rejected.append(problem)
        content = [
            content[0],
            f"A check in code rejected an earlier answer to this request: {' Then: '.join(rejected)}\n"
            "Read the sources again and give a complete, corrected answer.",
        ]
    return Reading(problem=problem)
