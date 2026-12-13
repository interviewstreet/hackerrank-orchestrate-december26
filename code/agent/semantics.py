"""What a sentence says, independent of the exact words the supplied requests use.

normalize() writes number words and currencies one way. signal() names the reason a sentence could bind the decision.
restatement() reads a sentence that only repeats the request's budget or secondary limit; it has to cover the whole
sentence, so an added clause is never absorbed.
"""
from __future__ import annotations

import re

_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
          "seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_SCALE = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
_VALUE = {**{w: n for n, w in enumerate(_UNITS)}, **{w: 20 + 10 * n for n, w in enumerate(_TENS)}, **_SCALE}
_WORD = "|".join(sorted(_VALUE, key=len, reverse=True))
_NUMBER_RUN = re.compile(rf"\b(?:{_WORD})(?:[ -](?:and )?(?:{_WORD}))*\b", re.I)
_CURRENCY_WORD = r"(?:euros?|pounds?|rupees?|yen|francs?|dirhams?|sterling|EUR|GBP|INR|JPY|CHF|AED)"


def _spelled(found: re.Match) -> str:
    total = current = 0
    for word in re.findall(rf"{_WORD}", found.group(0).lower()):
        value = _VALUE[word]
        if value == 100:
            current = max(current, 1) * value
        elif value >= 1000:
            total, current = total + max(current, 1) * value, 0
        else:
            current += value
    return str(total + current)


def normalize(text: str) -> str:
    """Digits for number words, % for percent, $ for dollar amounts. Other currencies stay named."""
    text = text.replace("’", "'")
    # "one" alone is usually a determiner ("one placement"); it is a number only next to a unit.
    text = _NUMBER_RUN.sub(lambda m: m.group(0) if m.group(0).lower() in ("one", "zero") else _spelled(m), text)
    text = re.sub(r"\bone(?= (?:percent|dollars?|bucks?|euros?|pounds?)\b)", "1", text, flags=re.I)
    text = re.sub(r"(\d)\s*(?:percent|per cent|pct)\b", r"\1%", text, flags=re.I)
    text = re.sub(r"\b(?:USD|US\$)\s?(?=\d)", "$", text)
    return re.sub(r"\b(\d[\d,]*(?:\.\d+)?)\s*(?:US )?(?:dollars?|bucks?|USD)\b", r"$\1", text, flags=re.I)


# ---------------------------------------------------------------- can this sentence bind the decision?
_QUANTITY = re.compile(rf"(?<!per )\$\s?\d|[€£₹¥]|\d\s?%|\b{_CURRENCY_WORD}\b|"
                       r"\b\d+\s?(?:x|:|-by-)\s?\d+\b", re.I)
_MANDATE = re.compile(
    r"\b(?:mandatory|compulsory|obligatory|forbidden|banned|prohibit\w*|disallow\w*|blacklist\w*|whitelist\w*|"
    r"off[ -](?:the table|limits)|out of (?:scope|bounds)|not (?:allowed|permitted)|(?:has|have|needs?) to|is to be|"
    r"are to be|maximum|minimum|steer(?:ing)? clear|stay(?:ing)? away|rather not)\b", re.I)
# Narrower than _MANDATE: client background often says what someone "needs to" do.
_PROHIBITION = re.compile(r"\b(?:mandatory|compulsory|obligatory|forbidden|banned|prohibit\w*|disallow\w*|blacklist\w*|"
                          r"whitelist\w*|off[ -]limits|not (?:allowed|permitted))\b", re.I)
_REQUEST = re.compile(r"^(?:please\b|kindly\b|let's\b|(?:can|could|would|will) you\b)", re.I)
# Things the allocation or the creative controls.
_OBJECT = re.compile(
    r"\b(?:budget|spend|money|funds|fees?|ads?|adverts?|creatives?|placements?|promotions?|campaigns?|buys?|bookings?|"
    r"publishers?|channels?|sites?|platforms?|devices?|mobile|desktop|search|social|markets?|regions?|slots?|flights?|"
    r"inventory|targeting|allocation|bids?|videos?|reels?|banners?|newsletters?|images?|artwork|footage|clips?|cuts?|"
    r"links?|pixels?|codes?|copy|captions?|headlines?|imagery|audiences?|creators?|tests?|variants?)\b", re.I)
