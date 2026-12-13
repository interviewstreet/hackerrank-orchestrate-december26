"""Rules a proposed creative edit must pass before it is recommended.

screen.py and guard.py check a draft against the records and the footage. These rules check that what is left is a
change a designer could make and test: concrete, new, well formed and inside any signed placement condition.
"""
from __future__ import annotations

import re

_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿]|\\bemoji")
_QUOTED = re.compile(r"(?<!\w)[‘'\"“]([^\n]{3,}?)[’'\"”](?!\w)")
_HEDGE = re.compile(r"\bif (?:necessary|needed|possible)\b|\bor keep\b|\bas requested\b|\bto match the [\w -]+ requirement|"
                    r"\ba different (?:instruction|message|line)\b|\bapproved for the test\b|\ba new variant\b", re.I)
_TEXT_ELEMENT = re.compile(r"caption|copy|headline|subtitle|text|overlay|opening line|body", re.I)
_MOVES = re.compile(r"^(?:move|keep|remove|trim|bring|place|introduce|put|replace)\b", re.I)
_BUTTON = re.compile(r"button (?:label|text) to\s+[\"'‘“]?(.+?)[\"'’”]?\.?$", re.I)
# Clauses of a signed condition that rule something out, wording it fixes, and a wrapper or view it requires in place.
_EXCLUDES = re.compile(r"[^.;]*\b(?:outside the placement|are outside|cannot ship|do not ship|cannot be used)\b[^.;]*", re.I)
_FIXED = re.compile(r"\b(?:caption|button|body copy)\b[^.;]*\b(?:unchanged|stays? as served|must stay)\b|"
                    r"\b(?:offer and button stay|with the supplied [\w ]*caption)", re.I)
_REQUIRED_AT = re.compile(r"\b(?:requires?|must)\b[^.;]*?((?:[A-Z][\w’'-]+ ){2,})[^.;]*\bopening (?:second|shot)\b")
_OPENING_VERBS = set("see check get find shop order book compare choose learn save start try bring build plan".split())
# An instruction to check something that decides whether the customer can be served.
_ELIGIBILITY_CHECK = re.compile(r"\b(?:check|verify)\b[^.?!]*\b(?:model|eligib\w*|qualif\w*|zip|pin|delivery|availab\w*|"
                                r"destinations?|tests?)\b", re.I)
_ADDS_PROP = re.compile(r"^add (?!(?:an? )?(?:bold|centred|centered|on-screen|text|headline|caption|overlay|line)\b)"
                        r"[\w ,-]{3,60}? to the (?:image|photo|video|frame|scene)\b", re.I)
_GENERIC = set("the a an and or of to in on is are this that with for placement booking slot ad creative version "
               "outside approved two served drinks demonstration only tilt visual hero white black".split())


