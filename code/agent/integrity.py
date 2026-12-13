"""Fail-closed check that every binding condition in a request was read before money is allocated.

assess() accounts for the whole question in a coverage ledger: each span is an enforced rule, a restatement of a field,
or a clause compiled into a typed requirement (compiler.py). A requirement that is not enforced stops the case, whether
or not it was understood. A clause the compiler cannot type is read a second time when a resolver is given; without one
it stops the case. So do a rule whose terms could not be read, a disagreement with the structured fields and an
unreadable field.
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from datetime import date

from . import compiler, grammar, semantics, textrules
from .data import Store

# Worst status wins.
STATUSES = ("complete", "ambiguous", "unsupported", "conflicting", "failed")
OBJECTIVES = ("cost_per_outcome", "max_confirmed_outcomes", "net_value")
OPERATORS = ("<=", ">=")
# A second reading may dismiss an untyped clause only below this probability that it is a requirement.
DOUBT = 0.2


@dataclass
class Constraint:
    type: str
    rule: str
    text: str
    span: tuple[int, int]
    params: dict = field(default_factory=dict)


@dataclass
class Issue:
    status: str
    code: str
    detail: str
    text: str = ""
    span: tuple[int, int] | None = None


@dataclass
class Entry:
    """One accounted span of the question."""
    span: tuple[int, int]
    text: str
    kind: str  # mandatory, preference, objective, context or unresolved
    status: str  # applied, standing, restated, duplicate, known, background, noted, unresolved or conflicting
    source: str  # rule, restatement, wording, signal or model
    requirement: str = ""
    value: dict | None = None
    reason: str = ""
    scope: str = ""
    operator: str = ""
    units: str = ""
    temporal: str = ""
    interpretation: str = "understood"  # understood, partial or unknown
    enforcement: str = ""  # enforced, satisfied_by_design, relied_on_data, not_required, noted or a stop value


@dataclass
class Report:
    status: str
    constraints: list[Constraint]
    recognized: list[dict]
    issues: list[Issue]
    absent: list[str]  # supported rule families with no wording in this request
    spec: dict
    ledger: list[Entry] = field(default_factory=list)

    @property
    def preferences(self) -> list[str]:
        """Optional suggestions that the allocation does not apply."""
        return [e.text for e in self.ledger if e.kind == "preference"]

    @property
    def ok(self) -> bool:
        return self.status == "complete"

    def record(self) -> dict:
        """Machine-readable form for the trace."""
        return {"status": self.status, "constraints": [asdict(c) for c in self.constraints],
                "recognized": self.recognized, "issues": [asdict(i) for i in self.issues],
                "absent_rule_types": self.absent, "ledger": [asdict(e) for e in self.ledger]}


def sentences(question: str) -> list[tuple[int, int]]:
    """Spans of the sentences, splitting before any capital or digit so an appended sentence stays separate."""
    spans, start = [], 0
    for found in re.finditer(r"(?:(?<=[.?!])|(?<=[.?!]’)|(?<=[.?!]”))\s+(?=[A-Za-z0-9‘“'$])", question):
        before = question[start:found.start()]
        # A full stop inside the quoted draft question does not end the sentence that quotes it.
        if before.count("‘") > len(re.findall(r"[.?!]’", before)):
            continue
        spans.append((start, found.start()))
        start = found.end()
    spans.append((start, len(question.rstrip())))
    return [(a, b) for a, b in spans if b > a]


def _fields(row: dict) -> list[Issue]:
    issues = []

    def bad(code: str, detail: str) -> None:
        issues.append(Issue("failed", code, detail))

    if row.get("objective") not in OBJECTIVES:
        bad("unknown_objective", f"objective {row.get('objective')!r} is not supported")
    if row.get("secondary_operator") not in OPERATORS:
        bad("unknown_operator", f"secondary operator {row.get('secondary_operator')!r} is not supported")
    for name, low in (("budget_usd", -1.0), ("secondary_limit_pct", None)):
        try:
            value = float(row[name])
            if not math.isfinite(value) or (low is not None and value <= low):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            bad("invalid_number", f"{name} {row.get(name)!r} is missing or invalid")
    try:
        date.fromisoformat(row.get("as_of") or "")
    except ValueError:
        bad("invalid_cutoff", f"as_of {row.get('as_of')!r} is not a date")
    for name in ("success_event", "secondary_metric", "campaign_id"):
        if not (row.get(name) or "").strip():
            bad("missing_field", f"{name} is empty")
    return issues


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _restatements(row: dict, question: str) -> tuple[list[Issue], list[tuple[int, int]]]:
    """Budget and limit wording must agree with the structured fields; returns the spans it explains."""
    issues, spans = [], []
    for operator, pattern in grammar.RESTATES_LIMIT:
        for found in re.finditer(pattern, question):
            stated = _number(found.group("pct"))
            spans.append(found.span())
            if stated != _number(row["secondary_limit_pct"]):
                issues.append(Issue("conflicting", "limit_disagrees", f"the text states {stated}% but the request field "
                                    f"is {row['secondary_limit_pct']}%", found.group(0), found.span()))
            if operator and operator != row["secondary_operator"]:
                issues.append(Issue("conflicting", "operator_disagrees", f"the text reads as {operator} but the request "
                                    f"field is {row['secondary_operator']}", found.group(0), found.span()))
    budget = _number(row["budget_usd"])
    for pattern in grammar.RESTATES_BUDGET:
        for found in re.finditer(pattern, question, re.I):
            spans.append(found.span())
            if _number(found.group("usd")) != budget:
                issues.append(Issue("conflicting", "budget_disagrees", f"the text states ${found.group('usd')} but the "
                                    f"request field is ${row['budget_usd']}", found.group(0), found.span()))
    return issues, spans


def _agrees(row: dict, said: tuple[str, str, float], text: str, span: tuple[int, int]) -> list[Issue]:
    name, operator, value = said
    found = []
    if name == "budget" and value != _number(row["budget_usd"]):
        found.append(("budget_disagrees", f"${value:g} but the request field is ${row['budget_usd']}"))
    if name == "limit":
        if value != _number(row["secondary_limit_pct"]):
            found.append(("limit_disagrees", f"{value:g}% but the request field is {row['secondary_limit_pct']}%"))
        if operator != row["secondary_operator"]:
            found.append(("operator_disagrees", f"{operator} but the request field is {row['secondary_operator']}"))
    return [Issue("conflicting", code, f"the text states {detail}", text, span) for code, detail in found]


# Rules that may be stated once. A second, different statement is a contradiction; an identical one is a duplicate.
SINGLE_VALUED = ("min_outcomes", "shared_cap_ads", "shared_cap_amount", "signed_values", "market_cap", "test_if_zero",
                 "crop", "test_floor", "worst_case_rule", "placement")


def _deduplicate(constraints: list[Constraint]) -> tuple[list[Constraint], list[Issue], list[dict]]:
    kept, issues, duplicates, seen = [], [], [], {}
    for c in constraints:
        if c.rule not in SINGLE_VALUED:
            kept.append(c)
            continue
        dated = re.search(r"\d{4}-\d\d-\d\d", c.text) if c.rule == "shared_cap_amount" else None
        key = (c.rule, dated.group(0) if dated else "")
        said = re.sub(r"\s+", " ", semantics.normalize(c.text)).lower()
        if key not in seen:
            seen[key] = said
            kept.append(c)
        elif seen[key] == said:
            duplicates.append({"role": "duplicate", "span": list(c.span), "text": c.text})
        else:
            kept.append(c)
            issues.append(Issue("conflicting", "two_values", f"{c.type} is stated twice with different terms", c.text,
                                c.span))
    return kept, issues, duplicates


def _leftover(question: str, start: int, end: int, taken: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Parts of one sentence that no enforced rule covers."""
    parts, at = [], start
    for a, b in sorted(taken):
        if b <= at or a >= end:
            continue
        if a > at:
            parts.append((at, a))
        at = max(at, b)
    if at < end:
        parts.append((at, end))
    return [(a, b) for a, b in parts if re.search(r"\w", question[a:b])]


