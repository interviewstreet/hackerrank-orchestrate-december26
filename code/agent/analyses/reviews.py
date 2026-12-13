"""What a finished creative test supports, and whether an edit can be applied."""

from .. import creative as C
from ..text import cap1, day, event, join, language, limit_text, usd
from .comparisons import ad_diff, add_analyzed, analyzed, lift_text
from .experiments import held, propose, rule
from .sentences import due, fund_sentence, funded_detail, leftover, loc, out_due, place, sec, standard_tail


def h_credit(p):
    p.kind = "single_edit_claim"
    p.fund()
    for tid, rows, arms in analyzed(p):
        if len(arms) < 2:
            continue
        a = arms[sorted(arms)[0]][0]
        b = arms[sorted(arms)[1]][0]
        diff = ad_diff(a, b)
        one = len(diff) == 1
        line = C.first_line(b.ad)
        lead = (
            "Only the opening line changed, so this cohort’s difference can be credited to that line."
            if one
            else f"{len(diff)} things changed together, so no single edit can take the credit."
        )
        add_analyzed(p, tid, rows, arms, lead)
        if one:
            p.say.append(f"The claim holds for this test only: the added line “{line}” was the one change. {lift_text(p, a, b)}.")
        else:
            p.say.append(
                f"The claim does not hold: the test changed both the opening line and the button ({a.ad['cta'] or 'none'} to {b.ad['cta'] or 'none'}). {lift_text(p, a, b)} as a package."
            )
        p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p, 2)
        p.say.append(
            f"Repeat it only for the same {place(b)} audience and placement, inside the current cap."
            if p.alloc and p.funded()[0] is b
            else f"Do not repeat {b.ad_id} until its {p.mx} clears the limit."
        )
        if not one:
            p.recs.append(
                {
                    "ad_variant_id": b.ad_id,
                    "element": "opening line",
                    "proposed_change": f"Test the line “{line}” alone, with the {a.ad['cta'] or 'no'} button unchanged.",
                    "reference": f"{b.ad_id} first line: “{line}”",
                    "reason": "The finished test changed the line and the button together.",
                    "source_id": b.ad_id,
                }
            )
            p.comps.append(
                {
                    "status": "proposed",
                    "comparison_id": None,
                    "arms": [f"{a.ad_id} as it ran", f"{a.ad_id} with the new opening line and its original button"],
                    "varied": ["opening line"],
                    "held_fixed": held(p, a.ad, a),
                    "decision_rule": rule(p),
                }
            )
            p.ref(b.ad_id, f"Adds “{line}” and uses the {b.ad['cta'] or 'no'} button")
        p.say.append(leftover(p))
        return
    p.say += [fund_sentence(p)] + funded_detail(p)


def h_review(p):
    p.kind = "ab_review"
    p.fund()
    for tid, rows, arms in analyzed(p):
        if len(arms) < 2:
            continue
        a, b = arms[sorted(arms)[0]][0], arms[sorted(arms)[1]][0]
        diff = ad_diff(a, b)
        go = b.ok is True and b in p.funded()
        add_analyzed(
            p,
            tid,
            rows,
            arms,
            "The edit clears its limit in this cohort." if b.ok else "The edit cannot be applied until its secondary result clears.",
        )
        line = C.first_line(b.ad)
        if go:
            p.say.append(
                f"Yes, apply the edit in {loc(b)}. {lift_text(p, a, b)}, and the added opening line was the only change."
                if len(diff) == 1
                else f"Yes, as a package in {loc(b)}. {lift_text(p, a, b)}, but {join(diff)} changed together."
            )
        else:
            d = due(b)
            why = (
                (f"{b.ad_id}’s {p.mx} is pending" + (f" until {day(d)}" if d else ""))
                if b.ok is None
                else (f"{b.ad_id}: {sec(p, b)}" if b.ok is False else f"{b.ad_id} did not beat the control on cost")
            )
            p.say.append(f"No, do not apply the edit in {loc(b)} yet. {cap1(why)}.")
            if b.cpo and a.cpo and b.cpo < a.cpo:
                p.say.append(
                    f"The early cost of {usd(b.cpo)} against {usd(a.cpo)} per {p.ev1} looks promising, but it is not enough to clear the limit check."
                )
            if d:
                dl = p.req["decision_deadline"]
                p.say.append(
                    f"Review the settled result on {day(d)}"
                    + (f", after the {day(dl)} booking deadline." if d > dl else f", before the {day(dl)} deadline.")
                )
        p.recs.append(
            {
                "ad_variant_id": b.ad_id,
                "element": "opening line",
                "proposed_change": (
                    f"Use the line “{line}” in the next {place(b)} flight."
                    if go
                    else f"Hold the line “{line}” until the {p.mx} settles {limit_text(p.op, p.lim)}."
                ),
                "reference": f"{b.ad_id} first line: “{line}”",
                "reason": "This line is the edit under review.",
                "source_id": b.ad_id,
            }
        )
        p.ref(b.ad_id, f"Edited version opens with “{line}”")
        p.say += [fund_sentence(p)] + funded_detail(p) + [leftover(p)]
        return
    p.say += [fund_sentence(p)] + funded_detail(p)


