"""Compile the parts of a request that no enforced rule read into typed requirements.

Two questions are kept apart. Interpretation: what kind of thing is this, and what does it say (value, operator, units,
when and where it applies)? Enforcement: does this system actually apply it? A mandatory requirement that is understood
but not applied stops the case, exactly like one that is not understood.

Nothing here lists sentences or campaigns. A clause is typed from its verb, its mood and what it restricts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import semantics

# Enforcement values that let the case proceed, and those that stop it.
PROCEED = ("enforced", "satisfied_by_design", "relied_on_data", "not_required", "noted")
STOP = ("unsupported", "needs_clarification", "conflicting")


@dataclass
class Requirement:
    type: str  # budget, secondary_limit, metric_definition, evidence, eligibility, placement, temporal,
    #            conditional_rule, creative, reporting, objective, allocation, preference, context, unknown
    enforcement: str  # one of PROCEED or STOP, or "undetermined" when only a second reading could settle it
    interpretation: str = "understood"  # understood, partial or unknown
    value: dict = field(default_factory=dict)
    operator: str = ""
    units: str = ""
    scope: str = ""
    temporal: str = ""
    reason: str = ""


def _words(pattern: str) -> re.Pattern:
    return re.compile(rf"(?<![\w-])(?:{pattern})(?![\w-])", re.I)


# ---------------------------------------------------------------- what the clause restricts or depends on
# A word that rules something in or out. Each one needs an explanation before the clause may pass.
_LIMITER = _words(
    r"only|never|not|no|nothing|none|neither|except|unless|without|avoid\w*|exclud\w*|skip\w*|drop(?:ping|ped)?|halt\w*|"
    r"paus\w+|stop(?:s|ped|ping)?|ban(?:s|ned)?|remov\w*|leav(?:e|ing) out|left out|rather than|instead|solely|just (?=one|two|the |on |in |for )|"
    r"exclusively|at exactly|strictly|fully (?:used|utili[sz]ed|spent)|sold out|unavailable|suspended|off[ -]limits|forbid\w*|forbidden|prohibit\w*|mandatory|don't|cannot|can't|won't|must|at most|at least|"
    r"no more|less than|more than|maximum|minimum|capped|(?:cap|limit)(?:s|ed)? (?:[\w-]+ ){0,3}(?:to|at)(?= \$?\d)|half|halves|quarter|"
    r"a third|one third|two thirds|double|triple|twice|"
    r"evenly|equally|younger|older|newest|oldest|favou?r\w*|prefer\w*|keep\b[^.]*\boff")
_SCHEDULED = _words(
    r"mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?|weekends?|weekdays?|mornings?|evenings?|"
    r"nights?|january|february|march|april|june|july|august|september|october|november|december|until|till|"
    r"starting (?:on|from)|(?:after|before) (?:mon|tues|wednes|thurs|fri|satur|sun)day|month[- ]end|quarter[- ]end|noon")
# Verbs that move money or change what is live. After a condition they are an action nobody here will perform.
_ACT = (r"paus\w+|stop\w*|halt\w*|shift\w*|mov(?:e|es|ing)|reallocat\w*|reduc\w*|increas\w*|switch(?:es|ed|ing)?|cut(?:s|ting)?|"
        r"pull\w*|drop\w*|turn(?:ed)? off|scal\w+|boost\w*|replac\w*|swap\w*|redirect\w*|kill\w*|disabl\w*|freez\w*|"
        r"alert|notify|flag|adjust\w*|rebalanc\w*")
_CONDITION = _words(r"if|when|whenever|once|unless|as soon as|in case|should (?:the|it|they|our|any)")
_ACTION = _words(_ACT)
_MODIFY = (r"keep|hold|limit|cap|restrict|focus|prioriti[sz]e|favou?r|prefer|avoid|exclude|skip|drop|remove|cut|pause|"
           r"stop|halt|swap|replace|change|add|use|run|show|put|shift|move|reallocate|target|spend|send|concentrate|"
           r"stick|stay|make|ensure|lean|go|feature|display|include|leave|switch|reduce|increase|hide|avoid")
# "Could we keep ...?", "it would be good to focus ..." are requests to change something, however politely put.
_REQUESTED_CHANGE = re.compile(
    rf"\b(?:(?:can|could|would|will) (?:we|you|it be possible to)|would you mind|we (?:could|might|can|should)|let's|lets|"
    rf"i'?d (?:like|love|prefer|appreciate)|i would \w+|we(?:'d| would) (?:like|love|prefer)|(?:would|could|might|may) be "
    rf"(?:\w+ )?(?:great|good|best|ideal|helpful|wise|better|lovely|wonderful|nice)(?: (?:if|to))?|if (?:we|you) could|"
    rf"request(?:s|ed)? that|(?:please|kindly)|make sure|be sure to)\b[^.?]{{0,40}}?\b(?:(?:{_MODIFY}|limit|test|try|"
    rf"ensur)\w{{0,3}})\b", re.I)
# Said to be optional. A hedge alone ("maybe we should") is not enough: it may still be what the client expects.
_OPTIONAL = _words(
    r"if you (?:think|like|want|have time)|just (?:an idea|a thought)|no (?:need|obligation|pressure)|not (?:necessary|"
    r"required|urgent)|optional\w*|(?:at )?some point|down the (?:line|road)|in future(?=[.?!,]|$)|later on|i wonder|what "
    r"if|was (?:considering|thinking|wondering)|might want to (?:look|explore|consider)|worth (?:exploring|a look)|"
    r"food for thought|feel free to ignore|for another (?:day|time)")
_HEDGE = _words(r"maybe|perhaps|possibly|might|could we|would it|how about|we could|consider|wonder\w*")
_OBLIGATION = _words(r"needs? to|has to|have to|required|require[sd]?|should|please|kindly|make sure|ensure|we want|"
                     r"we(?:'d| would) like|expects?")
_SECOND = _words(r"we|us|our|you|your|i")

# ---------------------------------------------------------------- what kind of act the clause is
_ANALYSE = (r"report|explain|say|tell|compare|check|identify|cite|propose|recommend|suggest|design|specify|review|"
            r"calculate|estimate|reconstruct|verify|price|inspect|interpret|rank|find|show|state|give|assess|match|"
            r"reconcile|confirm|summari[sz]e|draft|sketch|decide|choose|pick|look|read|work out|compute|judge|select|"
            r"write|describe|list|outline|analy[sz]e|evaluate|determine|translate|turn|recover|rebuild|build|put together|"
            r"provide|answer|present|advise|highlight|note|walk|break down|then (?:say|tell|calculate|sketch|rank)")
_ALLOCATE = (r"fund|commit|reserve|book|approve|allocate|split|divide|spend|put|finance|release|place|assign|invest|"
             r"minimi[sz]e|maximi[sz]e|optimi[sz]e|buy|send")
_LEAD = re.compile(r"^\W*(?:(?:and|but|so|then|also|or|first|finally|next|please|kindly|account note:)\W+)*", re.I)
_ANALYSE_LEAD = re.compile(rf"(?:{_ANALYSE})\b", re.I)
_ALLOCATE_LEAD = re.compile(rf"(?:{_ALLOCATE})\b", re.I)
_DEFINE = re.compile(r"^(?:count|credit|subtract|multiply|round)\b|^project whole\b|^divide\b[^.]*\bby\b|"
                     r"^use (?:the )?(?:first|paid|retained|fulfilled)\b|^base (?:this|it|the|calculations?)\b|^give (?:the )?ad credit\b|^treat\b[^.]*\bas (?:one|a) "
                     r"(?:result|success)\b|^[^.]*?\bwill credit\b|^[^.]*?\b(?:counts?|is one success|are one success)"
                     r"\b(?![^.]*\btoward\w* (?:the )?(?:budget|spend))|^(?:it|this|these|the audit|the \w+ audit)\b(?![^.]*\b(?:would|could|should|might|if)\b)[^.]*"
                     r"\b(?:excludes?|includes?|reflects?|combines?|covers?)\b|\bdenominator\b", re.I)
_INSTRUCT = re.compile(r"(?:use|apply|keep|preserve|require)\b", re.I)
# "needs to commit", "must book": an obligation to make this decision, which restricts nothing.
_DECIDE_MODAL = re.compile(r"\b(?:must|needs? to|wants? to|has to) (?=(?:commit|reserve|book|allocate|decide|justify|turn|"
                           r"choose|fund)\b)", re.I)
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_DEADLINE = re.compile(rf"\b(?:by|on) (?:the )?{_MONTH} \d{{1,2}}(?: (?:readout|review|result deadline))?|"
                       rf"\b{_MONTH} \d{{1,2}} (?:readout|review|result deadline)", re.I)
_QUESTION_LEAD = re.compile(
    r"(?:which|what|where|how|why|who|when|whose|does|do|did|is|are|was|were|can|could|would|will|should|has|have|if)\b",
    re.I)
# Words that describe an outcome's state, which the outcome reports already settle. A segment is not one of them.
_SEGMENT = _words(r"new customers?|returning|existing customers?|mobile|desktop|tablet|ios|android|female|male|women|men|"
                  r"aged?|under \d+|over \d+|weekday|weekend|organic|paid social|search|social|email|influencer")
_MARKETING = _words(r"budget|spend|money|funds|ads?|adverts?|creatives?|placements?|channels?|markets?|bids?|"
                    r"campaigns?|bookings?|buys?")
_EVIDENCE = _words(r"evidence|results?|reports?|data|snapshot|audit|roster|quotes?|limits?|caps?|rate|contribution|"
                   r"footage|timeline|timing|scope|sign-?offs?|note|review|pilot|extract|readout|inventory|delivery|terms|"
                   r"comparison|handoff|brief|clearance|schedule|windows?|economics|statement|records?|credit|cost|cohorts?|value|"
                   r"approvals?|wording|operator")
_CURRENT = _words(r"latest|current|signed|approved|published|reviewed|settled|mature|actual|live|finali[sz]ed|sqlite|"
                  r"supplied|active|eligible|final|historical|completed|existing|fixed|recorded|official")
# Qualifiers that only ask for what eligibility and the solver already guarantee.
_SUPPORTED_QUALIFIER = _words(r"supported|eligible|approved|cleared|strongest|best|qualifying|applicable|signed|bookable|"
                              r"feasible|permitted|currently|efficient\w*|best|lowest|highest|larger|higher")
# Where or in what an instruction puts money. Eligibility does not imply any of these.
_TARGET = re.compile(
    r"(?i:\b(?:in|into|on|to|toward|towards|for)\s+(?:the\s+)?(?:video|static|mobile|desktop|social|search|newsletter|reels?|"
    r"banners?|tiktok|instagram|facebook|youtube|google|snapchat|pinterest|display|podcasts?|radio|print)\b)|"
    r"(?i:\b(?:in|across)\s+)(?:the\s+)?[A-Z][a-z]+")
_OPERATIONS = _words(r"pixel|tracking|tagging|integration|server|website|web ?page|invoice|contract|api|crm")
_PLACE_SCOPE = re.compile(r"%[^.?]*?\b(?:in|for|on|within|among)\s+(?!the request)(?:the )?(?:[A-Z][a-z]+|mobile|video|social|"
                          r"search|weekends?)\b")
# Constructions that carry a limiter word without adding a rule. Each names something the system does by design.
_BY_DESIGN = [
    ("abstention when nothing qualifies", re.compile(
        r"\b(?:leave|keep)\b[^.,]{0,30}?\b(?:open|unallocated|unspent)\b(?: (?:if|when|unless) (?:neither|none|nothing|"
        r"no \w+)(?: (?:of them )?(?:qualifies|clears|passes|has positive (?:net )?value))?)?", re.I)),
    ("keeping approved creative elements",
     re.compile(r"\b(?:keep|preserve|retain|hold)\b[^.]*\b(?:currently |current |approved |signed |supplied |existing )?"
                r"(?:cue|audience|placement|offer|destination|cta|copy|caption|button|wording|pdf|artwork|presentation)s?\b"
                r"[^.]*\b(?:fixed|unchanged|as served)\b(?: wherever they are not the (?:single )?proposed change)?|"
                r"\bmaintain(?:ing)? the approved [^.]*?\bexcept for the (?:single )?proposed change\b|"
                r"\bexcept (?:for )?the (?:single )?proposed change\b|\b(?:preserve|retain)s? (?:the |its |their )?(?:approved |current |"
                r"signed )?[^.]*\b(?:pdf|cta|placement|presentation|cue|wording)\b|^\W*keep the [^.]*\bcurrent cta\b", re.I)),
    ("using the records as of the cutoff",
     re.compile(r"\bassume no new reports\b|\breplaces? earlier\b|\beven if (?:\w+ )?(?:is |are )?pending\b|"
                r"\bif the \w+ (?:\w+ )?is pending\b[^.]*\bdefer\b|\bif reconciliation is pending\b", re.I)),
    ("the draft question the client is asking about", re.compile(r"\bdraft (?:\w+ )?question is ‘.*'", re.I)),
    ("evidence as of the cutoff", re.compile(r"\busing only (?:today's |the )?(?:evidence|results|reports)\b", re.I)),
    ("the placement the client is asking to have filled", re.compile(
        r"\b(?:requires?|needs?) (?:a |an |one )?(?:(?!video|static|mobile|desktop|social|search|newsletter|reels?|banner)"
        r"[\w-]+ ){0,4}?(?:placement|booking|block|rollout)\b", re.I)),
    ("bookings are whole units", re.compile(r"\bcannot be prorated\b", re.I)),
    ("each option is bought at most once", re.compile(r"\bat most once\b", re.I)),
    ("staying inside the request's limit",
     re.compile(r"\bwithout (?:breaching|exceeding|breaking) [\w -]{0,30}?(?:limits?|ceiling|cap)\b", re.I)),
    ("only supplied assets are ever proposed for funding",
     re.compile(r"\bwithout commissioning (?:a )?new (?:asset|creative|art\w*)\b", re.I)),
    ("getting the most outcomes is the objective", re.compile(r"\bas many [\w -]{0,40}?as possible\b", re.I)),
    ("cost per outcome is the objective", re.compile(r"\b(?:prefer (?:the )?lower|lowest) cost per\b", re.I)),
    ("the audits are read before funding",
     re.compile(r"^require (?:a )?(?:clean )?[\w -]*?audit\b[^.]*?(?:passes the floor|audit)\b", re.I)),
    ("holding the spend to the supported amount",
     re.compile(r"\b(?:use at most one|at most one of|only one (?:of|can)|can (?:book|reserve|take|buy) (?:just |only )?one)\b|"
                r"\bwhile protecting\b|\brespecting the\b|\bunder the (?:current )?\w+ (?:ceiling|cap|limit)\b|\bkeep the "
                r"[\w -]{0,40}(?:ceiling|cap|limit)\b(?! (?:to|at|below|under|above)\b)|\bapply the [\w -]{0,40}(?:ceiling|cap|limit) before\b", re.I)),
]


def _quantities(plain: str) -> dict:
    money = [float(x.replace(",", "")) for x in re.findall(r"(?<!per )\$\s?(\d[\d,]*(?:\.\d+)?)", plain)]
    rates = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s?%", plain)]
    return {"money": money, "pct": rates}


def _operator(plain: str) -> str:
    if re.search(r"\b(?:at or below|at most|no more than|no higher than|under|below|up to|not (?:exceed|go above|surpass)|"
                 r"caps?|ceiling|maximum|within|limit)\b", plain, re.I):
        return "<="
    if re.search(r"\b(?:at or above|at least|no lower than|minimum|above|floor|over)\b", plain, re.I):
        return ">="
    return ""


def _temporal(text: str) -> str:
    found = re.search(r"\b(?:today|tomorrow|next week|next flight|(?:before|by) the [\w -]{0,30}(?:cutoff|deadline|review|"
                      r"readout)|(?:january|february|march|april|may|june|july|august|september|october|november|december)"
                      r" \d{1,2})\b", text, re.I)
    return found.group(0) if found else ""


def act_of(clause: str, sentence: str) -> str:
    """The clause's own act, or "" when it has none and belongs to the sentence around it."""
    body = clause[_LEAD.match(clause).end():]
    if re.match(r"give (?:the )?ad credit\b", body, re.I):
        return "define"
    if _ANALYSE_LEAD.match(body):
        return "analyse"
    if _DEFINE.search(body):
        return "define"
    if _ALLOCATE_LEAD.match(body):
        return "allocate"
    if sentence.rstrip().endswith("?") and (_QUESTION_LEAD.match(body) or re.search(
            r", (?:can|could|should|would|does|do|is|are|what|which|how|where)\b", clause, re.I)):
        return "ask"
    if _INSTRUCT.match(body):
        return "instruct"
    return ""