def fixes_wording(condition: str) -> bool:
    """Whether a signed condition leaves the served caption, offer or button unchangeable."""
    return bool(_FIXED.search(condition or ""))


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def faults(recommendation: dict, caption: str, button: str, condition: str = "") -> list[str]:
    """Why this edit must not be recommended; empty when it passes."""
    change, element = recommendation["proposed_change"], recommendation["element"]
    found = []
    quoted = _QUOTED.findall(change) or re.findall(r"\b(?:state|caption to):\s*(.+)$", change)
    if _EMOJI.search(change):
        found.append("an emoji is not a testable change")
    if _ADDS_PROP.search(change):
        found.append("adds something to the media that no record or footage supports")
    if quoted and "caption" in element.lower() and len(quoted) == 1:
        before, after = _plain(caption).split(), _plain(quoted[0]).split()
        if len(before) == len(after) and sum(a != b for a, b in zip(before, after)) == 1:
            found.append("a one-word swap is too small to be a useful test")
    if _HEDGE.search(change):
        found.append("not actionable: it leaves the change undecided")
    if _TEXT_ELEMENT.search(element) and not quoted and not _MOVES.search(change) and ":" not in change \
            and not re.search(r"opening line [A-Z]", change):
        found.append("not actionable: a wording change with no new wording")
    if quoted and not _MOVES.search(change) and "button" not in element.lower():
        existing = f" {_plain(caption)} "
        if all(f" {_plain(q)} " in existing for q in quoted):
            found.append("the proposed wording is already in the caption")
    if quoted and "caption" in element.lower() and re.match(r"(?:change|update|replace)\b", change, re.I):
        new = _plain(quoted[-1])
        if _ELIGIBILITY_CHECK.search(caption) and not re.search(r"\b(?:check|verify|see (?:if|whether))\b", new):
            found.append("drops the check the current caption asks for")
        if re.search(r"\boffer\b", caption, re.I) and not re.search(r"\boffer\b", new):
            found.append("drops the offer the current caption states")
    if re.match(r"(?:replace|remove|trim|cut)\b", change, re.I) and re.search(
            r"(?:highest|most) (?:number of )?(?:CTA )?clicks", recommendation.get("reason", ""), re.I):
        found.append("removes the part its own reason says performed best")
    asked = _BUTTON.search(change)
    if asked:
        label = _plain(asked.group(1))
        if label == _plain(button):
            found.append("the button already says this")
        elif " to " in f" {label} " and len(label.split()) > 3:
            found.append("the button label is malformed")
    if condition and not change.lower().startswith("keep"):
        words = set(_plain(change).split())
        ruled_out = {w for clause in _EXCLUDES.findall(condition) for w in _plain(clause).split()} - _GENERIC
        kept = set(_plain(_EXCLUDES.sub(" ", condition)).split())
        hit = sorted(w for w in (ruled_out - kept) & words if len(w) > 3)
        if hit:
            found.append(f"uses what the signed condition rules out: {', '.join(hit)}")
        if _FIXED.search(condition) and re.search(r"\bcaption\b|\bbutton\b|body copy", element, re.I):
            found.append("changes wording that the signed condition fixes")
        needed = _REQUIRED_AT.search(condition)
        if needed and re.search(r"opening (?:second|shot)", f"{element} {change}", re.I) \
                and not set(_plain(needed.group(1)).split()) <= words:
            found.append(f"replaces what the signed condition requires at the opening: {needed.group(1).strip()}")
    if re.search(r"\bwill (?:increase|improve|boost|reduce|lift|raise|drive)\b", f"{change} {recommendation.get('reason', '')}", re.I):
        found.append("claims an effect no test has shown")
    return found


def repair_button(recommendation: dict, button: str) -> dict:
    """‘Change the button label to X to Y’ means from X to Y; say so."""
    change = recommendation["proposed_change"]
    if button:
        change = re.sub(rf"(button (?:label|text)) to [\"'‘“]?{re.escape(button)}[\"'’”]? to ",
                        rf"\1 from ‘{button}’ to ", change, flags=re.I)
    return {**recommendation, "proposed_change": change}


def rewrite(llm, recommendation: dict, problems: list[str], caption: str, button: str, condition: str) -> dict:
    """One attempt to make a rejected draft concrete. The caller screens the result again."""
    prompt = (
        "An ad edit was rejected. Rewrite it as ONE concrete change a designer can make without asking anything: "
        "name the element and give the exact new wording in single quotes, or the exact visual change. Use only facts "
        "in the caption or the draft. No emoji, no new offer, number or claim of effect. The new wording must differ "
        "from the current caption and button. Return JSON {\"proposed_change\": str}.\n"
        f"Current caption: {caption}\nCurrent button: {button}\n"
        f"Signed condition (must be respected): {condition or 'none'}\n"
        f"Element: {recommendation['element']}\nRejected draft: {recommendation['proposed_change']}\n"
        f"Why rejected: {'; '.join(problems)}")
    result, _ = llm.json("creative", [{"text": prompt}], max_tokens=600)
    change = str(result.get("proposed_change") or "").strip()
    return {**recommendation, "proposed_change": change or recommendation["proposed_change"],
            "short_change": change or recommendation.get("short_change", "")}


_TRAILING = re.compile(r"(?P<main>[^.?!,;\n]{12,}?),? (?P<tail>(?:before|during|after) [^.?!,;\n]{6,})(?P<end>[.!])", re.I)


_PURPOSE = re.compile(r"(?P<main>[^.?!,;\n]{12,}?) (?P<tail>for an? [^.?!,;\n]{6,})(?P<end>[.!])", re.I)


