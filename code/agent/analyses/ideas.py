"""Other brands and earlier campaigns as references, and briefs for new creative."""

import re
from datetime import date

from .. import creative as C, ideate
from ..metrics import r2
from ..text import cap1, day, join, pct, step
from .experiments import end, held, lower, rule
from .sentences import fund_sentence, funded_detail, leftover, place, standard_tail


def h_benchmark(p, peer=None):
    p.kind = "peer_reference" if peer else "past_reference"
    did = p.ask["reference_delivery"]
    d, sc = p.tools.reference_delivery(did)
    reps = p.tools.outcomes(did)
    ad = p.tools.ad(d["ad_id"])
    p.fund()
    cur = next((ln for ln in p.elig if any(o["event"] == "outbound_click" for o in ln.all_out)), p.elig[0])
    clicks = next((o for o in cur.all_out if o["event"] == "outbound_click"), None)
    r = next((o for o in reps if "Reporting window" in (o["measurement_definition"] or "")), reps[0])
    defn = r["measurement_definition"] or ""
    win = lambda t: (lambda m: (date.fromisoformat(m[2]) - date.fromisoformat(m[1])).days + 1)(
        re.search(r"window (\S+) through (\S+?)\.?$", t)
    )
    days, cdays = win(defn), win(clicks["measurement_definition"]) if clicks else None
    off = [f for f in ("region", "audience", "platform", "channel", "device", "os", "language", "age_band") if sc[f] != cur.scope[f]]
    blocks = []
    if r["event"] != "outbound_click":
        blocks.append(
            "it counts all interactions, including reactions, instead of outbound clicks"
            if r["event"] == "engagement_interaction"
            else "it counts engaged sessions instead of outbound clicks"
        )
    if "partial" in defn or "incomplete" in defn:
        blocks.append("its final day is incomplete")
    if "pooled" in defn:
        blocks.append("it pools two different placements")
    if off:
        blocks.append("its " + join(off) + " differs")
    if cdays and days != cdays:
        blocks.append(f"it covers {days} days against {cdays} for the client")
    ctr = 100.0 * r["count"] / d["impressions"] if r["event"] == "outbound_click" else None
    cctr = 100.0 * clicks["count"] / next(x for x in cur.d if x["delivery_id"] == clicks["delivery_id"])["impressions"] if clicks else None
    p.note("reference_comparability", reference=did, blocks=blocks, reference_ctr=r2(ctr), client_ctr=r2(cctr))
    name = peer if peer and not own_ad(p, ad) else "the earlier report"
    p.ref(
        did,
        f"Reference extract: {ad['ad_id']} in {sc['region']} on {day(d['delivery_date'])}, {d['impressions']:,} impressions, {r['count']:,} {step(r['event'])}.",
    )
    for o in reps:
        p.ref(
            o["report_id"],
            (o["measurement_definition"] or o["event"].replace("_", " ")).split(" Reporting window")[0] + f" Count {o['count']:,}.",
        )
    if clicks:
        p.ref(clicks["report_id"], f"{clicks['count']:,} paid outbound clicks for {cur.ad_id} in the current window.")
    if peer and own_ad(p, ad):
        p.say.append(
            f"{cap1(did.replace('_', ' '))} is the client’s own earlier {ad['ad_id']} run, not a {peer} result, so it says nothing about {peer}’s performance."
        )
    if blocks:
        p.say.append(
            f"No usable benchmark: {name if name != 'the earlier report' else 'the reference'} cannot be compared because {join(blocks)}."
        )
    else:
        same_window = peer and defn.split("window ")[1] == clicks["measurement_definition"].split("window ")[1]
        p.say.append(
            f"Use {'it' if peer and own_ad(p, ad) else name} only as a click-through reference: {pct(ctr)} ({r['count']:,} of {d['impressions']:,}) against {pct(cctr)} for {cur.ad_id}, counted the same way over {days} days"
            + (" in the same audience and dates." if same_window else " for the same audience in an earlier period.")
        )
    other = next((o for o in reps if o["stage"] == "outcome" or "campaign outcome" in (o["measurement_definition"] or "")), None)
    if other and peer:
        p.say.append(
            f"Its {other['count']} results count {'the client’s own earlier run' if own_ad(p, ad) else peer + '’s own customers'}, so they cannot set a target for {p.evn}."
        )
    elif not peer:
        p.say.append(f"It has no settled count of {p.evn}, so it cannot decide spend.")
    p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p, 2) + [leftover(p)]
    p.reference = {"delivery_id": did, "ctr": r2(ctr), "client_ctr": r2(cctr), "usable": not blocks}
    if peer:
        base = p.funded()[0] if p.alloc else None
        if base:
            g = p.idea("peer", base.ad, peers=[ad] if not own_ad(p, ad) else peer_ads(p, peer))
            element, pid = g["element"], g["source_ad"]
            on_copy = element == ideate.COPY
            p.ref(pid, f"{peer} creative shows {end(lower(g['detail']))}")
            p.recs.append(
                {
                    "ad_variant_id": base.ad_id,
                    "element": element,
                    "proposed_change": ideate.first_line_change(g) if on_copy else g["change"],
                    "reference": f"{peer} {pid}: {g['detail']}",
                    "reason": f"{end(g['why'])} Borrow the idea only. The {peer} result does not predict {p.evn}.",
                    "source_id": pid,
                }
            )
            hold = held(p, base.ad, base)
            hold = (
                hold
                if on_copy
                else ["copy"] + [f"rest of the {h}" if h in ("footage", "image") else h for h in hold if h != "rest of the copy"]
            )
            p.comps.append(
                {
                    "status": "proposed",
                    "comparison_id": None,
                    "arms": [f"Current {base.ad_id}", f"{base.ad_id} with the new {element}"],
                    "varied": [element],
                    "held_fixed": [h for h in hold if h != element],
                    "decision_rule": rule(p),
                }
            )
            p.idea_line = ideate.sentence(g, base.ad_id, peer)
            p.note(
                "borrowed_idea",
                ad_id=base.ad_id,
                source=pid,
                varied=[element],
                idea_by=g["by"],
                critic=g["critic"],
                **({"call": g["call"]} if "call" in g else {}),
            )