_FRACTION = re.compile(r"\b(?:half|halves|one third|a third|two thirds|a quarter|three quarters|double|triple|twice)\b", re.I)
_RESTRICTIVE = re.compile(
    r"\b(?:only|never|not|no|none|must|nothing|cap(?:s|ped)?|ceiling|limit(?:s|ed)?|maximum|minimum|exclud\w*|avoid\w*|"
    r"unless|except|solely|without|don't|cannot|can't|won't|evenly|equally|split)\b", re.I)
_SCHEDULE = re.compile(
    r"\b(?:mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?|weekends?|weekdays?|mornings?|"
    r"evenings?|nights?|january|february|march|april|june|july|august|september|october|november|december|"
    r"(?:first|last|final) (?:week|month|day)s? of|starting (?:on|from)|until|till)\b", re.I)

_SUBJECT_OPENERS = set(
    "the a an our we they he she it i this that these those there here their its his her my your each every both all "
    "some any no none several many most few one two three four everyone everybody someone nobody nothing everything "
    "in on at for after before during since by from with within across following because although while as if when "
    "where which what who whom whose how why would could can will should does do did is are was were has have had "
    "may might shall must".split())
_DETERMINERS = set("the a an all any each every our your their this these those no only exactly".split())
# "Turn on ...": a particle after the first word, with no finite verb anywhere.
_PARTICLES = set("on off up out".split())
_FINITE = re.compile(
    r"\b(?:is|are|am|was|were|be|been|has|have|had|does|did|will|would|can|could|may|might|shall|should|must|isn't|"
    r"aren't|wasn't|weren't|hasn't|haven't|won't|can't|got|came|went|ran|took|made|won|gave|saw|met|left|held|kept|"
    r"found|sent|paid|brought|bought|began|grew|built|told|said|led|sat|stood|wrote|chose|became|spent|lost|felt|broke|"
    r"sold|fell|rose|drove|threw|flew|drew|set|cut|hit|put|looks|seems|remains|shows|asks|wants|needs|says|shares|"
    r"credits|covers|records|offers|uses|gets|comes|goes|starts|governs|overlaps|replaces|combines|includes|"
    r"reflects)\b|(?<!^)\b(?!(?:proceed|exceed|succeed|need|feed|speed)\b)\w{2,}ed\b", re.I)
# Plural subject followed by a plain present: "Both arms use ...", "The two thumbnails look ...".
_PLURAL_PRESENT = re.compile(r"\b\w{3,}s (?:look|use|seem|remain|show|have|share|count|run|play)\b", re.I)


def is_statement(text: str) -> bool:
    """A sentence that reports something, as opposed to an instruction or a bare fragment."""
    words = re.findall(r"[A-Za-z0-9$][\w'$-]*", text)
    if len(words) < 2:
        return False
    first, second = words[0].lower(), words[1].lower()
    if first in _SUBJECT_OPENERS or first.endswith(("'s", "’s")):  # an instruction never opens on a possessive
        return True
    # "Halt all ...", "Verify the ...": a verb followed by its object, with no subject before it.
    if second in _DETERMINERS:
        return False
    finite = bool(_FINITE.search(text))
    return finite if second in _PARTICLES else finite or bool(_PLURAL_PRESENT.search(text))


def signal(text: str) -> str | None:
    """Why this sentence could change money or creative, or None when nothing in it can."""
    plain = normalize(text)
    if _QUANTITY.search(plain):
        return "states an amount, rate, currency or format that no rule reads"
    if _MANDATE.search(plain):
        return "states a requirement or prohibition that no rule reads"
    if _REQUEST.search(plain):
        return "asks for an action"
    if _OBJECT.search(plain) and _SCHEDULE.search(plain):
        return "ties spend, placements or creative to dates that no rule reads"
    if not plain.rstrip().endswith("?") and not is_statement(plain):
        return "reads as an instruction or fragment, not as background"
    return None