def reorder(ad_id: str, caption: str, request: dict | None = None, varied: list | None = None) -> dict | None:
    """A last resort that invents nothing: put a later part of the client's own caption first.

    Tries, in order: the last line of a line-structured caption, the second sentence, and a closing "before / during /
    after" clause. Returns None when the caption has none of these.
    """
    text = (caption or "").strip()
    # "Open on ..." lines direct the footage; they are not wording a reader should be led with.
    lines = [x.strip() for n, x in enumerate(text.split("\n")) if x.strip() and (n == 0 or not x.lower().startswith("open on"))]
    sentences = [s.strip() for s in re.split(r"(?<=[.?!])\s+", text) if len(s.split()) >= 2]
    clause = _TRAILING.fullmatch(text) or _PURPOSE.fullmatch(text)
    proposed = None
    if len(lines) > 1:
        moved, now = lines[-1].rstrip("."), "as its last line"
    elif len(sentences) > 1:
        moved, now = sentences[1].rstrip("."), "after the opening sentence"
    elif clause:
        moved, now = clause["tail"], "at the end of the sentence"
        first = clause["main"].split()[0]
        # Only an opening verb is lowercased; a name keeps its capital.
        main = clause["main"][0].lower() + clause["main"][1:] if first.lower() in _OPENING_VERBS else clause["main"]
        proposed = f"{moved[0].upper()}{moved[1:]}, {main}{clause['end']}"
    else:
        return None
    change = (f"Change the caption to ‘{proposed}’, keeping the media and the button unchanged." if proposed else
              f"Move ‘{moved}’ to the start of the caption and keep every other word, the media and the button "
              "unchanged.")
    return {"element": "caption order", "proposed_change": change, "short_change": "the caption order",
            "reference": f"Served caption of {ad_id}",
            "reason": f"Today the caption gives ‘{moved}’ {now}. " + _hypothesis(moved, request, varied)}


def _hypothesis(moved: str, request: dict | None, varied: list | None) -> str:
    """What the order test is for, in the request's own terms, without claiming a result."""
    found = []
    if varied:
        found.append(f"The completed comparison varied the {' and '.join(varied)}, not the caption order, so the order "
                     "is still untested.")
    else:
        found.append("No completed comparison has tested the order.")
    if request:
        event = request["success_event"].replace("_", " ")
        metric = request["secondary_metric"].replace("_", " ")
        if re.search(r"\b(?:check|verify|before)\b", moved, re.I):
            found.append(f"Hypothesis: people who read the check first act on it before ordering, which would show in "
                         f"the {metric}.")
        else:
            found.append(f"Hypothesis: a reader who meets ‘{' '.join(moved.split()[:8])}’ first responds differently.")
        # The limit's figure stays in the request: creative advice carries no figure the records do not.
        side = "ceiling" if request["secondary_operator"] == "<=" else "floor"
        found.append(f"Judge it on cost per {event}, keeping {metric} inside the request's {side}. Order is the only "
                     "change.")
    return " ".join(found)


def describe_rewrite(original: dict, second: dict, problems: list[str], caption: str, button: str) -> str:
    """The reason for a rewritten edit, built from the edit itself so it cannot describe a different one."""
    change = second["proposed_change"]
    quoted = _QUOTED.findall(change)
    detail = ""
    if quoted and "button" in second["element"].lower():
        now = f"reads ‘{button}’" if button else "is absent"
        detail = f" The button today {now}; this sets it to ‘{quoted[-1]}’."
    elif quoted and not re.search(r"\bcaption\b", second["element"], re.I):
        detail = f" It sets the {second['element'].lower()} to ‘{quoted[-1].rstrip('.')}’."
    elif quoted and re.search(r"\bcaption\b", second["element"], re.I):
        before, after = _plain(caption).split(), _plain(quoted[-1]).split()
        added = [w for w in after if w not in before]
        dropped = [w for w in before if w not in after]
        opening = " ".join(quoted[-1].split()[:6])
        detail = (f" Today the caption reads ‘{caption}’. The new wording opens ‘{opening}’"
                  + (f". Words added: {', '.join(dict.fromkeys(added))}" if added else "")
                  + (f". Words dropped: {', '.join(dict.fromkeys(dropped))}" if dropped else "")
                  + (". It adds no new word" if not added else "") + ".")
    return (f"Replaces a draft that was rejected because it {'; '.join(_as_clause(p) for p in problems)}.{detail} "
            "It has not been tested.")


def _as_clause(problem: str) -> str:
    return {"not actionable: it leaves the change undecided": "left the change undecided",
            "not actionable: a wording change with no new wording": "gave no new wording"}.get(
        problem, f"failed this check: {problem}")