# Phrases that use a limiting word without limiting the money. Each set applies only to the kind of clause it describes,
# and excuses only the words inside the match.
def _phrases(*patterns: str) -> list[re.Pattern]:
    return [re.compile(x, re.I) for x in patterns]


_REFERRING = _phrases(  # naming a threshold the request already has
    r"\b(?:the|a|return|household|failure|current) (?:[\w'-]+ ){0,3}?(?:ceiling|cap|limit)\b(?! (?:to|at) )",
    r"\bexactly at the\b",
    r"\bexcluding (?:any )?(?:cancell?ed|returned|failed|duplicate)(?: (?:or|and) (?:cancell?ed|returned|failed))? [\w-]+",
    r"\b(?:above|below|against|under) the [\w' -]{0,30}?(?:minimum|ceiling|cap|limit)\b",
    r"\bcaps? the [\w' -]{0,50}?rate at\b")
_ASKED = _phrases(  # part of what is being asked about
    r"\bor (?:only|just) the [\w-]+", r"\b(?:did|does|do) not (?:attend|separate|show|change|reach|ship)\b",
    r"\bcannot (?:ship|be [\w-]+)", r"\bnot (?:ready|yet)\b", r"\beven if\b", r"\bnever submitted\b", r"\bwhy\b[^.?,]*",
    r"\b(?:what|which)\b[^.?,]{0,40}?\bmust (?:survive|be displayed|be retained|retain|keep|stay)\b",
    r"\bwhich\b[^.?,]{0,40}?\bhas a hard stop\b", r"\bif neither\b", r"\bminimum(?= share| rate)")