def strong_signal(text: str) -> str | None:
    """The subset that even a recognized request for output must not carry."""
    plain = normalize(text)
    if re.search(rf"[€£₹¥]|\b{_CURRENCY_WORD}\b", plain) or (_QUANTITY.search(plain) and not _QUANTITY.search(text)):
        return "states an amount in words or another currency"  # digits are checked against the fields
    return "states a requirement or prohibition" if _PROHIBITION.search(plain) else None


def quantity(text: str) -> bool:
    return bool(_QUANTITY.search(normalize(text)) or _FRACTION.search(text))


def mandate(text: str) -> bool:
    return bool(_MANDATE.search(normalize(text)))


def domain(text: str) -> bool:
    """Whether it names something the allocation or the creative controls."""
    return bool(_OBJECT.search(text))


# ---------------------------------------------------------------- repeats of the structured fields
_AMT = r"\$(?P<usd>\d[\d,]*(?:\.\d+)?)"
_PCT = r"(?P<pct>\d+(?:\.\d+)?)%"
_POOL = r"(?:(?:total|overall|available|full) )*(?:budget|money|funds|amount|spend)(?: (?:available|on hand))?"
_SCOPE = r"(?: (?:in total|for this (?:campaign|request|flight|booking)))?"
_BUDGET = [
    rf"(?:the |our )?{_POOL}{_SCOPE} (?:is|of|amounts? to|comes to|totals?) {_AMT}{_SCOPE}",
    rf"(?:we|the client) (?:have|has) (?:a )?(?:(?:total )?(?:budget|sum) of )?{_AMT}(?: (?:budget|available|to spend|"
    rf"to commit))?{_SCOPE}",
    rf"(?:please )?(?:work|stay|keep spending) within (?:the |our |a )?{_AMT}(?: budget)?(?: limit)?{_SCOPE}",
    rf"(?:please )?(?:do not|don't|never) (?:spend|exceed) (?:more than )?{_AMT}(?: budget)?{_SCOPE}",
    rf"(?:please )?(?:ensure|make sure) (?:that )?(?:total )?(?:spend|spending) (?:does not exceed|stays? (?:within|at "
    rf"or below)) {_AMT}{_SCOPE}",
]
_AT_MOST = (r"(?:(?:must|should) )?(?:not (?:go|rise|be) above|not exceed|(?:stay|be|remain)s? (?:at or below|no higher "
            r"than|no more than)|is capped at|are capped at|at or below|no more than|no higher than)")
_AT_LEAST = (r"(?:(?:must|should) )?(?:not (?:go|fall|drop|be) below|(?:stay|be|remain)s? (?:at or above|at least|no "
             r"lower than)|at or above|at least|no lower than)")


def _subject(metric: str) -> str:
    """The request's own secondary metric, or the words 'secondary' or 'guardrail'."""
    words = [w for w in metric.lower().split("_") if w not in ("rate", "share", "eligible")]
    words = normalize(" ".join(words)).split()  # "seven day" reads as "7 day" on both sides
    name = r"[ -]".join(re.escape(w) for w in words) + "s?"
    return rf"(?:the )?(?:{name}|secondary|guardrail)(?: (?:rate|percentage|share|metric|limit))*"


def restatement(text: str, metric: str) -> tuple[str, str, float] | None:
    """(field, operator, value) when the whole sentence only repeats the budget or the secondary limit."""
    plain = re.sub(r"\s+", " ", normalize(text)).strip().rstrip(".!").lower()
    for pattern in _BUDGET:
        found = re.fullmatch(pattern, plain)
        if found:
            return "budget", "<=", float(found.group("usd").replace(",", ""))
    subject = _subject(metric)
    for operator, direction in (("<=", _AT_MOST), (">=", _AT_LEAST)):
        forms = [rf"{subject} {direction} {_PCT}",
                 rf"(?:please )?(?:keep|hold) {subject} (?:to )?{direction} {_PCT}",
                 rf"(?:please )?(?:ensure|make sure) (?:that )?{subject} (?:do|does) not "
                 + (r"exceed " if operator == "<=" else r"fall below ") + _PCT]
        for form in forms:
            found = re.fullmatch(form, plain)
            if found:
                return "limit", operator, float(found.group("pct"))
    return None
