# Data Audit and Implementation Plan (`code/ANALYSIS_REPORT.md`)

**Repository:** `D:\hackerRank\hackerrank-orchestrate-december26`
**Audit Date:** 2026-12-13
**Environment:** Python 3.14.6 (`.venv`), `google-genai`, `pandas`, `pydantic`, `python-dotenv`, `pillow`, `pytest`

---

## 1. Verified Repository Inventory

### Documentation & Templates (Root & `dataset/`)
- `problem_statement.md` â€” Official challenge rules, attribution/cutoff semantics, output contract, and evaluator requirements.
- `README.md` â€” Quick start, dataset overview, output format, and packaging commands.
- `AGENTS.md` â€” Challenge workflow, verification checklist, and append-only `log.txt` format.
- `SUBMISSION.md` â€” Packaging rules for `code.zip`, `output.csv`, and `chat_transcript.zip`.
- `agent_trace_instructions.md` â€” Instructions for exporting coding-agent session traces into `agent-trace.zip`.
- `dataset/output_json.md` â€” JSON schema examples and status conventions for all `_json` columns.
- `dataset/output.csv` â€” Blank submission header (`case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale`).

### Dataset Files (`dataset/`)
| File / Directory | Contents | Verified Size / Count |
| --- | --- | --- |
| `dataset/marketing_requests.csv` | Scored marketing requests | 500 rows, 13 columns |
| `dataset/sample_marketing_requests.csv` | Sample marketing requests (disjoint from scored) | 37 rows, 13 columns |
| `dataset/sample_output.csv` | Worked reference plans for the 37 sample cases | 37 rows, 8 columns |
| `dataset/campaign_briefs/*.md` | Campaign goals, qualifying outcomes, budgets, deadlines | 30 Markdown files |
| `dataset/case_scopes.sqlite` | `case_scopes` table (markets, audiences, placements, eligibility, scope caps) | 1,239 rows |
| `dataset/ad_limits.sqlite` | `ad_limits` table (ad/scope spend & capacity caps, effective/reported dates) | 792 rows |
| `dataset/ads.sqlite` | `ads` table (copy, CTA, media paths, `ad_source`, brand) | 221 rows (207 `campaign`, 14 `peer`) |
| `dataset/media/` | Creative assets (`.jpg` and `.mp4`) across 38 brand subfolders | All referenced files verified on disk |
| `dataset/delivery_report.sqlite` | `delivery_report` table (impressions, clicks, interactions, video_starts, spend) | 2,155 rows |
| `dataset/outcome_reports.sqlite` | `outcome_reports` table (funnel/outcome counts, `reported_on`, `settles_on`) | 4,571 rows |
| `dataset/secondary_reports.sqlite` | `secondary_reports` table (numerator, denominator, `window_days`, dates) | 2,193 rows |
| `dataset/ab_tests.sqlite` | `ab_tests` table (comparison IDs, arms, deliveries, varied/held-fixed notes) | 210 rows |
| `dataset/video_segment_metrics.sqlite` | `video_segment_metrics` table (ms start/end, playbacks, CTA clicks) | 594 rows |

### Existing Workspace Files (`code/`)
- Pre-existing untracked audit scripts (`audit_dataset.py`, `audit_data_quality.py`, `audit_metric_semantics.py`, `audit_relationships.py`, `audit_temporal_evidence.py`), empty `code/main.py`, and `code/evaluation/` directory. Preserved untouched.

---

## 2. Database Relationship Map

All foreign-key joins were verified across all 537 cases (500 scored + 37 sample) with **0 orphan records**:

```text
marketing_requests.csv (case_id, campaign_id, as_of, decision_deadline, budget_usd, ...)
  â”œâ”€â”€ campaign_id â”€â”€â–¶ campaign_briefs/*.md (30/30 matched)
  â”œâ”€â”€ campaign_id â”€â”€â–¶ ads.sqlite:ads (campaign_id, ad_id, ad_source='campaign'|'peer')
  â””â”€â”€ case_id     â”€â”€â–¶ case_scopes.sqlite:case_scopes (scope_id, case_id, eligible, max_spend_usd, ...)
                        â”‚   [Note: 45 peer scopes have case_id=NULL, eligible=NULL, max_spend_usd=NULL]
                        â”œâ”€â”€ scope_id â”€â”€â–¶ ad_limits.sqlite:ad_limits (scope_id, ad_id, max_spend_usd, remaining_capacity, effective_on, reported_on)
                        â””â”€â”€ scope_id â”€â”€â–¶ delivery_report.sqlite:delivery_report (delivery_id, scope_id, ad_id, delivery_date, spend_usd, ...)
                                           â”œâ”€â”€ ad_id       â”€â”€â–¶ ads.sqlite:ads
                                           â”œâ”€â”€ delivery_id â”€â”€â–¶ outcome_reports.sqlite:outcome_reports
                                           â”œâ”€â”€ delivery_id â”€â”€â–¶ secondary_reports.sqlite:secondary_reports
                                           â”œâ”€â”€ delivery_id â”€â”€â–¶ ab_tests.sqlite:ab_tests
                                           â””â”€â”€ delivery_id â”€â”€â–¶ video_segment_metrics.sqlite:video_segment_metrics
```

**Verified Join Integrity:**
- 0 scored or sample `case_id`s missing from `case_scopes`.
- 0 deliveries with unknown `scope_id` or `ad_id`.
- 0 `ad_limits` with unknown `scope_id` or `ad_id`.
- 0 `outcome_reports`, `secondary_reports`, `ab_tests`, or `video_segment_metrics` with unknown `delivery_id`.
- 45 peer deliveries map to the 45 peer scopes (`case_id IS NULL`) and `ads.ad_source == 'peer'`.

---

## 3. Request Distribution and Objective Categories

Across the **500 scored requests** (`marketing_requests.csv`):
- **Unique `case_id`s:** 500 (0 overlap with the 37 sample requests).
- **Campaigns:** All 30 campaigns represented; 30 distinct `success_event` definitions.
- **Budgets:** `budget_usd` ranges from \$120 to \$215 (median \$140).
- **Dates:** `as_of` spans `2026-01-13` to `2026-12-20`; `decision_deadline` spans `2026-01-17` to `2026-12-23`.

### Objective Categories
| `objective` | Count | Primary Calculation |
| --- | ---: | --- |
| `cost_per_outcome` | 418 | Minimize `spend_usd / qualifying_outcomes` (requires `qualifying_outcomes > 0` and settled/usable status). |
| `net_value` | 52 | Maximize `(qualifying_outcomes * value_per_outcome) - spend_usd - (incentive_cost_usd * applicable_count)` (or signed per-ad contribution terms minus spend/cost as specified in the request). |
| `max_confirmed_outcomes` | 30 | Maximize confirmed `qualifying_outcomes` within budget and limits. |

**Important `net_value` Detail:**
- Of 52 `net_value` requests: 36 provide `outcome_value_usd` (10 also provide `incentive_cost_usd`), while **16 have `outcome_value_usd = NaN`** and specify per-ad signed contribution terms directly inside the `question` text (e.g., `case_36`: `$22 per qualifying unit for ad_09 and $25 for ad_11`). The agent must parse/extract per-ad unit values from `question` deterministically (or via verified structured extraction) when `outcome_value_usd` is null.

### Secondary Metric Rules
- **34 distinct `secondary_metric` names** across 500 requests:
  - Upper-bound (`<=` limit %): e.g., `seven_day_uninstall_rate <= 10%`, `late_gift_fulfillment_rate <= 6%`, `live_mode_misrouting_rate <= 2%`, `dealer_no_show_rate <= 18%`.
  - Lower-bound (`>=` limit %): e.g., `approved_poster_share_of_qr_entries >= 85% / 88%`, `correct_practice_org_share_of_workflow_starts >= 82%`, `first_attempt_assigned_test_link_share >= 94% / 95%`, `intended_audience_share_of_delivered_guides >= 80% / 84%`, `target_company_share_of_booked_demos >= 75% / 80%`.