_COUNTING = _phrases(  # which outcomes count
    r"\bonly (?:if|when|while|after|once|paid|eligible|confirmed|first|fulfilled|it)\b", r"\bcounts? only\b",
    r"^\W*only (?:confirmed|eligible|paid|fulfilled)\b", r"\bat most one (?:misroute|result|outcome|order)\b",
    r"\bexclude[sd]? (?:failed|incomplete|duplicate|returned|cancell?ed) [\w-]+", r"\bdid not (?:attend|submit)\b",
    r"\bnever submitted\b", r"\bcannot pass\b", r"\b(?:that|who) never [\w-]+",
    r"\bat least \d+ supported [\w-]+ [\w-]+")
_PLACING = _phrases(  # allocating, but only to what eligibility already allows
    r"\bonly (?:to )?(?:the )?(?=(?:strongest|supported|eligible|approved|cleared)\b)")


def _unexplained(plain: str, act: str, by_design: list[re.Pattern]) -> re.Match | None:
    """The first limiting or scheduling word that nothing accounts for."""
    excuses = by_design + _REFERRING
    if act in ("ask", "analyse", "instruct"):
        excuses = excuses + _ASKED
    if act == "define":
        excuses = excuses + _COUNTING
    if act in ("allocate", "instruct"):
        excuses = excuses + _PLACING
    spans = [m.span() for pattern in excuses for m in pattern.finditer(plain)]
    for found in sorted([*_LIMITER.finditer(plain), *_SCHEDULED.finditer(plain)], key=lambda m: m.start()):
        if not any(a <= found.start() < b for a, b in spans):
            return found
    return None


