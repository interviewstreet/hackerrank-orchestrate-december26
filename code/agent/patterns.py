"""Pattern reader. Used when no model reading is saved or available, and as the reference the models are compared with."""

import re

START = r"(?:^|(?<=[.!?] ))"  # a question may come after other text
ROUTES = [
    (START + r"Where would the next spend be backed", "breakdown"),
    (START + r"Can we commit the last", "minimum_outcomes"),
    (START + r"The latest performance deck credits", "planning_deck"),
    (START + r"Which additional spend can we actually use", "current_capacity"),
    (START + r"A past campaign report looks stronger", "past_reference"),
    (START + r"Can we use .*? to set an engagement target", "peer_reference"),
    (START + r"The account team credits a single creative edit", "single_edit_claim"),
    (START + r"Review the A/B report", "ab_review"),
    (START + r"The client asks whether to revise the next creative", "launch_review"),
    (START + r"Which existing ad can we fund under the placement review", "placement_cue"),
    (r"The shared cap covers", "shared_cap"),
    (r"The draft creative question is", "draft_question"),
    (r"signed contribution terms published", "signed_unit_value"),
    (r"three fixed booking options", "fixed_options"),
    (r"top \d+% of the image|No alternate artwork, crop", "address_check"),
    (r"can the team credit to the translation", "language_test"),
    (r"have been adjudicated and two are unresolved", "bounded_rate"),
    (r"brief for one new still-image ad", "new_still_brief"),
    (r"signed seven-day reconciliation", "signed_reconciliation"),
    (r"the final result disagree", "reported_discrepancy"),
    (r"Book at most one complete block|full-budget alternatives", "fixed_block"),
    (r"The audited rate must be at least", "audited_share"),
    (r"of media per arm", "priced_test"),
]
ONE = {
    "minimum_outcomes": r"at least (\d+) confirmed outcomes",
    "reference_delivery": r"Use (delivery_\d+) as the reference",
    "peer_brand": START + r"Can we use (.*?) to set an engagement",
    "test_ad": r"follow-up creative test for (ad_\d+) only if",
    "required_cue": r"requires the shipped creative to use (.*?)\. ",
    "test_region": r"separate test slot in (.*?) using the balance",
    "per_arm": r"at least \$(\d+) of media per arm",
    "setup_fee": r"one-time \$(\d+) setup fee",
}


ART = r"images?|photo|picture|artwork|artboard|video|footage|caption|copy|shot|view|viewers|screen|cover|headline|hero|gallery|frame|presentations?|cut|display|dialog|shoe|button|title"
DEMAND = r"must|requires?|needs?|only|exactly|show|shows|use|keep|cleared|reserved|approved"


def about_the_creative(note):
    """Whether a signed note demands something of what the ad shows. Spend limits, quotes and crops are handled elsewhere."""
    if re.search(r"top \d+% of its height|per arm|for each arm", note):
        return False
    return any(re.search(rf"\b({ART})\b", x, re.I) and re.search(rf"\b({DEMAND})\b", x, re.I) for x in re.split(r"(?<=[.!?])\s+", note))


def signed_conditions(item):
    """Terms that apply whatever else the client asks, strongest first, as the analyses that enforce them.

    The models read the request, but they may not read a signed condition away. A signed note comes before
    a condition that is only claimed in the question.
    """
    notes, out = " ".join(item["notes"]), []
    if re.search(r"top \d+% of the image|No alternate artwork, crop", item["question"]):
        out.append("address_check")  # the account's rule on addresses printed in the art
    if re.search(r"for each arm|per arm|Both slots attach", notes):
        out.append("priced_test")  # a signed quote for the test
    if any(about_the_creative(n) for n in item["notes"]):
        out.append("placement_handoff")  # what the served creative must show
    if re.search(r"requires the shipped creative to use", item["question"]):
        out.append("placement_cue")  # placement approval named in the request
    return out


def read(item):
    q, notes, tests = item["question"], " ".join(item["notes"]), " ".join(item["tests"])
    intent = next((k for pat, k in ROUTES if re.search(pat, q)), None)
    if not intent:
        intent = (
            "priced_test"
            if re.search(r"for each arm|per arm|Both slots attach", notes)
            else (
                "placement_handoff"
                if any(about_the_creative(n) for n in item["notes"])
                else "assignment_audit" if re.search(r"Owner-signed|Main control|Held fixed:.*audit", tests) else "general"
            )
        )
    facts = {k: m[1] for k, pat in ONE.items() if (m := re.search(pat, q))}
    m = re.search(r"draft creative question is [‘'](.*?)[’']\s", q) or re.search(r"keep visible\? (.*?\?)", q)
    if m:
        facts["creative_question"] = m[1]
    m = re.search(r"shared cap covers (ad_\d+) and (ad_\d+) together", q)
    if m:
        facts["shared_ads"] = list(m.groups())
        facts["shared_caps"] = [
            {"date": d, "amount": float(v)} for d, v in re.findall(r"shared cap published and effective on (\S+) (?:was|is) \$([\d.]+)", q)
        ]
    units = re.findall(r"\$([\d.]+)(?: per qualifying unit)? for (ad_\d+)", q)
    if units:
        facts["unit_values"] = [{"ad": a, "amount": float(v)} for v, a in units]
    return {
        "intents": list(dict.fromkeys(signed_conditions(item) + [intent])),
        "facts": facts,
        "filled": [],
        "reading": "",
        "votes": {"patterns": (signed_conditions(item) + [intent])[0]},
    }