---

## 4. Metric Calculation Requirements

1. **Qualifying Outcomes (`success_event`):**
   - Filter `outcome_reports` to `event == request.success_event` (and `stage == 'outcome'`). Funnel events (`stage == 'funnel'`) are supporting context, not qualifying outcomes.
2. **Primary Metric:**
   - `cost_per_outcome`: `spend_usd / qualifying_outcomes` (USD). If `qualifying_outcomes == 0`, cannot divide by zero (`unavailable` or infinite cost; do not fabricate `0`).
   - `net_value`: Net USD value using `outcome_value_usd`, `incentive_cost_usd`, or per-ad signed contribution terms from `question`, minus `spend_usd` (unless terms already represent net contribution â€” verify per request wording).
   - `max_confirmed_outcomes`: Count of confirmed qualifying outcomes (and/or rate/efficiency tie-break).
3. **Secondary Metric:**
   - `value = (numerator / denominator) * 100.0` (unit: `percent`).
   - Evaluate `meets_limit` against `secondary_operator` (`<=` or `>=`) and `secondary_limit_pct` **only when status is `confirmed`** (or usable per rules); set `meets_limit = null` when `pending` or `unavailable`.
4. **Pooling Across Multiple Deliveries:**
   - When an `(ad_id, scope_id)` or A/B arm has multiple deliveries, pool `spend_usd`, `qualifying_outcomes`, `numerator`, and `denominator` by summing raw counts/spend before dividing â€” never average pre-computed rates or ratios.

---

## 5. Reporting Cutoff and Settlement Rules

Audit of temporal fields against `as_of` across all tables revealed critical filtering rules:

1. **Strict `reported_on <= as_of` Cutoff:**
   - `delivery_report`: 0 rows with `delivery_date > as_of`.
   - `outcome_reports`: **54 rows** have `reported_on > as_of` (future reports â€” MUST be excluded).
   - `secondary_reports`: **71 rows** have `reported_on > as_of` (future reports â€” MUST be excluded).
   - `ad_limits`: **116 rows** have `reported_on > as_of` (future limit revisions â€” MUST be excluded).
   - `ab_tests` and `video_segment_metrics`: 0 rows with `reported_on > as_of`.

2. **Multiple Reports per `(delivery_id, event)` / `(delivery_id, metric)`:**
   - **167** `(delivery_id, event)` pairs have >1 `outcome_reports` row; **76** `(delivery_id, metric)` pairs have >1 `secondary_reports` row.
   - After filtering to `reported_on <= as_of`, select the latest report by `reported_on` (preferring settled/non-null if same date).

3. **Pending vs. Unavailable vs. Confirmed:**
   - `outcome_reports`: 62 rows have `count IS NULL` and `settles_on IS NOT NULL` (32 with `settles_on > as_of`, 30 with `settles_on <= as_of`).
     - If `count IS NOT NULL`: `confirmed` (unless `measurement_definition` or window indicates `partial_window` or `projected`).
     - If `count IS NULL` and `settles_on > as_of`: `pending`.
     - If `count IS NULL` and (`settles_on <= as_of` or `settles_on IS NULL`): `unavailable` (or `pending` if still expected â€” check against `sample_output.csv`).
   - `secondary_reports`: 77 rows have `numerator IS NULL` and `settles_on > as_of` â†’ `pending` (and `meets_limit = null`).
   - **Never treat `null` / unknown as `0`.**

---

## 6. Eligibility and Budget Constraints

1. **Scope Eligibility (`case_scopes`):**
   - `eligible == 1` (726 rows) vs `eligible == 0` (468 rows). Ineligible scopes must receive **\$0** allocation.
   - 80 eligible scopes have `max_spend_usd IS NULL` (62 of these have `ad_limits` rows; the remaining 18 are capped only by `budget_usd` or other constraints).