def own_ad(p, ad):
    return ad["campaign_id"] == p.req["campaign_id"] and ad["ad_source"] != "peer"


def peer_ads(p, *brands):
    """Other brands' ads filed under this campaign, for the named brands or for every brand the question names."""
    return [
        a
        for a in p.tools.s.ads.values()
        if a["campaign_id"] == p.req["campaign_id"]
        and a["ad_source"] == "peer"
        and (a["brand"] in brands or not brands and a["brand"] in p.q)
    ]


def h_brief(p):
    """A brief for one new still, written by the model from the client's ads and the brand the question names."""
    p.kind = "new_still_brief"
    p.fund()
    p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p, 2) + [leftover(p)]
    b = p.funded()[0] if p.alloc else p.elig[0]
    g = p.idea("brief", b.ad, peers=peer_ads(p) + [ln.ad for ln in {x.ad_id: x for x in p.elig}.values()], market=place(b))
    src, button = p.tools.ad(g["source_ad"]), b.ad["cta"] or "no"
    p.say.append(
        f"For the new still, {end(g['change'][0].lower() + g['change'][1:])} Borrow one detail from the {src['brand']} ad: {lower(end(g['detail']))} {end(g['why'])}"
    )
    p.say.append(f"Put “{g['headline']}” on the art and use the copy “{g['line']}” Do not borrow this: {lower(end(g['avoid']))}")
    p.recs.append(
        {
            "ad_variant_id": None,
            "element": "new still image and copy",
            "proposed_change": f"Image: {end(g['change'])} Headline on the art: “{g['headline']}” Copy: “{g['line']}” Button: {button}.",
            "reference": f"{src['brand']} {src['ad_id']}: {g['detail']}",
            "reason": g["why"],
            "source_id": src["ad_id"],
        }
    )
    p.ref(src["ad_id"], f"{src['brand']} creative shows {end(lower(g['detail']))} Not borrowed: {end(lower(g['avoid']))}")
    for ln in p.elig:
        p.ref(ln.ad_id, f"Current creative: {C.describe(ln.ad)}")
    p.comps.append(
        {
            "status": "proposed",
            "comparison_id": None,
            "arms": [f"Current {b.ad_id} still", "New still from the brief"],
            "varied": ["image scene"],
            "held_fixed": [
                f"{b.ad_id} copy",
                f"{button} button",
                "offer",
                "destination",
                f"{place(b)} audience",
                "placement",
                "dates",
                "spend per arm",
            ],
            "decision_rule": rule(p, "the new still"),
        }
    )
    p.note("new_brief", source=src["ad_id"], idea_by=g["by"], critic=g["critic"], **({"call": g["call"]} if "call" in g else {}))