def _clauses(question: str, start: int, end: int) -> list[tuple[int, int]]:
    """Spans of the clauses of one stretch of text: at punctuation and before words that turn it."""
    cuts = [start]
    for found in re.finditer(r"(?<=[;:])\s+|(?<=,)\s+(?=and (?:keep|put|skip|pause|stop|exclude|avoid|only|never|no|not|do|don|then|the|with|half|use|"
                             r"run|show|if|when|explain|propose|say|decide|how|what|give)\b)|(?<=,)\s+(?=(?:but|so|then|yet|though|although|while|with|without|except|"
                             r"excluding|unless|if|once|when|keeping|using|leaving|favou?ring|capped|halting|including|keep|"
                             r"put|skip|pause|stop|exclude|avoid|only|never|no|not|do|don)\b)|\s+(?=[—–(])|\s+(?=(?:but|though|although|except|unless|whereas)\b)",
                             question[start:end]):
        cuts.append(start + found.end())
    cuts.append(end)
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if re.search(r"\w", question[a:b])]



# A statement that a route has closed can be checked against the ad limits; only then is it left to the records.
_CLOSED = re.compile(r"\b(?:has|have) stopped (?:taking|accepting) (?:appointments|bookings|orders)\b", re.I)
_store: Store | None = None


def _records() -> Store:
    global _store
    _store = _store or Store()
    return _store