_FILLER = re.compile(r"\b(?:if (?:needed|possible|useful|relevant)|just to (?:confirm|be clear|reiterate)|as (?:we |previously )?"
                     r"(?:noted|discussed|agreed|mentioned))\b,?\s*", re.I)
# Words that restate the figure they sit beside. Used only when that figure equals the request's field.
_RESTATING = _phrases(
    r"\b(?:limit|cap|keep|hold|maintain)\b(?:(?!strictly)[^.?]){0,40}?\b(?:to|at|below|under|within) (?=\$?\d)",
    r"\b(?:no more than|not (?:to )?(?:exceed|surpass|go above)|does not (?:exceed|surpass|go above)|at or below|at most|"
    r"must ensure) (?=(?:the )?[\w' -]{0,40}?(?:\$|\d)|the )",
    r"\d+(?:\.\d+)?%\s+(?:cap|limit|threshold|maximum|ceiling)\b", r"\b(?:for|of) a \d+(?:\.\d+)?% maximum\b")


def compile_clause(clause: str, sentence: str, row: dict, act: str, inherited: bool = False) -> Requirement:
    """One clause under the act it has or inherited. `clause` is never a part an enforced rule or restatement read."""
    # "If needed" conditions the reply, not the money.
    plain = _DECIDE_MODAL.sub("", _FILLER.sub("", semantics.normalize(clause)))
    found = _quantities(plain)
    base = {"temporal": _temporal(clause), "operator": _operator(plain)}

    def made(kind: str, enforcement: str, reason: str, **extra) -> Requirement:
        return Requirement(kind, enforcement, reason=reason, **{**base, **extra})

    silent = "without sound" in plain.lower() and re.search(r"signed (?:production|placement) note",
                                                           row.get("question", ""), re.I)
    honoured = [(name, pattern) for name, pattern in _BY_DESIGN if pattern.search(plain)]
    by_design = [pattern for _, pattern in honoured]
    deadline = _DEADLINE.search(plain)
    if deadline and re.search(r"\b(?:test|result|report|readout|review|arm|trial|slot|sample)s?\b", plain, re.I):
        by_design.append(_DEADLINE)
    else:
        deadline = None
    if silent:
        by_design += _phrases(r"\bwithout sound\b")
    restricts = _unexplained(plain, act, by_design)

    # A condition followed by an action is monitoring. It is not a repeat of the threshold it mentions.
    coordinated = re.search(rf"\b(?:and|then)\s+(?:{_ACT})\b", plain, re.I)
    asked = act == "analyse" and _ANALYSE_LEAD.match(plain[_LEAD.match(plain).end():]) and not coordinated
    standing = honoured and not restricts
    if _CONDITION.search(plain) and _ACTION.search(plain) and not standing and not asked:
        return made("conditional_rule", "unsupported", "asks for an action when a condition occurs; nothing is "
                    "monitored after the allocation", value={**found, "condition": _CONDITION.search(plain).group(0),
                                                            "action": _ACTION.search(plain).group(0)})

    floor = re.search(r"\bsigned off on a (minimum|maximum) (?:share|rate)\b", plain, re.I)
    if floor and not _unexplained(plain[:floor.start()] + plain[floor.end():], act, by_design):
        agrees = (floor.group(1).lower() == "minimum") == (row["secondary_operator"] == ">=")
        return made("secondary_limit", "enforced" if agrees else "conflicting",
                    "refers to the request's secondary limit" if agrees else "states the opposite direction")

    # Figures: a total or a limit must be the one the request's fields hold.
    if found["money"] or found["pct"]:
        matches = all(x == float(row["budget_usd"]) for x in found["money"]) and all(
            x == float(row["secondary_limit_pct"]) for x in found["pct"])
        read = _figures(plain, row, found, base, _unexplained(plain, act, by_design + _RESTATING) if matches else restricts)
        aside = (read.type == "unknown" and not act and semantics.is_statement(sentence) and not _LIMITER.search(plain)
                 and not semantics.domain(clause) and not _OBLIGATION.search(plain))
        if aside:
            return made("unknown", "undetermined", "a figure that names nothing the allocation controls",
                        interpretation="unknown")
        return read
    if semantics.quantity(clause) and not re.search(r"per \$\s?\d", plain):
        return made("unknown", "unsupported", "states a quantity or format that no rule reads", interpretation="partial")

    musing = (re.search(r"\b(?:should|could|might) (?:consider|explore)\b|\bcould potentially\b", plain, re.I)
              and not re.search(r"\b(?:budget|spend|money|funds)\b", plain, re.I) and not found["money"])
    if (musing or _OPTIONAL.search(plain)) and not _OBLIGATION.search(re.sub(r"\bno (?:need|obligation)(?: to)?\b", "", plain,
                                                                flags=re.I)):
        return made("preference", "noted", "said to be optional")

    body = plain[_LEAD.match(plain).end():]
    asks_which = re.match(r"(?:which|what|where|why|how (?!about))\b", body, re.I)
    analysing = act == "analyse" and not re.search(rf"\b(?:and|then) (?:{_MODIFY})\b", plain, re.I)
    if (_REQUESTED_CHANGE.search(plain) and not standing and not asks_which and act != "define" and not analysing
            and (restricts or not any(x.search(plain) for x in _ASKED))
            and not re.search(r"\buse [^.?]*\bto (?:set|estimate|judge)\b", plain, re.I)):
        return made("placement" if _MARKETING.search(plain) else "unknown", "needs_clarification",
                    "a change the client asks for, however politely, that no rule applies", interpretation="partial")

    if (restricts and _SCHEDULED.fullmatch(restricts.group(0)) and not act and semantics.is_statement(sentence)
            and not _LIMITER.search(plain) and not semantics.domain(clause) and not _OBLIGATION.search(plain)):
        return made("unknown", "undetermined", "mentions a time but nothing the allocation controls", interpretation="unknown")
    # A tentative proposal to change something may still be what the client expects, whatever a reader guesses.
    if (_HEDGE.search(plain) and re.search(rf"\b(?:{_MODIFY})\b", plain, re.I) and not asks_which and not standing
            and act not in ("define", "analyse")):
        return made("unknown", "needs_clarification", "a tentative proposal to change something; confirm whether it is "
                    "expected", interpretation="partial")
    segment = _SEGMENT.search(plain)
    if act == "define" and segment and _LIMITER.search(plain):
        return made("metric_definition", "unsupported", f"counts only a segment ({segment.group(0)}) that the outcome "
                    "reports do not separate", interpretation="partial", scope=segment.group(0))

    if restricts:
        word = restricts.group(0)
        kind = ("metric_definition" if act == "define" and segment else
                "temporal" if _SCHEDULED.fullmatch(word) else
                "creative" if re.search(r"\b(?:logo|colou?r|art\w*|images?|videos?|copy|captions?|cue|crop)\b", plain, re.I)
                else "placement")
        where = {"define": "a definition", "ask": "a question", "analyse": "a request for analysis",
                 "allocate": "an allocation instruction", "instruct": "an instruction"}.get(act, "a statement")
        return made(kind, "unsupported", f"{where} that also restricts the decision (‘{word}’) and no rule applies it",
                    interpretation="partial", scope=segment.group(0) if segment else "")

    if deadline:
        return made("temporal", "enforced", "the date by which a test must have a result",
                    value={"deadline": deadline.group(0)})
    if silent:
        return made("creative", "relied_on_data", "checked against the signed production note the request names")
    if act == "define":
        return made("metric_definition", "relied_on_data", "how an outcome is counted; the outcome reports apply it")
    if honoured:
        return made("allocation", "satisfied_by_design", honoured[0][0])
    if act == "analyse" and _OPERATIONS.search(plain):
        return made("unknown", "unsupported", "asks for operational work this system does not do", interpretation="partial")
    if act in ("ask", "analyse"):
        return made("reporting" if act == "analyse" else "objective", "not_required" if act == "analyse"
                    else "satisfied_by_design", "asks for analysis" if act == "analyse" else "asks for a decision")
    if act == "allocate":
        # "Fund the supported rollout in X" keeps to what is eligible; "Put it in X" chooses a target.
        if _TARGET.search(plain) and not _SUPPORTED_QUALIFIER.search(plain):
            return made("placement", "unsupported", "an instruction that names where the money goes, which no rule applies",
                        interpretation="partial")
        return made("allocation", "satisfied_by_design", "spend goes to eligible placements within their ceilings")

    reference = re.search(r"\b(delivery_\d+) as (?:the |a )?reference\b", plain)
    if reference:
        return made("evidence", "enforced", "names the delivery to read", value={"delivery": reference.group(1)})
    if (inherited and act and not _OBLIGATION.search(plain) and not _HEDGE.search(plain)
            and not semantics.mandate(plain)):
        return made("context", "not_required", "part of the instruction before it")
    if re.match(r"(?:use|apply)\b", body, re.I):
        if re.search(r"\bto (?:specify|set|estimate|judge|price|decide|check|test|choose|reconcile|rank|recommend|show|"
                     r"identify|reserve|book)\b", plain, re.I):
            return made("reporting", "not_required", "names what to use for an analysis")
        delivery = re.search(r"delivery_\d+", plain)
        if delivery:
            return made("evidence", "enforced" if "reference" in plain.lower() else "relied_on_data",
                        "names the delivery to read", value={"delivery": delivery.group(0)})
        if _EVIDENCE.search(plain) and (_CURRENT.search(plain) or re.search(r"\boperator\b|\bin the request\b", plain,
                                                                             re.I)):
            return made("evidence", "satisfied_by_design", "records are read as of the request cutoff")

    # No restricting word. What is left is a statement, an instruction nobody typed, or talk.
    statement = semantics.is_statement(sentence)
    if statement and not _OBLIGATION.search(plain) and not _HEDGE.search(plain) and not semantics.mandate(plain):
        return made("context", "not_required", "a statement with nothing that restricts or instructs")
    if _HEDGE.search(plain) and semantics.domain(clause):
        return made("unknown", "needs_clarification", "a tentative proposal about spend or creative; confirm whether it "
                    "is expected", interpretation="partial")
    if semantics.mandate(plain) or _OBLIGATION.search(plain) and (semantics.domain(clause) or _SECOND.search(plain)):
        return made("unknown", "unsupported", "states a requirement that no rule applies", interpretation="partial")
    return made("unknown", "undetermined", "not one of the typed instructions", interpretation="unknown")


