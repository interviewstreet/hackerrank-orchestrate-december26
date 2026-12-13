# Campaign Intelligence Agent (`code/`)

Deterministic, evidence-driven campaign budget allocation agent and independent evaluator for the HackerRank Orchestrate December 2026 challenge.

## Setup

Activate the existing Python 3.14.6 virtual environment (or install dependencies from `requirements.txt`):

```powershell
.\.venv\Scripts\python.exe -m pip install -r code/requirements.txt
```

## Reproduce `output.csv`

From the repository root:

```powershell
.\.venv\Scripts\python.exe code/main.py --dataset-dir dataset --output output.csv
```

To run on the 37 sample requests:

```powershell
.\.venv\Scripts\python.exe code/main.py --dataset-dir dataset --output sample_run.csv --sample
```

## Run Tests

```powershell
$env:PYTHONPATH="code"; .\.venv\Scripts\pytest.exe code/tests/
```

## Architecture & Decision Logic

1. **Data Retrieval & Temporal Cutoffs (`code/data_loader.py`, `code/models.py`):**
   - Loads all 8 SQLite databases read-only, 30 campaign briefs, and request CSVs.
   - Enforces `reported_on <= as_of` across outcome reports, secondary reports, and ad limits, and `effective_on <= decision_deadline` on ad limits.
   - Resolves superseded reports deterministically by latest `reported_on` and splits newline-separated carousel `media_path` entries.
2. **Metric Reconstruction (`code/metrics.py`):**
   - Pools raw spend, qualifying outcomes (`stage='outcome'`, `event=success_event`), and secondary metric numerators/denominators across deliveries before computing ratios.
   - Supports `cost_per_outcome`, `max_confirmed_outcomes`, and `net_value` (including column `outcome_value_usd`, question-embedded signed contribution terms, and full-budget reservation alternatives with `floor()` outcome projections).
   - Preserves `confirmed`, `pending`, `unavailable`, and `projected` statuses without treating missing values as zero.
3. **Allocation Engine (`code/allocator.py`):**
   - Enforces scope eligibility (`eligible == 1`), scope spend caps, active `ad_limits` caps and `remaining_capacity`, and confirmed secondary metric limit compliance (`<=` and `>=`).
   - Leaves unsupported budget in `unallocated_budget_usd` and reconciles `sum(allocations) + unallocated_budget_usd == budget_usd`.
4. **Creative & Comparison Reasoning (`code/creative_analyzer.py`):**
   - Analyzes completed A/B comparisons (`ab_tests.sqlite`) across both arms using settled/cutoff-compliant metrics.
   - Proposes follow-up creative or copy tests using `video_segment_metrics.sqlite` timestamps, ad copy/CTA metadata, and test pricing/budget feasibility parsed from requests.
5. **Independent Evaluator (`code/evaluator.py`):**
   - Independently checks case coverage, scope eligibility, budget reconciliation, scope/ad limits, secondary metric limits, and `source_id` validity for every scored case, writing per-case verdicts to `code/evaluation/evaluation.md`.

## Reproducibility & Model Usage

- The pipeline executes **100% deterministically in Python** (`0` external LLM API calls, `0` tokens, `$0.0000` cost, as recorded in `code/evaluation/usage_report.md`).
- Because no stochastic LLM calls are made in the final run, `output.csv` is bit-for-bit reproducible across repeated runs.