2. **Ad-Specific Limits (`ad_limits`):**
   - 194 `(scope_id, ad_id)` pairs have >1 `ad_limits` row.
   - **68 rows** have `reported_on <= as_of` AND `effective_on > decision_deadline` (future capacity releases, e.g., `"Next release for..."`). These future releases are **NOT available** for the current decision window (`effective_on <= decision_deadline` must hold for active limits; take the latest applicable limit with `reported_on <= as_of` and `effective_on <= decision_deadline`).
   - When `max_spend_usd == 0.0`, the ad is blocked in that scope (e.g., wrong market name in creative).
   - Check `remaining_capacity` when present.
3. **Budget Reconciliation:**
   - `sum(allocations_json[*].allocation_usd) + unallocated_budget_usd == budget_usd` (exact reconciliation).
   - Unsupported spend (e.g., when eligible options are `pending`/`unavailable`, fail secondary limit, or hit scope/ad caps) must remain in `unallocated_budget_usd`.
   - Proposed test costs are **not** subtracted from `unallocated_budget_usd` (`output_json.md`: `unallocated_budget_usd` is calculated from rollout allocations alone).

---

## 7. Creative Inspection Requirements

- **Media Path Structure:** `ads.sqlite` has 221 ads (`207 campaign`, `14 peer`), all with non-null `media_path`. **6 ads** have newline-separated (`\n`) carousel image paths (up to 8 images per ad). Splitting by `\n` confirms **0 missing files** on disk under `dataset/`.
- **Video Segment Metrics:** 26 scored cases have `video_segment_metrics` rows (`segment_start_ms`, `segment_end_ms`, `playbacks_at_start`, `playbacks_at_end`, `cta_clicks`). Timestamps must be formatted/cited accurately (e.g., `00:03â€“00:04` for `3000â€“4000 ms`).
- **Multimodal Inspection (Gemini API):** Inspect actual images/videos and `ad_copy`/`cta` when creative details affect eligibility (e.g., wrong market/parlour name, language mismatch), attribution, or creative/test recommendations. Cache media inspection results by `ad_id` so each of the 221 ads is inspected at most once, saving tokens and time.

---

## 8. A/B Testing Requirements

- **Completed Comparisons (`ab_tests`):** Present in **96 scored cases**.
  - Must report `status: "analyzed"`, `comparison_id`, `arms`, `varied`, `held_fixed`, and `finding` covering both arms' primary & secondary metrics, secondary limit pass/fail, pending status, and raw counts/spend.
  - Only attribute an effect to a single creative element when the comparison isolates it (`held_fixed` holds audience, placement, offer, spend constant).
- **Proposed Future Tests:**
  - `status: "proposed"`, `comparison_id: null`, `arms`, `varied`, `held_fixed`, `decision_rule`.
  - **52 scored requests** mention test pricing/fees/arm costs in `question`. When present, compute `estimated_cost_usd` (both arms + one-time fees), `available_for_test_usd` (`unallocated_budget_usd`), `fits_budget`, and `fits_deadline` (when a test result deadline is given, accounting for delivery + reporting/settlement window).

---

## 9. Sample Output & JSON Conventions (`dataset/sample_output.csv`)

Inspected all 37 rows of `sample_output.csv` (0 budget reconciliation mismatches):
- `allocations_json`: `[{"ad_variant_id", "scope": {"scope_id"}, "allocation_usd"}]`
- `decision_metrics_json`: `[{"ad_variant_id", "scope": {"scope_id"}, "spend_usd", "qualifying_outcomes", "primary": {"name", "value", "unit", "status"}, "secondary": {"name", "value", "unit", "status", "operator", "limit", "meets_limit", "numerator", "denominator"}}]`
- `creative_recommendations_json`: `[{"ad_variant_id", "element", "reference", "proposed_change", "reason", "source_id"}]`
- `comparisons_json`: `[{"status", "comparison_id", "arms", "varied", "held_fixed", "finding"|"decision_rule", ...optional feasibility fields}]`
- `evidence_refs_json`: `[{"source_id", "detail"}]`
- `unallocated_budget_usd` and `rationale`: scalar numeric and concise string.
- All `_json` cells are compact single-line JSON arrays (`[]` when empty; `null` for pending/undefined; `0` for measured zero).