def h_launch(p):
    p.kind = "launch_review"
    ad_id = p.ask["test_ad"]
    p.fund()
    target = next((ln for ln in p.elig if ln.ad_id == ad_id), None)
    p.say += [fund_sentence(p)] + funded_detail(p)
    zero = target is not None and target.outcomes == 0
    p.note(
        "settled_zero_check",
        ad_id=ad_id,
        settled_count=target.outcomes if target else None,
        status=target.primary_status if target else None,
    )
    for o in target.all_out if target else []:
        if o["event"] == "dashboard_display_count":
            p.ref(o["report_id"], f"Dashboard shows {o['count']} for {ad_id}. It is a display placeholder, not a qualifying count.")
    if zero:
        p.say.append(
            f"{cap1(ad_id)} has a settled count of zero {p.evn}, so the test condition is met. Run one follow-up test and keep rollout money off it."
        )
        propose(p, target, visual=True)
    else:
        if target.outcomes is None:
            d = out_due(target)
            p.say.append(
                f"Do not start a new test for {ad_id}. Its current cohort is still under review"
                + (f" until {day(d)}" if d else "")
                + ", and the zero on the dashboard is only a placeholder."
            )
        else:
            p.say.append(
                f"Do not start a new test for {ad_id}. It settled at {target.outcomes} {event(p.req['success_event'], target.outcomes)}, not zero."
            )
    p.why.update({target: None})
    p.say += [s for s in standard_tail(p, 2) if s] + [leftover(p)]


def h_language(p):
    p.kind = "language_test"
    p.fund()
    for tid, rows, arms in analyzed(p):
        if len(arms) < 2:
            continue
        a, b = arms[sorted(arms)[0]][0], arms[sorted(arms)[1]][0]
        diff = ad_diff(a, b)
        one = len(diff) == 1
        old, new = (language(x.ad["ad_copy"] or "", x.scope["language"]) for x in (a, b))
        add_analyzed(
            p,
            tid,
            rows,
            arms,
            (
                f"Only the language changed, so the difference can be credited to the {new} copy in this cohort."
                if one
                else "The language and the button changed together, so the translation cannot take the credit alone."
            ),
        )
        p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p, 1)
        p.say.append(
            f"{lift_text(p, a, b)}. "
            + (
                f"Only the copy language changed, so the team can credit the {new} translation for this {place(b)} cohort."
                if one
                else f"The button also changed from {a.ad['cta']} to {b.ad['cta']}, so credit the package and not the translation."
            )
        )
        if not one:
            p.recs.append(
                {
                    "ad_variant_id": b.ad_id,
                    "element": "button",
                    "proposed_change": f"Run the same {new} copy with the {a.ad['cta']} button.",
                    "reference": f"{b.ad_id} uses {b.ad['cta']}; {a.ad_id} uses {a.ad['cta']}",
                    "reason": "This separates the language from the button.",
                    "source_id": b.ad_id,
                }
            )
            p.ref(b.ad_id, f"{new} copy with the {b.ad['cta']} button")
            p.comps.append(
                {
                    "status": "proposed",
                    "comparison_id": None,
                    "arms": [f"{a.ad_id} {old} copy with {a.ad['cta']}", f"{new} copy with {a.ad['cta']}"],
                    "varied": ["copy language"],
                    "held_fixed": [
                        "image",
                        f"{a.ad['cta']} button",
                        "offer",
                        "destination",
                        f"{place(a)} audience",
                        "placement",
                        "dates",
                        "spend per arm",
                    ],
                    "decision_rule": rule(p, f"the {new} copy"),
                }
            )
        p.say.append(leftover(p))