def _figures(plain: str, row: dict, found: dict, base: dict, restricts: re.Match | None) -> Requirement:
    """A clause with money or a percentage: the request's own figure, a different one, or something new."""
    budget, limit = float(row["budget_usd"]), float(row["secondary_limit_pct"])
    total = re.search(r"\b(?:next|last|have|has|left|with|split|commit|available|on hand|budget|total)\b", plain, re.I)
    # A percentage beside the metric's name, "rate" or a threshold word speaks about a limit; "reduce by 10%" does not.
    words = semantics.normalize(" ".join(w for w in row["secondary_metric"].split("_")
                                         if w not in ("rate", "share", "eligible"))).lower().split()
    mentioned = any(w.rstrip("s") in plain.lower() for w in words)
    ceiling = not re.search(r"\bby \d+(?:\.\d+)?\s?%", plain) and re.search(
        r"\brate\b|%\s+(?:cap|limit|threshold|maximum|ceiling)\b|\b(?:for|of) a \d+(?:\.\d+)?% maximum|"
        r"\b(?:ceiling|threshold|guardrail|secondary limit)\b", plain, re.I) or (
            mentioned and re.search(r"%", plain) and not re.search(r"\bby \d", plain))
    total = total or re.search(r"\bone more \$|\b(?:block|divide|place|existing|decision|today's|room|figure|amount|final|"
                               r"spend|cap|limit|exceed|total)\b", plain, re.I)
    # "$150 into video" says where the money goes, not only how much there is.
    directed = re.search(r"\$\s?\d[\d,.]*\s+(?:in|into|on|to|toward|at)\b(?! (?:the )?(?:two|approved|next|total|hand|commit|spend|work)\b)", plain)
    total = None if directed else total
    money, rates = found["money"], found["pct"]
    if len(money) == 1 and not rates and total:
        if money[0] != budget:
            return Requirement("budget", "conflicting", value={"usd": money[0]}, units="USD",
                               reason=f"states ${money[0]:g}; the request field is ${budget:g}", **base)
        if not restricts:
            return Requirement("budget", "enforced", value={"usd": money[0]}, units="USD",
                               reason="the request's budget", **base)
    if len(rates) == 1 and ceiling:
        floor = re.search(r"\b(?:at or above|at least|no lower than|floor|minimum)\b", plain, re.I)
        named = (mentioned or re.search(r"\b(?:secondary|guardrail)\b", plain, re.I)
                 or not re.search(r"\brate\b", plain, re.I)
                 and re.search(r"%\s+(?:cap|limit|threshold|maximum|ceiling)\b|\b(?:for|of) a \d+(?:\.\d+)?% maximum", plain))
        if not named:
            return Requirement("secondary_limit", "unsupported", value={"pct": rates[0]}, units="%", interpretation="partial",
                               reason="limits a rate that is not the request's secondary metric", **base)
        if _PLACE_SCOPE.search(plain):
            return Requirement("secondary_limit", "unsupported", value={"pct": rates[0]}, units="%", interpretation="partial",
                               reason="applies the limit to part of the campaign only", **base)
        if floor and row["secondary_operator"] == "<=":
            return Requirement("secondary_limit", "conflicting", value={"pct": rates[0]}, units="%",
                               reason="reads as a floor; the request sets a ceiling", **base)
        if rates[0] != limit:
            return Requirement("secondary_limit", "conflicting", value={"pct": rates[0]}, units="%",
                               reason=f"states {rates[0]:g}%; the request field is {limit:g}%", **base)
        if len(money) <= 1 and (not money or money[0] == budget) and not restricts:
            return Requirement("secondary_limit", "enforced", value={"pct": rates[0], **({"usd": money[0]} if money else {})},
                               units="%", reason="the request's secondary limit", **base)
    return Requirement("unknown", "unsupported", interpretation="partial", value=found,
                       reason="states a figure that is not just the budget or the limit", **base)


# A rule with a free-text slot must not have read an addition as part of its value.
RIDER = re.compile(
    r"[,;](?!\s*[A-Z])|\b(?:but|though|although|while|whereas|except|unless|excluding|leaving|favou?ring|capped|halting|"
    r"skip\w*|paus\w+|half|using only|and (?:keep|pause|stop|skip|never|do)|and the [\w ]{0,30}\bis\b)\b", re.I)
