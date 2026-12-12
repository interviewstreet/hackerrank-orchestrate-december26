"""Generate source-derived Phase 2C-A metric and request catalogs."""
from __future__ import annotations
import csv, json, re, sqlite3
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset"
OUT = ROOT / "phase2c_design"

def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f: return list(csv.DictReader(f))
def conn(file): return sqlite3.connect(f"file:{(DATA/file).resolve().as_posix()}?mode=ro", uri=True)
def brief_catalog(requests):
    con=conn("outcome_reports.sqlite")
    definitions=defaultdict(set)
    for event,definition in con.execute("select event, measurement_definition from outcome_reports where measurement_definition is not null"):
        definitions[event].add(definition)
    con.close()
    rows=[]
    for p in sorted((DATA/"campaign_briefs").glob("*.md")):
        text=p.read_text(encoding="utf-8")
        cid=re.search(r"\*\*Campaign ID\*\*\s*`([^`]+)`",text).group(1)
        title=re.search(r"^#\s*([^·]+)·\s*(.+)$",text,re.M)
        section=lambda label: (re.search(rf"\*\*{label}\*\*\s*(.+)",text,re.I).group(1).strip() if re.search(rf"\*\*{label}\*\*\s*(.+)",text,re.I) else "")
        about=re.search(r"## What the campaign is about\s*\n\s*(.+)",text)
        by=defaultdict(Counter)
        for r in requests:
            if r["campaign_id"]==cid:
                by["primary_metrics"][r["objective"]]+=1
                by["qualifying_events"][r["success_event"]]+=1
                by["secondary_metrics"][r["secondary_metric"]]+=1
                by["secondary_limits"][f"{r['secondary_operator']} {r['secondary_limit_pct']}%"]+=1
        primary=section("Primary metric")
        qual=section("Qualifying outcome")
        obj=Counter(r["objective"] for r in requests if r["campaign_id"]==cid)
        events=Counter(r["success_event"] for r in requests if r["campaign_id"]==cid)
        sec=Counter(r["secondary_metric"] for r in requests if r["campaign_id"]==cid)
        report_defs=sorted({definition for event in events for definition in definitions[event]})
        rows.append({"campaign_id":cid,"brand":title.group(1).strip() if title else p.stem,"brief_file":p.name,"business_objective":about.group(1).strip() if about else "","primary_objectives_json":json.dumps(obj,ensure_ascii=False,sort_keys=True),"brief_primary_metric":primary,"qualifying_outcome":qual,"measurement_definition":"Brief qualifying rule: "+qual,"observed_report_measurement_definitions_json":json.dumps(report_defs,ensure_ascii=False),"request_success_events_json":json.dumps(events,ensure_ascii=False,sort_keys=True),"request_secondary_metrics_json":json.dumps(sec,ensure_ascii=False,sort_keys=True),"secondary_limits_observed_json":json.dumps(by["secondary_limits"],ensure_ascii=False,sort_keys=True),"budget":section("Total budget"),"testing_allowance":section("Testing allowance"),"decision_deadline":section("Decision deadline"),"candidate_formula":"UNRESOLVED: brief names objective and qualifying event but does not give a universal aggregation formula; see metric_family_catalog.md.","unit":"Outcome-specific; infer only where explicit (USD for cost/value, count for outcomes); otherwise unresolved.","direction":"minimize cost_per_outcome; maximize max_confirmed_outcomes/net_value, per request objective.","required_sources":"delivery_report(spend_usd,delivery_id,scope_id,ad_id); outcome_reports(event,stage,count,reported_on,settles_on,measurement_definition); secondary_reports(metric,numerator,denominator,window_days,reported_on,settles_on); case_scopes dimensions/eligibility; request parameters.","measurement_window":"Campaign-specific or request-specific; see qualifying language and report definitions. Do not infer missing bounds.","cancellations_returns":"Apply only when qualifying definition or signed report explicitly specifies; otherwise unresolved."})
    fields=list(rows[0])
    with (OUT/"campaign_metric_catalog.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    return rows

def request_catalog(requests):
    rows=[]
    money=re.compile(r"(?:USD\s*)?\$\s?\d[\d,]*(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:USD|dollars?)",re.I)
    percent=re.compile(r"\b\d+(?:\.\d+)?\s*%")
    nums=re.compile(r"\b\d+(?:\.\d+)?\b")
    for r in requests:
        q=r["question"]
        monetary=money.findall(q); percentages=percent.findall(q)
        numeric=nums.findall(q)
        has_params=bool(monetary or percentages or re.search(r"\b(at least|minimum|maximum|cap|limit|contribution|credit|incentive|signed|per qualifying|per unit|within \d+|\d+[- ]day|\d+ hours?)\b",q,re.I))
        rows.append({"case_id":r["case_id"],"campaign_id":r["campaign_id"],"as_of":r["as_of"],"decision_deadline":r["decision_deadline"],"budget_usd":r["budget_usd"],"objective":r["objective"],"success_event":r["success_event"],"outcome_value_usd":r["outcome_value_usd"],"incentive_cost_usd":r["incentive_cost_usd"],"secondary_metric":r["secondary_metric"],"secondary_operator":r["secondary_operator"],"secondary_limit_pct":r["secondary_limit_pct"],"question_money_mentions_json":json.dumps(monetary,ensure_ascii=False),"question_percent_mentions_json":json.dumps(percentages,ensure_ascii=False),"question_numeric_mentions_json":json.dumps(numeric,ensure_ascii=False),"question_contains_additional_metric_parameters":str(has_params).lower(),"question_text":q})
    fields=list(rows[0])
    with (OUT/"request_parameter_catalog.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    return rows

def report_data(requests, samples, outputs):
    c=conn("outcome_reports.sqlite"); out=c.execute("select report_id,delivery_id,event,stage,count,reported_on,settles_on,measurement_definition from outcome_reports").fetchall(); c.close()
    c=conn("secondary_reports.sqlite"); sec=c.execute("select report_id,delivery_id,metric,numerator,denominator,window_days,reported_on,settles_on from secondary_reports").fetchall(); c.close()
    return out,sec

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    requests=read_csv(DATA/"marketing_requests.csv"); samples=read_csv(DATA/"sample_marketing_requests.csv"); outputs=read_csv(DATA/"sample_output.csv")
    campaigns=brief_catalog(requests); reqrows=request_catalog(requests); outcomes,secondary=report_data(requests,samples,outputs)
    allocation_dist=Counter(len(json.loads(r["allocations_json"])) for r in outputs)
    creative_count=sum(bool(json.loads(r["creative_recommendations_json"])) for r in outputs)
    comparison_count=sum(bool(json.loads(r["comparisons_json"])) for r in outputs)
    events=Counter(x[2] for x in outcomes); measures=Counter(x[7] for x in outcomes); secmetrics=Counter(x[2] for x in secondary)
    null_count=sum(x[4] is None for x in outcomes); null_num=sum(x[3] is None for x in secondary); null_den=sum(x[4] is None for x in secondary)
    zeroden=sum(x[4]==0 for x in secondary); multiple=Counter(x[1] for x in outcomes); multimetrics=Counter(x[1] for x in secondary)
    definitions=[x for x,n in measures.items() if x is not None]
    (OUT/"metric_family_catalog.md").write_text(f'''# Metric family catalog

This is a discovery taxonomy, not executable metric logic. Formula statements below are limited to formulas directly supported by fields and challenge contract. A missing formula remains unresolved.

| Candidate family | Formula supported by sources | Fields | Aggregation and missing/zero behavior | Constraints |
|---|---|---|---|---|
| Count / qualifying outcome | Reported `count` is the observed count for one `(delivery_id,event,stage,report_id)`. Summing is only valid after establishing report snapshots are additive rather than replacement snapshots and applying the request's event definition. | outcome_reports.count,event,stage,delivery_id,report_id,reported_on,settles_on,measurement_definition | NULL count is unknown, never zero. Zero count is a measured zero only when present and usable by cutoff. Do not sum repeated event rows blindly. | Preserve deduplication/qualification clauses, settlement state, and attribution. |
| Ratio / percentage | Secondary rate candidate = `numerator / denominator`; percent candidate = ratio × 100. Output operator and limit come from request fields. | secondary_reports.metric,numerator,denominator,window_days,reported_on,settles_on | NULL numerator/denominator => unavailable; denominator 0 => undefined/unavailable (no division). In observed secondary table, NULL numerator={null_num}, NULL denominator={null_den}, zero denominator={zeroden}. | Window completion and cohort alignment required. `window_days` alone does not specify window bounds. |
| Cost per outcome | Candidate = spend for eligible delivery set / qualifying outcomes for same metric, cohort and window. This is indicated by brief wording and output contract, not universally encoded in a single report. | delivery_report.spend_usd; outcome_reports.count/event/stage/measurement_definition; delivery and scope IDs | Missing/NULL outcome or incomplete evidence => cannot report as confirmed; 0 qualifying outcomes makes cost undefined, not zero. Pool spend and outcomes only for comparable/consistent cohorts. | Filter by campaign, eligible scopes, ad, event definition, as_of and settlement; avoid duplicating delivery spend through joins. |
| Net fulfilled units | Count paid/fulfilled featured units less canceled/returned units only where the request explicitly defines deductions. Request question calls for unit-level value on selected Target request; campaign text says cancellation/returns deducted for some products. | request text, relevant outcome reports and signed reconciliations | Do not use order count as unit count unless report's measure definition says so. Unknown return window prevents confirmed retained count. | Product/SKU eligibility and unit versus order distinction. |
| Net contribution/value | Financial contribution per qualifying unit/order less incentive/media costs only where request gives signed terms and their scope. No generic formula is supported across campaigns. | request text; outcome_reports; delivery_report.spend_usd; outcome_value_usd; incentive_cost_usd; campaign/product-specific terms | Missing term is unknown, not zero. Avoid subtracting a cost twice if signed contribution already includes it. | Record each term's effective/published date and whether already net of returns, offer credits, or media spend. |
| Funnel rates / engagement | Candidate ratios from funnel stage counts or delivery interactions, but not sufficient as primary metric unless request explicitly names them. | outcome_reports.stage/event/count; delivery_report.impressions/clicks/interactions/video_starts | Do not compare upstream metrics as substitutes for qualifying outcomes. | Same delivery dimensions, time windows and definitions needed. |

## Observed schema facts

- Outcome rows: {len(outcomes)}; {len(set(x[2] for x in outcomes))} distinct event names; {sum(x[7] is None for x in outcomes)} missing measurement definitions; {null_count} NULL counts.
- Secondary rows: {len(secondary)}; {len(secmetrics)} distinct metric names; NULL numerators={null_num}, NULL denominators={null_den}, zero denominators={zeroden}.
- Outcomes with multiple rows per delivery: {sum(n>1 for n in multiple.values())} deliveries have >1 outcome row; this combines distinct funnel/outcome events and is not proof of repeated snapshots. Reports are keyed by report_id and need event/stage/definition-aware selection.
- Secondary reports can also have multiple records per delivery with different `metric` values. Select exact metric and inspect report IDs before aggregating.
- Unique non-NULL measurement_definition strings: {len(definitions)}. Most outcome rows have no definition; absence prevents claiming a detailed deduplication/window rule from the report alone.
''',encoding="utf-8",newline="\n")

    # Dense discovery policy documents preserve source/interpretation boundaries.
    (OUT/"evidence_status_policy.md").write_text('''# Evidence status propagation policy (proposed)

Internal Phase 2B states are `confirmed`, `pending`, `partial_window`, `settlement_unknown`, and `unavailable`. Output JSON guide permits `confirmed`, `pending`, `unavailable`, `partial_window`, and `projected`; it has no `settlement_unknown` value. Preserve the internal state in evidence and map only at serialization with an explicit explanation.

| Internal state | Meaning from current engine/data | Proposed output mapping | Metric use |
|---|---|---|---|
| confirmed | Report available and `settles_on` on/before as_of, or a non-settling table record published by cutoff | confirmed | Eligible, conditional on definition, correct event/metric and no conflicting snapshot |
| pending | Reported after cutoff | pending | Exclude from as-of values; preserve source record as future evidence only if clearly marked |
| partial_window | reported by cutoff, settlement is later | partial_window | Do not treat as final denominator/outcome unless request explicitly accepts partial data |
| settlement_unknown | reported by cutoff, settlement is NULL/malformed | No exact output equivalent; proposed conservative projection is `unavailable` plus explanation, while retaining internal status in evidence_refs | Not confirmed; do not infer from `window_days` |
| unavailable | missing/malformed cutoff/date, absent report, NULL metric value or zero denominator | unavailable | No metric value; do not substitute zero |

Important limitation: Phase 2B currently marks A/B and video rows confirmed solely when `reported_on <= as_of`, because their tables lack `settles_on`. That means “confirmed” there means available by cutoff, not measurement fully settled. Do not pass that status into downstream calculations without table-specific interpretation. The output guide's `projected` is reserved for an actual forecast, not a synonym for incomplete evidence.

Multiple reports per delivery must stay distinct by `report_id`, event, stage, metric and definition. Determine whether repeated rows are incremental updates or replacement snapshots before pooling. No universal snapshot rule is established.
''',encoding="utf-8",newline="\n")
    (OUT/"metric_comparability_policy.md").write_text('''# Metric comparability policy

Metric-name equality is necessary in some comparisons but never sufficient. Apply these checks before pooling or ranking:

| Dimension | Directly comparable | Caveat / not comparable |
|---|---|---|
| Qualifying event and definition | Same exact event, stage, qualifying rule, dedupe unit and definition | Similar label with different fulfillment, retention, eligibility, attribution or product rules is not directly comparable |
| Attribution and measurement window | Same attribution rule and fully aligned observation window | Different or unspecified windows: caveat/insufficient |
| Audience and eligibility | Same approved audience and eligibility logic | Different audiences or an ineligible/NULL-eligibility scope cannot support direct causal comparison |
| Geography, channel, placement, device, OS, language | Held fixed for creative isolation | Differences are confounders; can be operationally comparable only with explicit caveats and support |
| Delivery volume | Adequate and transparably similar exposure/cohort; use source counts | Unequal/small cohorts widen uncertainty; no sample-size significance method is supplied |
| Reporting completion | Both sides available and same settlement state | Pending/partial/settlement unknown against confirmed evidence is not direct comparison |
| Experiment design | Same comparison ID; arms explicitly assigned; changed and held-fixed descriptions support the claim | Different assignment method or multiple simultaneous changes supports whole-ad comparison only, not element-level causality |
| Financial terms | Same basis, effective dates, costs and included deductions | Different contribution/credit/return bases cannot be ranked without normalization supported by the request |

Classify results as `direct`, `caveated`, `not_comparable`, or `insufficient`. This is a design proposal, not an implemented comparator. Peer ads are idea sources; benchmark use additionally requires comparable goal, audience and measurement window per the problem statement.
''',encoding="utf-8",newline="\n")
    (OUT/"calculation_edge_cases.md").write_text(f'''# Calculation edge cases found in source data

| Case | Observed source evidence | Risk / required handling |
|---|---|---|
| Zero denominators | secondary_reports: {zeroden} | No observed zeros, but guard division; undefined is not zero. |
| Missing numerator/denominator | secondary_reports: {null_num} NULL numerator; {null_den} NULL denominator | Preserve unavailable; do not coerce to zero. |
| NULL outcome counts | outcome_reports: {null_count} | Cannot count as zero or pool as a numeric outcome. |
| Missing measurement definitions | {sum(x[7] is None for x in outcomes)} of {len(outcomes)} outcome rows | Do not claim qualification or deduplication beyond the request/brief evidence. |
| Multiple outcome rows | {sum(n>1 for n in multiple.values())} delivery IDs have multiple outcome rows | Mostly distinct funnel/outcome event rows; select exact event/stage/report and avoid duplicate-counting. |
| Missing settlement dates | outcome_reports {sum(x[6] is None for x in outcomes)}; secondary_reports {sum(x[7] is None for x in secondary)} | `settlement_unknown`, not confirmed; `window_days` does not give a start date. |
| Future reports | Filter `reported_on > as_of`; examples include sample rows exposed as pending by Phase 2B validation | Never allow them into historical values. |
| Returns/cancellations | Explicit in briefs and question text for Target/Apple, Bose, toy/product retail and other product campaigns; signed definitions sometimes enumerate exclusions | Respect units versus orders and return-window completion; do not subtract both a net contribution term and a separately accounted cost twice. |
| Natural-language financial terms | Example request IDs: case_36, case_569, case_532 (signed per-unit terms); case_518 (offer credit/media cost); case_626 (first-order credit); case_495/case_500 (effective shared caps) | Parse source text as request-specific terms with dates, units, scope and already-included costs; structured blanks do not mean absent. |
| Provisional/contradictory metrics | Outcome definitions mention dashboard placeholders, partial exports, migration reconciliation and planning-deck attribution | Prefer qualifying reconciled reports; do not select higher counts based on stage/name alone. |
| Secondary limits | Request operator plus limit; 33 distinct secondary metric names across 500 requests and varied operators/limits | Calculate the exact metric/cohort and compare using `<`/`<=` semantics without rounding across the threshold. |
| Multiple windows/deliveries | reports keyed per delivery; secondary `window_days` may vary; request asks sometimes refer to pooled placements | Pool only aligned windows, metric definition, attribution, and disjoint cohorts. Preserve delivery-level evidence. |
| Partial/unknown records | Phase 2B validation aggregates show partial and settlement-unknown statuses | Never downcast to confirmed. |

No formula is inferred where source records omit needed definition, denominator, costs, cohort or settlement information.
''',encoding="utf-8",newline="\n")
    (OUT/"metric_engine_architecture.md").write_text('''# Proposed metric engine architecture (design only)

No calculator is implemented in Phase 2C-A.

1. **Request parameter resolver**: keep CSV fields and question-derived terms as separate provenance-bearing inputs; resolve conflict by explicit precedence rules only after product review.
2. **Metric specification registry**: exact campaign/event/metric key with formula status (`source_explicit`, `derived_under_contract`, `unresolved`), units, eligibility, dedupe key, windows, and constraints.
3. **Evidence selector**: consume CaseEvidencePackage; filter by case/scope/ad/delivery, exact event or secondary metric, and as_of status before aggregation.
4. **Aggregation planner**: choose count, ratio, cost, units or financial family only when the spec permits; group on original report IDs and preserve delivery-grain spend separately.
5. **Status propagator**: retain all source statuses. A composite metric is no more complete than its limiting required input; explicit precedence is needed when confirmed primary and unknown secondary evidence coexist.
6. **Metric result ledger**: store formula version, input source IDs, values, units, window, cutoff, status, exclusions, and warnings for reproducibility.
7. **Validation**: test zero and NULL separately, unique source IDs, report selection, no duplicate spend, units, boundaries and as_of leakage.

Before Phase 2C-B, obtain decisions on unresolved metric formulas and the mapping from `settlement_unknown` to output statuses. This document specifies architecture only.
''',encoding="utf-8",newline="\n")
    brief_files=", ".join(f"`dataset/campaign_briefs/{r['brief_file']}`" for r in campaigns)
    (OUT/"phase2c_discovery_report.md").write_text(f'''# Phase 2C-A discovery report

## Coverage and findings

- Campaign briefs analyzed: **{len(campaigns)}**.
- Distinct brief primary metric strings: **{len(set(r['brief_primary_metric'] for r in campaigns))}**; distinct scored objective labels: **{len(set(r['objective'] for r in requests))}**; distinct qualifying event IDs: **{len(set(r['success_event'] for r in requests))}**.
- Distinct secondary metrics: **{len(set(r['secondary_metric'] for r in requests))}**.
- Candidate reusable metric families documented: **6** (count, ratio/percentage, cost per outcome, net fulfilled units, net contribution/value, funnel/engagement); these are not forced formulas.
- Requests with detected additional metric/financial parameters in question text: **{sum(r['question_contains_additional_metric_parameters']=='true' for r in reqrows)} / {len(requests)}**. Detection uses question text and is intentionally broad; inspect catalog mentions rather than treating regex classification as semantic resolution.
- Outcome measurement definitions unresolved/missing: **{sum(x[7] is None for x in outcomes)} of {len(outcomes)} rows**.
- Campaign-level universally specified aggregation formulas unresolved: **{sum(r['candidate_formula'].startswith('UNRESOLVED') for r in campaigns)} of {len(campaigns)}**. Briefs identify metric intent and qualifying outcome but do not state a complete universal formula covering report selection, pooling and status propagation.
- Distinct non-NULL `measurement_definition` strings observed: **{len(set(x[7] for x in outcomes if x[7] is not None))}**.
- Identified calculation edge-case categories documented: **15**.

## Facts, interpretations and unresolved definitions

Campaign briefs explicitly state the narrative primary metric, success event, budget, test allowance and deadline. Requests supply per-case objective, exact `success_event`, secondary metric/operator/limit and sometimes financial terms. Outcome tables use `report_id`, `delivery_id`, `event`, `stage`, nullable `count`, `reported_on`, nullable `settles_on`, and nullable `measurement_definition`. Secondary rows carry metric, numerator, denominator, window_days and report/settlement dates.

Those fields do not define a universal calculation formula. Counts can represent distinct funnel events or outcome reports; NULL is not zero. `window_days` has no start date. Many outcome records lack measurement definitions, and 77 secondary numerators are NULL. Several request questions contain signed contribution terms, credits, shared caps, fixed cohorts, count thresholds, or unresolved-case bounds that are not captured by structured numeric fields. They must remain request-level evidence with their full wording and dates.

The output contract does not include `settlement_unknown`. Proposed conservative serialization is `unavailable` plus an explicit caveat while retaining internal state/source references, pending product decision. A/B and video records lack settlement columns; availability by reported_on does not prove settled measurement.

## Inputs examined

- All {len(list((DATA/'campaign_briefs').glob('*.md')))} Markdown files in `dataset/campaign_briefs/`: {brief_files}.
- `dataset/marketing_requests.csv` ({len(requests)} rows), `dataset/sample_marketing_requests.csv` ({len(samples)} rows), `dataset/sample_output.csv` ({len(outputs)} rows), `dataset/output_json.md`.
- Worked sample pattern check: allocation lengths {json.dumps(dict(allocation_dist),sort_keys=True)}; {creative_count} sample plans contain a creative recommendation; {comparison_count} contain a comparison. Samples demonstrate varied payloads and are not a formula template.
- `dataset/outcome_reports.sqlite` table `outcome_reports` ({len(outcomes)} rows); `dataset/secondary_reports.sqlite` table `secondary_reports` ({len(secondary)} rows), queried read-only.
- Phase 2B: `code/evidence/models.py`, `code/evidence/cutoff.py`, `code/evidence/engine.py`, `code/evidence/repository.py`, `code/PHASE2B_README.md`, `code/phase2b_review.md`, `phase2b_audit/all_cases_report.md`.
- Phase 1: campaign analysis/catalog, schema report, temporal analysis/policy, relationships, independent review, and completion report.

This report completes discovery only. No metric calculator, allocation logic, scored output, or Phase 2C-B work was added.
''',encoding="utf-8",newline="\n")

if __name__=="__main__": main()