def _names_every_market(row: dict, clause: str) -> bool:
    """Naming all of the campaign's markets chooses nothing; naming some of them does."""
    regions = {scope.get("region", "") for scope in _records().scopes.get(row["case_id"], [])}
    rest, named = clause, bool(regions)
    for region in regions:
        short = re.sub(r"^US ", "", region)  # "the Eastern and Pacific audiences"
        named = named and bool(short) and short in rest
        rest = rest.replace(region, " ").replace(short, " ")
    return named and not compiler._TARGET.search(rest)


def _leaves_out_a_fundable_market(row: dict, clause: str) -> bool:
    """A named market narrows nothing when the ad limits leave no spend anywhere else."""
    records = _records()
    scopes = records.scopes.get(row["case_id"], [])
    named = [s for s in scopes if s.get("region") and re.sub(r"^US ", "", s["region"]) in clause]
    return bool(named) and any(
        float(limit["max_spend_usd"]) > 0
        for s in scopes if s.get("region") not in {n.get("region") for n in named}
        for limit in records.limits.get(s["scope_id"], []))


def _closed_in_records(row: dict, clause: str) -> bool:
    found = _CLOSED.search(clause)
    if not found or compiler._unexplained(clause[:found.start()] + clause[found.end():], "", []):
        return False
    store = _records()
    return any(float(limit["max_spend_usd"]) == 0
               for scope in store.scopes.get(row["case_id"], []) if scope.get("region", "") in clause
               for limit in store.limits.get(scope["scope_id"], []))


