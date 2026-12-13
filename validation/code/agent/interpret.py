import re

def interpret(case):
    q = case["question"]
    values = {a: float(v) for v, a in re.findall(r"\$(\d+(?:\.\d+)?) for (ad_\d+)", q)}
    for v, a in re.findall(r"\$(\d+(?:\.\d+)?) per qualifying unit for (ad_\d+)", q):
        values[a] = float(v)
    minimum = re.search(r"at least (\d+) confirmed outcomes", q, re.I)
    result = {
        "unit_values": values,
        "min_outcomes": int(minimum.group(1)) if minimum else None,
        "single_reservation": bool(re.search(r"at most one", q, re.I)),
        "extra_conditions": [],
        "projection": bool(re.search(r"project whole qualifying outcomes", q, re.I)),
        "creative_requirement": None,
        "model_reviewed": False,
    }
    gate = re.search(r"(Placement approval requires[^.]*\.|[^.]*signed (?:storefront )?(?:artwork|conditions)[^.]*\.)", q, re.I)
    if gate:
        result["creative_requirement"] = gate.group(1).strip()
    if re.search('storefront image|signed placement crop|artwork clearance',q,re.I):
        result['creative_requirement']=q
    versions=[(d,float(v)) for d,v in re.findall(r'shared cap published and effective on ([0-9-]+) (?:was|is) \$(\d+(?:\.\d+)?)',q,re.I) if d<=case['as_of']]
    result['shared_cap']=max(versions)[1] if versions else float(case['budget_usd'])
    return result
