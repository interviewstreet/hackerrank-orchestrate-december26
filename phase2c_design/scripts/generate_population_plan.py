"""Build a source-linked metric readiness inventory (documentation only)."""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset"
DESIGN = ROOT / "phase2c_design"
OUT = DESIGN / "metric_registry_population_plan.md"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def query(db_name: str, sql: str) -> list[tuple]:
    path = (DATA / db_name).resolve().as_posix()
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def cell(value: object) -> str:
    """Keep Markdown tables valid and source text on one physical line."""
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def metric_label(value: str) -> str:
    # Some catalog entries include the beginning of the brief's formula text.
    value = re.split(r"\s+(?:Divide|Use cohorts|For zero|When a group)\b", value, maxsplit=1)[0]
    return value.strip().rstrip(".")


def main() -> None:
    campaigns = read_csv(DESIGN / "campaign_metric_catalog.csv")
    request_catalog = read_csv(DATA / "marketing_requests.csv")
    request_parameters = read_csv(DESIGN / "request_parameter_catalog.csv")
    sample_requests = read_csv(DATA / "sample_marketing_requests.csv")

    outcomes = query(
        "outcome_reports.sqlite",
        "select report_id, event, stage, count, reported_on, settles_on, measurement_definition "
        "from outcome_reports",
    )
    secondary = query(
        "secondary_reports.sqlite",
        "select report_id, delivery_id, metric, numerator, denominator, window_days, "
        "reported_on, settles_on from secondary_reports",
    )

    outcomes_by_event: dict[str, list[tuple]] = defaultdict(list)
    secondary_by_metric: dict[str, list[tuple]] = defaultdict(list)
    for row in outcomes:
        outcomes_by_event[row[1]].append(row)
    for row in secondary:
        secondary_by_metric[row[2]].append(row)

    requests_by_campaign: dict[str, list[dict[str, str]]] = defaultdict(list)
    requests_by_secondary: dict[str, list[dict[str, str]]] = defaultdict(list)
    sample_by_secondary: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in request_catalog:
        requests_by_campaign[row["campaign_id"]].append(row)
        requests_by_secondary[row["secondary_metric"]].append(row)
    for row in sample_requests:
        sample_by_secondary[row["secondary_metric"]].append(row)

    # These five distinct scored-request metrics include an explicit audited
    # numerator and denominator in the request text. Other names alone do not
    # establish population semantics.
    explicit_semantics = {
        "approved_poster_share_of_qr_entries": (
            "Audited QR sessions initiated at signed Greater London campaign posters / all audited "
            "QR sessions attributed to the ad, including sessions with no submitted claim."
        ),
        "correct_practice_org_share_of_workflow_starts": (
            "Audited first workflow starts in the developer's assigned practice organization / all "
            "audited first workflow starts after attributed installs."
        ),
        "first_attempt_assigned_test_link_share": (
            "Audited merchants whose first checkout attempt used their assigned test-mode link / all "
            "audited merchants who attempted checkout. A corrected retry does not pass this first-attempt check."
        ),
        "intended_audience_share_of_delivered_guides": (
            "Audited successful PDF deliveries to people whose role fits the advertised guide / all "
            "audited successful PDF deliveries; failed deliveries are excluded from the denominator."
        ),
        "target_company_share_of_booked_demos": (
            "Audited demo bookings from companies with at least two supported AI providers and an "
            "attending budget owner identified at booking / all audited demo bookings, including bookings "
            "that do not later attend."
        ),
    }

    lines = [
        "# Metric Registry Population Plan",
        "",
        "Readiness inventory only; no executable metric registry or calculators are created. "
        "Classification is separate from execution safety: `source_explicit` means source text states "
        "the formula's core arithmetic and population, not that all evidence, aggregation or temporal "
        "gates have passed. `derived_under_contract_candidate` needs a reviewed derivation. "
        "`unresolved` means material formula semantics are missing or conflicting. `diagnostic_only` "
        "cannot stand in for the objective; `not_applicable` is outside the current request's metric role.",
        "",
        "## Primary metric population: all 30 campaigns",
        "",
        "Each campaign has one row for its brief-level primary metric. Request-specific objective variants "
        "follow separately. Required measurement definitions below show the catalog definition and the "
        "actual non-NULL definitions observed for matching outcome events; observed values are not an "
        "approval to pool them.",
        "",
        "| Campaign / metric identity | Role / family | Success event(s) | Class | Formula or missing components | Required fields and measurement definition | Aggregation, deduplication, window and settlement | Source references / reason / safe calculation |",
        "|---|---|---|---|---|---|---|---|",
    ]

    objective_variants: set[tuple[str, str, str, str]] = set()
    primary_classes: defaultdict[str, int] = defaultdict(int)
    for campaign in campaigns:
        campaign_id = campaign["campaign_id"]
        brand = campaign["brand"]
        brief = campaign["brief_file"]
        metric = metric_label(campaign["brief_primary_metric"])
        events = json.loads(campaign["request_success_events_json"])
        event_text = "; ".join(events)
        matching_rows = [row for event in events for row in outcomes_by_event[event]]
        definitions = sorted({row[6] for row in matching_rows if row[6]})
        null_definitions = sum(row[6] is None for row in matching_rows)
        outcome_ids = sorted({row[0] for row in matching_rows})
        request_rows = requests_by_campaign[campaign_id]
        request_ids = sorted(row["case_id"] for row in request_rows)

        if campaign_id in {"campaign_04", "campaign_05", "campaign_06"}:
            classification = "source_explicit"
            formula = (
                "The brief explicitly gives spend divided by qualifying outcomes in the matched "
                "group/cohort and reporting period, and specifies a blank ratio for zero outcomes."
            )
            formula_reason = {
                "campaign_04": "Cadbury states spend / confirmed eligible gift claims for the same assigned poster areas and reporting dates.",
                "campaign_05": "Postman states spend / confirmed qualifying downloads in the matched audience and reporting period.",
                "campaign_06": "AT&T states tested-date spend / qualifying four-line households after the seven-day activation window closes.",
            }[campaign_id]
        elif metric.lower().startswith("cost per"):
            classification = "derived_under_contract_candidate"
            formula = "Candidate: eligible historical delivery spend / exact qualifying outcome count."
            formula_reason = "The objective/event support the ratio family, but row selection, pooling, deduplication, report precedence and zero-outcome behavior are not universal."
        elif "net fulfilled units" in metric.lower():
            classification = "derived_under_contract_candidate"
            formula = "Candidate: qualifying paid/fulfilled units less the brief-defined canceled/returned units."
            formula_reason = "The brief supplies unit and adjustment intent; source-report additivity, duplicate handling and adjustment timing still need an approved rule."
        elif "net contribution" in metric.lower() or "net value" in metric.lower():
            classification = "unresolved"
            formula = "Unresolved: signed value basis, component inclusion, unit/order basis and adjustment rule are incomplete at campaign scope."
            formula_reason = "Request-specific financial terms may be dated and SKU-scoped; no universal campaign formula is supported."
        else:
            classification = "derived_under_contract_candidate"
            formula = "Candidate: count exact qualifying outcomes at the source-defined unique-entity grain."
            formula_reason = "The brief names a qualifying event, but report uniqueness, completeness and cross-delivery pooling are not universally defined."
        primary_classes[classification] += 1

        if metric.lower().startswith("cost per"):
            family = "cost_per_outcome"
        elif "net fulfilled units" in metric.lower():
            family = "net_fulfilled_units"
        elif "net contribution" in metric.lower() or "net value" in metric.lower():
            family = "net_contribution/value"
        else:
            family = "count"

        field_definition = (
            f"Catalog definition: {cell(campaign['measurement_definition'])}; "
            f"observed matching rows={len(matching_rows)}, rows with NULL definition={null_definitions}, "
            f"distinct non-NULL report definitions={cell(json.dumps(definitions, ensure_ascii=False))}. "
            f"Fields: delivery spend (where formula requires it), outcome report_id/event/stage/count/definition/reported_on/settles_on; "
            f"report ID examples={outcome_ids[:3]}."
        )
        aggregation = (
            f"Brief unit={cell(campaign['unit'])}; measurement window={cell(campaign['measurement_window'])}; "
            f"adjustments={cell(campaign['cancellations_returns'])}. Select exact event/stage/definition; "
            "dedupe at the request-defined person/order/unit key; align cohort/date/attribution; require "
            "known completion and settlement policy."
        )
        source_reason = (
            f"`dataset/campaign_briefs/{brief}`; campaign metric catalog; request and request-parameter "
            f"catalog; matching outcome rows. {formula_reason} **Safe to calculate now: No** — "
            "record-level definition, eligibility, source matching and temporal gates remain required."
        )
        lines.append(
            f"| {campaign_id} {brand} — {cell(metric)} | primary / {family} | `{cell(event_text)}` | "
            f"`{classification}` | {formula} | {field_definition} | {aggregation} | "
            f"{len(request_rows)} request rows (case ID examples={request_ids[:3]}); {source_reason} |"
        )

        default_objective = (
            "cost_per_outcome" if metric.lower().startswith("cost per") else
            "net_value" if ("net contribution" in metric.lower() or "net value" in metric.lower()) else
            None
        )
        for objective in json.loads(campaign["primary_objectives_json"]):
            if objective != default_objective and objective in {"net_value", "max_confirmed_outcomes"}:
                objective_variants.add((campaign_id, brand, objective, event_text))

    lines += [
        "",
        "### Request-specific objective variants",
        "",
        "These are separate request-level specs rather than replacements for the brief metric. The source fields are the same request-scoped structured fields; financial terms must be resolved for the exact case, product, date and offer.",
        "",
        "| Campaign | Objective | Event(s) | Role / family / class | Formula or missing components | Required sources / reason / safe calculation |",
        "|---|---|---|---|---|---|",
    ]
    variant_classes: defaultdict[str, int] = defaultdict(int)
    for campaign_id, brand, objective, events in sorted(objective_variants):
        family = "net contribution/value" if objective == "net_value" else "count"
        classification = "unresolved" if objective == "net_value" else "derived_under_contract_candidate"
        variant_classes[classification] += 1
        formula = (
            "Dated signed value per SKU/unit, included credits/returns/media/incentive costs and no-double-count rule are required."
            if objective == "net_value" else
            "Candidate: eligible final qualifying outcome count; define unique entity grain and exclude provisional/funnel rows."
        )
        lines.append(
            f"| {campaign_id} {brand} | `{objective}` | `{cell(events)}` | primary / {family} / `{classification}` | "
            f"{formula} | Request-specific `objective`, `success_event`, `as_of`, financial fields and question text; **safe now: No**. |"
        )

    lines += [
        "",
        "### Primary population counts",
        "",
        f"- Brief-level campaign metrics: **{len(campaigns)}** — "
        + ", ".join(f"`{key}` {value}" for key, value in sorted(primary_classes.items())) + ".",
        f"- Request-specific objective variants: **{len(objective_variants)}** — "
        + ", ".join(f"`{key}` {value}" for key, value in sorted(variant_classes.items())) + ".",
        "- Safe for immediate implementation: **0**. `source_explicit` records the formula core stated in the brief; it does not waive definition, source-grain, deduplication, eligibility, or temporal gates.",
        "",
        "## Secondary metrics: 33 distinct scored-request names",
        "",
        "The core table is driven by `marketing_requests.csv` and its 500 rows. The request-parameter catalog contains the same 500 request identities and structured fields; its question-text numeric flags remain broad search aids. The five `source_explicit` metrics below state an audited numerator and denominator in request text. The other 28 remain `unresolved`: a `_rate`/`_share` name and numeric database columns do not define the population. All 33 still require record-level evidence, measurement-window and settlement checks.",
        "",
        "| Secondary metric identity | Request campaign(s), count, case refs | Role / family / class | Required fields and observed source rows | Formula or missing components | Definition, aggregation, deduplication, window, settlement and reason | Safe now? |",
        "|---|---|---|---|---|---|---|",
    ]

    secondary_classes: defaultdict[str, int] = defaultdict(int)
    for metric in sorted(requests_by_secondary):
        rows = secondary_by_metric[metric]
        request_rows = requests_by_secondary[metric]
        case_ids = sorted(row["case_id"] for row in request_rows)
        campaign_ids = sorted({row["campaign_id"] for row in request_rows})
        null_numerator = sum(row[3] is None for row in rows)
        null_denominator = sum(row[4] is None for row in rows)
        null_settlement = sum(row[7] is None for row in rows)
        windows = sorted({row[5] for row in rows})
        if metric in explicit_semantics:
            classification = "source_explicit"
            formula = explicit_semantics[metric]
            source_cases = [
                row["case_id"] for row in request_rows
                if re.search(r"divide\s+audited", row["question"], re.IGNORECASE)
            ]
            formula += f" Explicit request formula appears in case(s) {', '.join(sorted(source_cases))}."
            reason = "Request text states the audited numerator and denominator; the report table has no definition field linking these semantics to each stored row."
        else:
            classification = "unresolved"
            formula = (
                "Unresolved: numerator event, denominator population, inclusion/exclusion rules and eligible cohort are not fully defined by the metric name or common request text."
            )
            reason = "No source-backed universal numerator/denominator definition was found in the request catalog or secondary-report schema."
            if metric == "live_mode_misrouting_rate":
                reason += " Some requests state a 100-checkout denominator and at most one misroute per unresolved checkout; the audit population and complete numerator rule remain case-specific."
        secondary_classes[classification] += 1
        row_summary = (
            f"`secondary_reports(report_id,delivery_id,metric,numerator,denominator,window_days,reported_on,settles_on)`; "
            f"{len(rows)} matching rows; NULL numerator={null_numerator}, NULL denominator={null_denominator}, "
            f"NULL settles_on={null_settlement}; observed window_days={cell(windows)}; "
            f"report ID examples={sorted(row[0] for row in rows)[:3]}."
        )
        semantics = (
            f"{reason} No `measurement_definition` column exists. Retain report IDs; do not sum across "
            "deliveries/reports until snapshot/additivity and deduplication are explicit. `window_days` has no "
            "anchor; use `settles_on` only when present and authoritative, and enforce `reported_on <= as_of`."
        )
        lines.append(
            f"| `{metric}` | {', '.join(campaign_ids)}; {len(request_rows)} requests; `{', '.join(case_ids)}` | "
            f"secondary_constraint / ratio / `{classification}` | {row_summary} | {formula} | {semantics} | **No** — "
            "even explicit request arithmetic is not connected to report rows by a stored measurement definition or proven settled population. |"
        )

    lines += [
        "",
        "### Secondary metric sufficiency summary",
        "",
        f"- Scored-request names reviewed: **{len(requests_by_secondary)}** — "
        + ", ".join(f"`{key}` {value}" for key, value in sorted(secondary_classes.items())) + ".",
        "- Explicit numerator/denominator semantics: **5** (`approved_poster_share_of_qr_entries`, `correct_practice_org_share_of_workflow_starts`, `first_attempt_assigned_test_link_share`, `intended_audience_share_of_delivered_guides`, `target_company_share_of_booked_demos`). These are source-explicit at request scope, not executable specifications.",
        "- Additional evidence needed: all five explicit metrics still need record-to-definition linkage, exact cohort coverage, report selection and temporal eligibility. For the remaining metrics, these formula semantics are unresolved as well.",
        "- NULL numerator rows are not zero. NULL denominators must remain distinct from a measured denominator of zero; no source metric is safe to calculate now.",
        "",
        "## Additional sample-only and report-only metrics",
        "",
        "The 37 sample requests contain 20 secondary names not present among the 33 scored-request names. These are listed separately so sample evidence does not silently expand the scored registry. Eight more names occur in the secondary database but in neither request set; they are `not_applicable` to the current request-scoped registry pending a source request.",
        "",
        "| Metric name | Campaign / case identity | Source population and count | Classification | Missing semantics / source note | Safe now? |",
        "|---|---|---|---|---|---|",
    ]
    sample_only = sorted(set(sample_by_secondary) - set(requests_by_secondary))
    report_only = sorted(set(secondary_by_metric) - set(requests_by_secondary) - set(sample_by_secondary))
    for metric in sample_only:
        sample_rows = sample_by_secondary[metric]
        report_rows = secondary_by_metric[metric]
        cases = ", ".join(sorted(row["case_id"] for row in sample_rows))
        campaign_ids = ", ".join(sorted({row["campaign_id"] for row in sample_rows}))
        lines.append(
            f"| `{metric}` | {campaign_ids}; cases `{cases}` | sample-only: {len(sample_rows)} requests / {len(report_rows)} report rows | `unresolved` | "
            "No scored-request definition; numerator/denominator semantics and report population require review. | No |"
        )
    for metric in report_only:
        report_rows = secondary_by_metric[metric]
        lines.append(
            f"| `{metric}` | no request identity | report-only: 0 requests / {len(report_rows)} report rows | `not_applicable` | "
            "No request references this name; do not promote from report-table presence alone. | No |"
        )

    lines += [
        "",
        "## Diagnostic-only and not-applicable source measures",
        "",
        "Clicks, impressions, interactions, video starts and segment playbacks are `diagnostic_only` unless a request selects them as an endpoint and a metric specification defines their population. A/B assignment fields are design metadata, not endpoint results. Financial terms and limits are request parameters, not campaign metrics. Family-specific fields that do not apply are `not_applicable`; do not fill them with fabricated values.",
        "",
        "## Source and readiness notes",
        "",
        f"- Campaign metric catalog: {len(campaigns)} campaigns. Request parameter catalog: {len(request_parameters)} rows; it carries structured request values and broad question-text candidate flags, not approved semantic extractions.",
        f"- Secondary database: {len(secondary_by_metric)} distinct names, covering the union of scored-request, sample-only and report-only names. The secondary schema has no measurement-definition field.",
        "- Outcome definitions in the matrix are observed source strings only. Conflicting, provisional, replacement or incomplete report definitions require the metric-specific report-selection contract before aggregation.",
        "- No candidate is safe to execute from this inventory alone. Historical delivery spend, request budget, scope cap and any future allocation remain separate quantities.",
    ]

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
