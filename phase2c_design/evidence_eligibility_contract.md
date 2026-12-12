# Evidence Eligibility Contract

Evidence properties are orthogonal and must be represented separately:

1. `available_by_as_of`: whether `reported_on <= request.as_of` (or equivalent source availability field).
2. `measurement_period_complete`: whether the event/cohort observation period ended by cutoff under a known start/end rule.
3. `settlement_required` and `settlement_state`: whether this metric requires settlement, and whether it is `complete`, `incomplete`, `unknown` or `not_applicable`. Use `not_applicable` only when the metric role does not require settlement; never use it to hide a missing settlement field for a settled outcome.
4. `measurement_definition_known`: whether the selected record has an applicable, understood definition.
5. `eligible_for_metric`: whether the record satisfies the selected MetricSpec's event, population, source, window and role restrictions.

Availability does not imply any of the other four properties.

## Table-specific policy

| Source | Event/observation fields | Availability / completion | Eligibility limits |
|---|---|---|---|
| `delivery_report.delivery_report` | `delivery_date`, dimensions, spend and delivery counts | Delivery after as_of excluded from historical evidence. It has no report settlement field. | Must join exact scope and ad; scope eligibility and cap are separate. Spend is historical, not new budget. |
| `outcome_reports.outcome_reports` | `event`, `stage`, nullable `count`, `measurement_definition`; event date/window not present | `reported_on` is treated as availability per challenge semantics; `settles_on` is authoritative field when present. NULL settlement => `settlement_unknown`, not confirmed. Measurement period can remain unknown even if settlement date exists unless metric definition clarifies. | Exact event + stage + definition and request success_event must agree. NULL definition or count can make a metric unresolved/unavailable. |
| `secondary_reports.secondary_reports` | metric, numerator, denominator, `window_days` | Same report availability and `settles_on` rule; `window_days` lacks anchor/start and cannot derive completion. | Exact metric/cohort and denominator meaning required. NULL numerator is missing; zero denominator undefined. |
| `ab_tests.ab_tests` | comparison/arm/delivery, assignment method, changed/held-fixed text, `reported_on` | Availability from reported_on only; no settlement or explicit endpoint completion field. Represent a design row as `available_by_as_of=true`, `settlement_required=false`, `settlement_state=not_applicable`; separately track whether the test/endpoint period is complete. Treat linked outcome endpoint status separately. | Arm assignment can support comparison design, but not a settled primary result by itself. Multiple arms per comparison allowed; test row is not outcome metric. |
| `video_segment_metrics.video_segment_metrics` | segment boundaries/counts, delivery_id, `reported_on` | Availability by reported_on only; no settlement field. For a defined segment-engagement diagnostic, settlement may be `not_applicable`, while period completion still needs its own known rule. If the row is offered as evidence for a settled primary outcome, represent settlement as unknown and block confirmed eligibility. | Can support a creative diagnostic when segment identity and observation period are adequate; link to delivery/ad and original segment. Segment engagement does not establish a settled qualifying outcome. |
| `ad_limits.ad_limits` | effective_on, reported_on, cap/remaining capacity | Both report and effective dates must apply; select no future-published or not-yet-effective records. `remaining_capacity` NULL is unknown. | Constraint evidence only; never outcome metric. |
| CSV requests / briefs | `as_of`, request terms, qualifying language | Request is the current decision instruction; brief is shared campaign context. Effective/published terms inside question text need explicit date resolution. | Do not treat incidental numbers as terms. Preserve exact source text and provenance. |

## Eligibility predicate

A record is metric-eligible only if all required checks are satisfied: correct request/campaign relationship; delivery date at/before cutoff; report availability at/before cutoff; exact metric identity; applicable scope/ad; known or explicitly permitted definition; matching cohort/window/attribution; settlement/completeness requirement met or metric permits partial status. Any unresolved required check blocks confirmed calculation and emits a reason.

Internal `settlement_unknown` remains distinct. Output JSON has no such literal status; serialization contract is defined in `metric_status_propagation_contract.md` and must preserve the caveat in explanation/evidence references.

## Normative precedence and legacy reconciliation

This contract is the normative downstream rule. Availability at as_of is necessary, never sufficient. Map Phase 2B status into eligibility dimensions rather than copying its enum blindly:

| Phase 2B record state | Downstream interpretation |
|---|---|
| outcome/secondary `confirmed` | Candidate for metric eligibility only after exact definition/cohort/window and settlement requirements validate |
| `pending` | `available_by_as_of=false`; excluded from as-of numeric values |
| `partial_window` | available, but measurement/settlement incomplete; only usable for a MetricSpec explicitly allowing a partial diagnostic |
| `settlement_unknown` | available, settlement unknown; not eligible for a confirmed settled outcome/constraint metric |
| `unavailable` | unavailable; preserve reason and raw value |
| A/B/video `confirmed` in Phase 2B | Legacy retrieval-layer label means reported by as_of only. Set `available_by_as_of=true`. For A/B design metadata, settlement is not required; for a permitted video diagnostic it may be not applicable. If either is used for a settled endpoint, settlement is unknown. Track measurement completion and metric eligibility separately. |

A/B design/assignment can support experiment metadata; endpoint status comes from linked outcome/secondary reports. For an endpoint metric, do not interpret the A/B row's Phase 2B `confirmed` as endpoint completion or settlement. Video segment rows may be eligible for an explicitly defined segment engagement diagnostic when its required period is complete; for that metric, settlement may be explicitly not applicable. If either source is used to claim a settled primary outcome, missing settlement evidence leaves settlement unknown and the record cannot support `confirmed`. Availability by `as_of` therefore remains independent of metric-specific settlement requirements.

`evidence_status_policy.md` is a non-normative historical summary. The source statuses and output mappings in `metric_status_propagation_contract.md` govern computed results and serialization. Preserve all individual evidence statuses and IDs; the metric summary follows that contract's precedence table.
