# Phase 2C-A discovery report

## Coverage and findings

- Campaign briefs analyzed: **30**.
- Distinct brief primary metric strings: **30**; distinct scored objective labels: **3**; distinct qualifying event IDs: **30**.
- Distinct secondary metrics: **33**.
- Candidate reusable metric families documented: **6** (count, ratio/percentage, cost per outcome, net fulfilled units, net contribution/value, funnel/engagement); these are not forced formulas.
- Requests with detected additional metric/financial parameters in question text: **288 / 500**. Detection uses question text and is intentionally broad; inspect catalog mentions rather than treating regex classification as semantic resolution.
- Outcome measurement definitions unresolved/missing: **4049 of 4571 rows**.
- Campaign-level universally specified aggregation formulas unresolved: **30 of 30**. Briefs identify metric intent and qualifying outcome but do not state a complete universal formula covering report selection, pooling and status propagation.
- Distinct non-NULL `measurement_definition` strings observed: **166**.
- Identified calculation edge-case categories documented: **15**.

## Facts, interpretations and unresolved definitions

Campaign briefs explicitly state the narrative primary metric, success event, budget, test allowance and deadline. Requests supply per-case objective, exact `success_event`, secondary metric/operator/limit and sometimes financial terms. Outcome tables use `report_id`, `delivery_id`, `event`, `stage`, nullable `count`, `reported_on`, nullable `settles_on`, and nullable `measurement_definition`. Secondary rows carry metric, numerator, denominator, window_days and report/settlement dates.

Those fields do not define a universal calculation formula. Counts can represent distinct funnel events or outcome reports; NULL is not zero. `window_days` has no start date. Many outcome records lack measurement definitions, and 77 secondary numerators are NULL. Several request questions contain signed contribution terms, credits, shared caps, fixed cohorts, count thresholds, or unresolved-case bounds that are not captured by structured numeric fields. They must remain request-level evidence with their full wording and dates.

The output contract does not include `settlement_unknown`. Proposed conservative serialization is `unavailable` plus an explicit caveat while retaining internal state/source references, pending product decision. A/B and video records lack settlement columns; availability by reported_on does not prove settled measurement.

## Inputs examined

- All 30 Markdown files in `dataset/campaign_briefs/`: `dataset/campaign_briefs/amazon.md`, `dataset/campaign_briefs/amul.md`, `dataset/campaign_briefs/apple.md`, `dataset/campaign_briefs/att.md`, `dataset/campaign_briefs/barnes-and-noble.md`, `dataset/campaign_briefs/bose.md`, `dataset/campaign_briefs/cadbury.md`, `dataset/campaign_briefs/chagee.md`, `dataset/campaign_briefs/cursor.md`, `dataset/campaign_briefs/dailyobjects.md`, `dataset/campaign_briefs/draftkings.md`, `dataset/campaign_briefs/fanout.md`, `dataset/campaign_briefs/flipkart.md`, `dataset/campaign_briefs/github.md`, `dataset/campaign_briefs/hersheys.md`, `dataset/campaign_briefs/ikea.md`, `dataset/campaign_briefs/jbl.md`, `dataset/campaign_briefs/linkedin.md`, `dataset/campaign_briefs/lovable.md`, `dataset/campaign_briefs/nike.md`, `dataset/campaign_briefs/nvidia.md`, `dataset/campaign_briefs/postman.md`, `dataset/campaign_briefs/puma.md`, `dataset/campaign_briefs/ramp.md`, `dataset/campaign_briefs/red-bull.md`, `dataset/campaign_briefs/renault.md`, `dataset/campaign_briefs/samsung.md`, `dataset/campaign_briefs/starbucks.md`, `dataset/campaign_briefs/stripe.md`, `dataset/campaign_briefs/target.md`.
- `dataset/marketing_requests.csv` (500 rows), `dataset/sample_marketing_requests.csv` (37 rows), `dataset/sample_output.csv` (37 rows), `dataset/output_json.md`.
- Worked sample pattern check: allocation lengths {"0": 2, "1": 13, "2": 20, "3": 2}; 7 sample plans contain a creative recommendation; 7 contain a comparison. Samples demonstrate varied payloads and are not a formula template.
- `dataset/outcome_reports.sqlite` table `outcome_reports` (4571 rows); `dataset/secondary_reports.sqlite` table `secondary_reports` (2193 rows), queried read-only.
- Phase 2B: `code/evidence/models.py`, `code/evidence/cutoff.py`, `code/evidence/engine.py`, `code/evidence/repository.py`, `code/PHASE2B_README.md`, `code/phase2b_review.md`, `phase2b_audit/all_cases_report.md`.
- Phase 1: campaign analysis/catalog, schema report, temporal analysis/policy, relationships, independent review, and completion report.

This report completes discovery only. No metric calculator, allocation logic, scored output, or Phase 2C-B work was added.