def assess(row: dict, resolver=None, escalate: bool = False) -> Report:
    """`resolver(row, [(clause, sentence, question kind)])` returns one probability table per item, or None.

    It only reads clauses the compiler could not type. With `escalate` it also reads clauses typed as context, and can
    then only add a stop.
    """
    question = row.get("question") or ""
    issues = _fields(row)
    spec: dict = {"family": "greedy"}
    if not question.strip():
        issues.append(Issue("failed", "empty_request", "the question is empty"))
    try:
        spec = textrules.parse_request(row)
    except Exception as err:  # a half-read rule must stop the run for this case, never crash it or pass
        issues.append(Issue("failed", "parser_error", f"{type(err).__name__}: {err}"[:200]))
    if any(i.status == "failed" for i in issues):
        return Report("failed", [], [], issues, [], spec)

    constraints: list[Constraint] = []
    for name, kind, pattern in grammar.ENFORCED:
        for found in re.finditer(pattern, question):
            params = {k: v for k, v in found.groupdict().items() if v is not None}
            constraints.append(Constraint(kind, name, found.group(0), found.span(), params))
    restated, spans = _restatements(row, question)
    issues += restated
    taken = [c.span for c in constraints if c.text.endswith(".")]
    constraints, extra, repeated = _deduplicate(constraints)
    issues += extra
    ledger = [Entry(c.span, c.text, "mandatory", "applied", "rule", c.type, c.params or None) for c in constraints]
    ledger += [Entry(tuple(d["span"]), d["text"], "mandatory", "duplicate", "rule") for d in repeated]
    pending: list[tuple[Entry, str]] = []  # clauses only a second reading could settle, with their sentence

    def stop(status: str, code: str, why: str, entry: Entry) -> None:
        issues.append(Issue(status, code, why, entry.text, entry.span))

    for start, end in sentences(question):
        sentence = question[start:end]
        inside = [s for s in taken if s[0] < end and s[1] > start]
        act = ""  # a clause without a verb of its own belongs to the act before it
        for a, b in _leftover(question, start, end, inside):
            a += len(question[a:b]) - len(question[a:b].lstrip(" ,;"))
            text = question[a:b].rstrip()
            span = (a, a + len(text))
            said = semantics.restatement(text, row["secondary_metric"])
            if said:
                agrees = _agrees(row, said, text, span)
                issues += agrees
                ledger.append(Entry(span, text, "mandatory", "conflicting" if agrees else "restated", "restatement",
                                    "secondary_limit" if said[0] == "limit" else said[0],
                                    {"operator": said[1], "value": said[2]}, operator=said[1],
                                    enforcement="conflicting" if agrees else "enforced"))
                continue
            if any(x <= a and span[1] <= y for x, y in spans):  # wording that repeats a field
                ledger.append(Entry(span, text, "mandatory", "restated", "restatement", "field", enforcement="enforced"))
                continue
            for x, y in _clauses(question, *span):
                whole = question[x:y].rstrip()
                clause = whole  # what an enforced rule already read inside this clause is not compiled again
                for item in constraints:
                    i, j = max(item.span[0], x), min(item.span[1], x + len(whole))
                    if i < j:
                        clause = clause.replace(question[i:j], " ")
                own = compiler.act_of(clause, sentence)
                act = own or act
                found = compiler.compile_clause(clause, sentence, row, act, inherited=not own)
                entry = Entry((x, x + len(whole)), whole, "mandatory", "standing", "compiler", found.type,
                              found.value or None, found.reason, found.scope, found.operator, found.units,
                              found.temporal, found.interpretation, found.enforcement)
                ledger.append(entry)
                delivery = found.value.get("delivery") if found.type == "evidence" else None
                if delivery and found.enforcement == "enforced" and spec.get("reference_delivery") != delivery:
                    entry.enforcement, entry.interpretation = "unsupported", "partial"
                    entry.reason = f"asks for {delivery} as the reference, which the allocation would not apply"
                if entry.enforcement in compiler.STOP and _closed_in_records(row, whole):
                    entry.enforcement, entry.requirement = "relied_on_data", "eligibility"
                    entry.reason = "the ad limits record no remaining spend where this says the route has closed"
                if entry.requirement == "allocation" and entry.reason.startswith("the placement the client"):
                    if _leaves_out_a_fundable_market(row, whole):
                        entry.enforcement, entry.interpretation = "unsupported", "partial"
                        entry.reason = "asks for a placement in some of the campaign's markets only"
                if entry.reason.startswith("an instruction that names where") and _names_every_market(row, whole):
                    entry.enforcement, entry.requirement = "satisfied_by_design", "allocation"
                    entry.reason = "names every market the campaign covers"
                if found.value.get("deadline") and not spec.get("result_deadline"):
                    entry.enforcement, entry.interpretation = "unsupported", "partial"
                    entry.reason = "a date the allocation would not check"
                if entry.enforcement == "undetermined":
                    pending.append((entry, sentence))
                elif entry.enforcement == "conflicting":
                    entry.status = "conflicting"
                    stop("conflicting", "field_disagrees", entry.reason, entry)
                elif entry.enforcement in compiler.STOP:
                    entry.status = "unresolved"
                    bare = "$" not in clause and re.search(
                        r"\b(?:cap|limit|ceiling|maximum|minimum|budget|spend)\b[^.]*?\b\d+(?:\.\d+)?"
                        r"(?![\d.]*\s?(?:%|percent|dollars))", clause, re.I)
                    if bare:
                        stop("ambiguous", "number_without_unit", "a limit is given without a unit", entry)
                    elif entry.enforcement == "needs_clarification":
                        stop("ambiguous", "needs_clarification", entry.reason, entry)
                    else:
                        stop("unsupported", "unrecognized_condition", entry.reason, entry)
                else:
                    entry.kind, entry.status = {
                        "preference": ("preference", "noted"), "reporting": ("objective", "known"),
                        "objective": ("objective", "known"), "context": ("context", "background"),
                        "budget": ("mandatory", "restated"), "secondary_limit": ("mandatory", "restated"),
                    }.get(found.type, ("mandatory", "standing"))
                    if escalate and resolver and found.type == "context":
                        pending.append((entry, sentence))

    readings = resolver(row, [(e.text, s, "meaning") for e, s in pending]) if resolver and pending else None
    for (entry, _), reading in zip(pending, readings or [None] * len(pending)):
        escalated = entry.requirement == "context"
        if reading is None:
            code = "unrecognized_condition" if resolver is None else "second_reading_unavailable"
            entry.kind = entry.status = "unresolved"
            entry.enforcement = "needs_clarification"
            stop("unsupported", code, f"unresolved: {entry.reason}", entry)
            continue
        entry.source = "model"
        entry.reason = ", ".join(f"{k} {v:.2f}" for k, v in sorted(reading.items()))
        # "Send it by Thursday" is not just a request for output: nothing here keeps a deadline.
        timed = max(reading, key=reading.get) == "output" and compiler._SCHEDULED.search(entry.text)
        if reading.get("requirement", 0.0) >= (0.5 if escalated else DOUBT) or timed:
            entry.kind = entry.status = "unresolved"
            entry.requirement, entry.enforcement, entry.interpretation = "unknown", "needs_clarification", "partial"
            stop("ambiguous", "possible_requirement", "it may be a requirement; confirm before money is allocated",
                 entry)
        else:
            entry.kind, entry.status, entry.requirement, entry.enforcement = {
                "idea": ("preference", "noted", "preference", "noted"),
                "output": ("objective", "noted", "reporting", "not_required")}.get(
                    max(reading, key=reading.get), ("context", "background", "context", "not_required"))

    # A rule with a free text slot must not have read an addition as part of its value.
    for item in constraints:
        slot = re.search(r"(?:shipped creative to use|A rollout ad can use) (.+)\.$", item.text)
        if slot and compiler.RIDER.search(slot.group(1)):
            entry = Entry(item.span, item.text, "unresolved", "unresolved", "compiler", "unknown",
                          reason="the rule's wording carries an addition", interpretation="partial",
                          enforcement="unsupported")
            ledger.append(entry)
            stop("unsupported", "unrecognized_condition", entry.reason, entry)
    ledger.sort(key=lambda e: e.span)
    recognized = [{"role": e.requirement or e.kind, "span": list(e.span), "text": e.text} for e in ledger
                  if e.status in ("known", "standing", "restated", "background")]

    found_types = {c.type for c in constraints}
    absent = []
    for kind, trigger in grammar.TRIGGERS.items():
        hit = re.search(trigger, question, re.I)
        if kind not in found_types and not hit:
            absent.append(kind)
        elif kind not in found_types:
            issues.append(Issue("ambiguous", "uninterpretable_rule", f"wording about {kind} is present but its terms "
                                "could not be read", hit.group(0), hit.span()))

    families = {c.type for c in constraints if c.type in ("single_booking", "bundle")}
    if len(families) > 1:
        issues.append(Issue("conflicting", "two_allocation_families", "both single-booking and fixed-option wording"))
    for kind, key in (("min_outcomes", "n"), ("per_market_cap", "pct")):
        stated = {c.params.get(key) for c in constraints if c.type == kind}
        if len(stated) > 1:
            issues.append(Issue("conflicting", "two_values", f"{kind} is stated as {sorted(stated)}"))
    # The extracted constraint must actually have reached the solver.
    reaches = {"min_outcomes": "min_outcomes", "shared_cap": "shared_cap", "ad_values": "ad_values",
               "bundle": "bundle", "per_market_cap": "per_market_cap", "zero_metric": "zero_metric",
               "test_floor": "test_floor", "worst_case": "worst_case"}
    for kind in sorted(found_types):
        missing = (kind in reaches and reaches[kind] not in spec
                   and not (kind == "worst_case" and "unresolved" not in question))
        if missing or (kind == "single_booking" and spec["family"] == "greedy"):
            issues.append(Issue("failed", "constraint_not_applied", f"{kind} was read but the solver would ignore it"))

    status = max((i.status for i in issues), key=STATUSES.index, default="complete")
    return Report(status, constraints, recognized, issues, absent, spec, ledger)