---

## 10. Risks and Edge Cases

1. **Future Data Leakage:** Failing to filter `reported_on <= as_of` on `outcome_reports` (54 rows), `secondary_reports` (71 rows), and `ad_limits` (116 rows) or `effective_on <= decision_deadline` on `ad_limits` (68 rows).
2. **Duplicate/Superseded Reports:** Taking the wrong row among multiple `outcome_reports` (167 pairs), `secondary_reports` (76 pairs), or `ad_limits` (194 pairs).
3. **`net_value` Text-Only Terms:** 16 `net_value` requests omit `outcome_value_usd` and encode per-ad values in `question`.
4. **Carousel Media Paths:** Failing to split `media_path` on `\n` breaks image loading for 6 ads.
5. **Null vs Zero:** Treating `pending`/`unavailable` `null` values as `0`, or dividing by `0` qualifying outcomes.
6. **Peer Comparability:** Using peer ads (`ad_source == 'peer'`) without verifying comparable objective, audience, and measurement window.

---

## 11. Recommended Implementation Sequence

1. **Phase 1 â€” Deterministic Data & Evidence Layer (`code/data_loader.py`, `code/models.py`):**
   - Load CSVs and SQLite tables, enforce `reported_on <= as_of` and `effective_on <= decision_deadline`, resolve latest reports, parse `net_value` question terms and test pricing/timing constraints.
2. **Phase 2 â€” Metric Reconstruction & Eligibility/Budget Engine (`code/metrics.py`, `code/allocator.py`):**
   - Compute pooled primary/secondary metrics, statuses (`confirmed`, `pending`, `unavailable`, `partial_window`, `projected`), secondary limit checks, and deterministic constrained budget allocation.
3. **Phase 3 â€” Multimodal Creative Intelligence (`code/creative_analyzer.py`):**
   - Verify available Gemini model ID via `google-genai`, inspect all 221 ads (text + images/carousels + videos) with disk-cached structured summaries, and integrate `video_segment_metrics`.
4. **Phase 4 â€” Orchestrated Agent & Reasoning (`code/agent.py`):**
   - Combine deterministic facts + creative cache + Gemini reasoning for `creative_recommendations_json`, `comparisons_json`, `evidence_refs_json`, and `rationale`, with strict Pydantic validation and token/cost tracking.
5. **Phase 5 â€” Independent Evaluator & Sample Calibration (`code/evaluator.py`):**
   - Validate all 37 `sample_marketing_requests.csv` cases against `sample_output.csv` first, then run on all 500 scored requests to produce `output.csv`, `evaluation/evaluation.md`, and `evaluation/usage_report.md`.

---

## 12. Tests Needed Before the Final Run

1. **Schema & Join Tests:** Verify 500 scored cases, 0 missing joins, and `\n`-split media path resolution.
2. **Temporal Cutoff Tests:** Verify exclusion of all `reported_on > as_of` rows and `effective_on > decision_deadline` limits, and correct latest-report selection.
3. **Metric & Objective Tests:** Unit tests for `cost_per_outcome`, `net_value` (column-based and question-parsed), `max_confirmed_outcomes`, `>=` and `<=` secondary operators, and `null` vs `0`.
4. **Budget & Eligibility Tests:** Verify ineligible scopes get \$0, `ad_limits` caps and `max_spend_usd == 0` blocks are respected, and `sum(allocations) + unallocated == budget_usd`.
5. **Sample Regression Tests:** Run pipeline on `sample_marketing_requests.csv` and compare decisions, metrics, and JSON schemas against `sample_output.csv`.
6. **Output Contract & Evaluator Tests:** Verify 500 rows, exact 8-column header, UTF-8/LF, valid single-line JSON arrays, valid `source_id`s, and 100% pass rate on `code/evaluator.py`.
