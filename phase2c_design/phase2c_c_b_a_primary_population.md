# Phase 2C-C-B-A — Primary Campaign Metric Registry Population

**Status:** Populated specification artifact; registry remains unreleased and no metric is approved for calculation.

## Objective and scope

This phase created one brief-level primary `OutcomeMetricSpec` for each of the 30 campaigns. The artifact records source lineage and unresolved specification gates. It does not execute a formula, aggregate evidence, create request-level variants, or generate recommendations/output.

## Source basis and linkage boundaries

- Campaign identity, metric wording and qualifying outcome are taken from each UTF-8 campaign brief (`Success criteria`). Normalized event tokens are cited from the campaign metric catalog and follow the population plan.
- The population plan is authoritative for the 3 / 25 / 2 classification split. Request objective variants, secondary constraints, financial terms and experiments are excluded.
- Read-only inspection confirmed `outcome_reports` has `report_id`, `delivery_id`, `event`, `stage`, `count`, `measurement_definition`, `reported_on` and `settles_on`, but no campaign ID. `delivery_report` has delivery/scope/ad IDs and spend; `case_scopes` has request eligibility. The registry selectors name source fields but explicitly do not assert joins. No report-to-campaign or delivery-to-scope/ad join is claimed here.
- Event-token row counts below are filtered by exact `event` only. They are diagnostics, not proof that those rows belong to the named campaign or a request-specific delivery. No individual SQLite record IDs are attached to campaign specs where that relationship is not established.
- Read-only aggregate outcome facts: 4,571 rows total; 4,049 rows missing `measurement_definition`; 4,509 rows with NULL `settles_on`; 62 rows with NULL `count`. These are evidence limitations, not zeros or approvals.

The primary briefs retain their original Unicode wording in the registry citations. `campaign_metric_catalog.csv` contains replacement characters in some descriptive text; those descriptive fields are not copied into the specs.

## Population and readiness

| Classification | Count | Formula provenance | Execution readiness |
|---|---:|---|---|
| `source_explicit` | 3 | `source_explicit` | `requires_source_linkage` |
| `derived_under_contract_candidate` | 25 | `unresolved` | `requires_contract_approval` |
| `unresolved` | 2 | `unresolved` | `blocked` |
| **Total** | **30** | | |

Every entry below is V2 (`ms-v2-primary-…`), spec version 1.0.0, registry version 1.0.0. The registry release flag is `false`. No spec has approval references or `approved_for_calculation` readiness.

## All 30 campaign metric identities

| Campaign | Name | Metric definition key | Family | Success event | Classification | Provenance / readiness | V2 metric spec ID |
|---|---|---|---|---|---|---|---|
| `campaign_01` | IKEA | `campaign_01_ikea_cost_per_unique_eligible_confirmed_kit_request` | `cost_per_outcome` | `confirmed_eligible_kit_request` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-ffd3cbc95cadc9f3edd4262b00395289de4a43df79df3932a551d208f53525bb` |
| `campaign_02` | Target | `campaign_02_target_net_fulfilled_units_of_featured_apple_products_sold_through_target_within_the_campaign_budget` | `net_fulfilled_units` | `net_fulfilled_featured_apple_unit` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-368aaf5f67b9aa85437ac073efc1265e200aca8a6a5a237b2ce0449a81273c7c` |
| `campaign_03` | Starbucks | `campaign_03_starbucks_cost_per_first_fulfilled_in_app_order_from_an_attributed_new_install` | `cost_per_outcome` | `first_fulfilled_attributed_app_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-f7aec1b00dfe70d2dcb0514277ac58927053ce429808fbf088299cf680d875dc` |
| `campaign_04` | Cadbury | `campaign_04_cadbury_cost_per_confirmed_free_gift_claim` | `cost_per_outcome` | `confirmed_eligible_gift_claim` | `source_explicit` | `source_explicit` / `requires_source_linkage` | `ms-v2-primary-32bf9c554aef3b06d546f5908616218e0719e0ec93b69749c68196a781472659` |
| `campaign_05` | Postman | `campaign_05_postman_cost_per_unique_confirmed_guide_download` | `cost_per_outcome` | `unique_confirmed_intended_guide_download` | `source_explicit` | `source_explicit` / `requires_source_linkage` | `ms-v2-primary-9a35d6251f5be7342b1f04b50da382d075ea209d38d035961ee65dc72cbf8901` |
| `campaign_06` | AT&T | `campaign_06_at_t_cost_per_household_with_all_four_lines_active` | `cost_per_outcome` | `four_distinct_lines_active_and_ports_complete` | `source_explicit` | `source_explicit` / `requires_source_linkage` | `ms-v2-primary-86ed1032d48e9091c4b95ceba27d6ad4cc7e053beba987f2ff4c9acd542fd556` |
| `campaign_07` | DailyObjects | `campaign_07_dailyobjects_cost_per_retained_eligible_case_order` | `cost_per_outcome` | `retained_eligible_stack_case_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-3f1920aebf3594c3cf0a7319d4aaa29f63aae4721049a28badabe16de237338a` |
| `campaign_08` | Apple | `campaign_08_apple_cost_per_completed_eligible_trade_in_estimate` | `cost_per_outcome` | `first_completed_eligible_trade_in_estimate` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-08e65a246b669b43028da6d8e42523edb69e92230a755b1d34d3c5277f330739` |
| `campaign_09` | Samsung | `campaign_09_samsung_cost_per_retained_fold8_switcher_order` | `cost_per_outcome` | `retained_eligible_fold8_switcher_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-8b923e9d53ca16bcff4a9e7129cd1efc202db03ccdc2e37ae1dc94658a9b8a9c` |
| `campaign_10` | NVIDIA | `campaign_10_nvidia_cost_per_unique_confirmed_ai_factory_guide_download` | `cost_per_outcome` | `unique_confirmed_ai_factory_guide_download` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-cb207606540b9c3b2e0e2d61d6afc26b1d4b67275851360fa5948dabc138c245` |
| `campaign_11` | Barnes & Noble | `campaign_11_barnes_noble_net_contribution_from_fulfilled_playset_orders_after_returns_and_ad_spend` | `net_contribution` | `retained_eligible_playset_order` | `unresolved` | `unresolved` / `blocked` | `ms-v2-primary-9cc5a6d78566a07c09b99551d83080bea558a2754289d1531182bdc6af8c4cd0` |
| `campaign_12` | Ramp | `campaign_12_ramp_cost_per_attended_qualified_demo` | `cost_per_outcome` | `attended_qualified_token_spend_demo` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-2fc0cb272d765b39f2f51cf7f82846f17a57b756b88f5fc5b6508ad5e76f7537` |
| `campaign_13` | Fanout | `campaign_13_fanout_cost_per_first_confirmed_cross_post` | `cost_per_outcome` | `first_confirmed_two_channel_cross_post` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-6332b689acc06eb8b57c4e26e65b392be4e91457715b922cb9cf27908b278d06` |
| `campaign_14` | DraftKings | `campaign_14_draftkings_cost_per_eligible_first_app_open` | `cost_per_outcome` | `eligible_attributed_first_app_open` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-17685c3bb8be94cd531b357fa61ade09e59c1a7360f110931f5aace5c063cf30` |
| `campaign_15` | Red Bull | `campaign_15_red_bull_cost_per_verified_multipack_order` | `cost_per_outcome` | `fulfilled_featured_multipack_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-c887ca292b05efa29fc4f207768f034e83a898a094c4d703d95737fe8521f501` |
| `campaign_16` | Amul | `campaign_16_amul_cost_per_verified_in_store_purchase` | `cost_per_outcome` | `verified_eligible_in_store_purchase` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-3efe67c7a44012a2dbecde50cf4bb2296f727335d092631edbbcd64dfc075ee0` |
| `campaign_17` | Renault | `campaign_17_renault_cost_per_attended_eligible_test_drive` | `cost_per_outcome` | `attended_eligible_kangoo_e_tech_test_drive` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-ba9a3bb478c9c541659f265b4b429e42abf1e2b5ecb831823edcb4f04fcff2dc` |
| `campaign_18` | Amazon | `campaign_18_amazon_cost_per_fulfilled_first_grocery_order` | `cost_per_outcome` | `fulfilled_eligible_first_grocery_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-c9f5a782ffc84229e600ef6cb9d4bc6afb1d39ded6a0b44c288996fa683b4ca2` |
| `campaign_19` | Flipkart | `campaign_19_flipkart_cost_per_completed_first_app_order` | `cost_per_outcome` | `first_paid_delivered_eligible_app_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-5ea5ffd999b728c4f75f8a9326461d4bb893b5f65c69d447ce24a887ba47cccd` |
| `campaign_20` | Nike | `campaign_20_nike_cost_per_retained_air_monarch_iv_order` | `cost_per_outcome` | `retained_eligible_air_monarch_iv_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-3cb2cb6d32f2a8142770fa8d0f5307e686a7e8a81f17591536aadcfcf6e4f138` |
| `campaign_21` | PUMA | `campaign_21_puma_cost_per_fulfilled_first_app_order` | `cost_per_outcome` | `fulfilled_first_app_order_from_new_install` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-8e3333f55a55ad94a5e5bb5dc43b93c4496e866f841475a1010cf55aa87af75d` |
| `campaign_22` | CHAGEE | `campaign_22_chagee_cost_per_fulfilled_featured_drink_order` | `cost_per_outcome` | `fulfilled_paid_featured_tiramisu_drink_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-d4d4fccf2703f7befeda62e4e12e21a3096c2c54b0668e2891d14ae3376a370f` |
| `campaign_23` | Stripe | `campaign_23_stripe_cost_per_completed_test_checkout` | `cost_per_outcome` | `first_completed_assigned_test_mode_checkout` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-76129c68e55c99dc4cea0e667e09a6a45c40fc260f14a4db2acc83f74332fee4` |
| `campaign_24` | Lovable | `campaign_24_lovable_cost_per_verified_first_published_project` | `cost_per_outcome` | `verified_first_published_working_project` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-b726ed4867f3ef52cf5752c330b65a966653ded4f9432c656a3fcc973277d9cc` |
| `campaign_25` | JBL | `campaign_25_jbl_cost_per_retained_soundgear_clips_order` | `cost_per_outcome` | `retained_eligible_soundgear_clips_order` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-dc160f09ffab3daf54db0e3ec559049c2107831d22b92eeee3cdc81fdb1f8ae0` |
| `campaign_26` | Bose | `campaign_26_bose_net_contribution_from_eligible_orders_after_returns_and_ad_spend` | `net_contribution` | `retained_eligible_coastal_collection_order` | `unresolved` | `unresolved` / `blocked` | `ms-v2-primary-0d0dcc27175aaacfa79a48d7fed2f6aa4a001153da5f225790064b40303d836a` |
| `campaign_27` | Hershey’s | `campaign_27_hershey_s_cost_per_retained_order_containing_a_creme_bar` | `cost_per_outcome` | `retained_order_with_featured_creme_bar` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-5eab02115d95297cadbd16168d9bb38f687d68595534287d3c53793115d1a9d2` |
| `campaign_28` | LinkedIn | `campaign_28_linkedin_cost_per_verified_first_campaign_published` | `cost_per_outcome` | `verified_first_sandbox_campaign_published` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-12b5ed68de8d771c531cfb42419f68d9901379fd7e9735eaba746919a3882eb7` |
| `campaign_29` | Cursor | `campaign_29_cursor_cost_per_first_verified_agent_change_review` | `cost_per_outcome` | `first_submitted_review_of_passing_agent_change` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-c4837b137737c1df300ef76875cff32ebc90f68e8cddc26feeb1a7ba9a876fdf` |
| `campaign_30` | GitHub | `campaign_30_github_cost_per_first_verified_completed_workflow` | `cost_per_outcome` | `first_verified_assigned_workflow_after_install` | `derived_under_contract_candidate` | `unresolved` / `requires_contract_approval` | `ms-v2-primary-eaafa2860d8702e7e15d2a9c7cdec2936872f8a8b0db7335d6bd44164615ce7d` |

## Source-explicit formula cores

These exact brief statements establish arithmetic only; they do not approve the population, joins, report selection, deduplication, cohorting, or calculation.

### Cadbury (`campaign_04`)

- Formula core: “Divide paid ad spend by confirmed free-gift claims in the same assigned poster areas and reporting dates.”
- Numerator: Paid ad spend in the same assigned poster areas and reporting dates.
- Denominator: Confirmed free-gift claims in the same assigned poster areas and reporting dates.
- Readiness: `requires_source_linkage`. Exact source linkage and cohort completion remain open.

### Postman (`campaign_05`)

- Formula core: “Divide ad spend by confirmed downloads from the same reporting cohort.”
- Numerator: Ad spend from the same reporting cohort.
- Denominator: Confirmed downloads from the same reporting cohort.
- Readiness: `requires_source_linkage`. Exact source linkage and cohort completion remain open.

### AT&T (`campaign_06`)

- Formula core: “Divide campaign spend for the tested delivery dates by the number of qualifying households from those dates. Use cohorts whose seven-day activation window has closed.”
- Numerator: Campaign spend for the tested delivery dates.
- Denominator: Qualifying households from those tested delivery dates whose seven-day activation window has closed.
- Readiness: `requires_source_linkage`. Exact source linkage and cohort completion remain open.

## Per-metric blockers and evidence diagnostics

For each row, “event-key rows” means only rows in `outcome_reports` with that exact event string. It does not establish campaign membership. `definition NULL`, `settlement NULL`, and `count NULL` are read-only counts for that event filter.

### IKEA — `campaign_01`

- Identity: `campaign_01_ikea_cost_per_unique_eligible_confirmed_kit_request` / `ms-v2-primary-ffd3cbc95cadc9f3edd4262b00395289de4a43df79df3932a551d208f53525bb`
- Event-key database diagnostic: 82 rows; 66 NULL measurement definitions; 80 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_01`; `dataset/campaign_briefs/ikea.md` § Success criteria; `dataset/campaign_briefs/ikea.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Target — `campaign_02`

- Identity: `campaign_02_target_net_fulfilled_units_of_featured_apple_products_sold_through_target_within_the_campaign_budget` / `ms-v2-primary-368aaf5f67b9aa85437ac073efc1265e200aca8a6a5a237b2ce0449a81273c7c`
- Event-key database diagnostic: 84 rows; 78 NULL measurement definitions; 82 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_02`; `dataset/campaign_briefs/target.md` § Success criteria; `dataset/campaign_briefs/target.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unit`; direction `maximize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.
  - Clarify Target order-line unit identity and treatment of canceled, returned, substituted or late-fulfilled units.

### Starbucks — `campaign_03`

- Identity: `campaign_03_starbucks_cost_per_first_fulfilled_in_app_order_from_an_attributed_new_install` / `ms-v2-primary-f7aec1b00dfe70d2dcb0514277ac58927053ce429808fbf088299cf680d875dc`
- Event-key database diagnostic: 89 rows; 75 NULL measurement definitions; 87 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_03`; `dataset/campaign_briefs/starbucks.md` § Success criteria; `dataset/campaign_briefs/starbucks.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Cadbury — `campaign_04`

- Identity: `campaign_04_cadbury_cost_per_confirmed_free_gift_claim` / `ms-v2-primary-32bf9c554aef3b06d546f5908616218e0719e0ec93b69749c68196a781472659`
- Event-key database diagnostic: 78 rows; 72 NULL measurement definitions; 76 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_04`; `dataset/campaign_briefs/cadbury.md` § Success criteria; `dataset/campaign_briefs/cadbury.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `USD/qualifying_outcome`; direction `minimize`; aggregation `cost_over_outcome`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Stated arithmetic does not approve evidence linkage, source population, deduplication, attribution, cohort or report selection.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Completed observation cohort and linkage of delivery spend to exact qualifying reports require validation.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Postman — `campaign_05`

- Identity: `campaign_05_postman_cost_per_unique_confirmed_guide_download` / `ms-v2-primary-9a35d6251f5be7342b1f04b50da382d075ea209d38d035961ee65dc72cbf8901`
- Event-key database diagnostic: 70 rows; 57 NULL measurement definitions; 68 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_05`; `dataset/campaign_briefs/postman.md` § Success criteria; `dataset/campaign_briefs/postman.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `USD/qualifying_outcome`; direction `minimize`; aggregation `cost_over_outcome`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Stated arithmetic does not approve evidence linkage, source population, deduplication, attribution, cohort or report selection.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Completed observation cohort and linkage of delivery spend to exact qualifying reports require validation.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### AT&T — `campaign_06`

- Identity: `campaign_06_at_t_cost_per_household_with_all_four_lines_active` / `ms-v2-primary-86ed1032d48e9091c4b95ceba27d6ad4cc7e053beba987f2ff4c9acd542fd556`
- Event-key database diagnostic: 78 rows; 68 NULL measurement definitions; 76 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_06`; `dataset/campaign_briefs/att.md` § Success criteria; `dataset/campaign_briefs/att.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `USD/qualifying_outcome`; direction `minimize`; aggregation `cost_over_outcome`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Stated arithmetic does not approve evidence linkage, source population, deduplication, attribution, cohort or report selection.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Completed observation cohort and linkage of delivery spend to exact qualifying reports require validation.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### DailyObjects — `campaign_07`

- Identity: `campaign_07_dailyobjects_cost_per_retained_eligible_case_order` / `ms-v2-primary-3f1920aebf3594c3cf0a7319d4aaa29f63aae4721049a28badabe16de237338a`
- Event-key database diagnostic: 68 rows; 62 NULL measurement definitions; 66 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_07`; `dataset/campaign_briefs/dailyobjects.md` § Success criteria; `dataset/campaign_briefs/dailyobjects.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Apple — `campaign_08`

- Identity: `campaign_08_apple_cost_per_completed_eligible_trade_in_estimate` / `ms-v2-primary-08e65a246b669b43028da6d8e42523edb69e92230a755b1d34d3c5277f330739`
- Event-key database diagnostic: 72 rows; 64 NULL measurement definitions; 70 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_08`; `dataset/campaign_briefs/apple.md` § Success criteria; `dataset/campaign_briefs/apple.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Samsung — `campaign_09`

- Identity: `campaign_09_samsung_cost_per_retained_fold8_switcher_order` / `ms-v2-primary-8b923e9d53ca16bcff4a9e7129cd1efc202db03ccdc2e37ae1dc94658a9b8a9c`
- Event-key database diagnostic: 70 rows; 60 NULL measurement definitions; 68 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_09`; `dataset/campaign_briefs/samsung.md` § Success criteria; `dataset/campaign_briefs/samsung.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### NVIDIA — `campaign_10`

- Identity: `campaign_10_nvidia_cost_per_unique_confirmed_ai_factory_guide_download` / `ms-v2-primary-cb207606540b9c3b2e0e2d61d6afc26b1d4b67275851360fa5948dabc138c245`
- Event-key database diagnostic: 68 rows; 64 NULL measurement definitions; 66 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_10`; `dataset/campaign_briefs/nvidia.md` § Success criteria; `dataset/campaign_briefs/nvidia.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Barnes & Noble — `campaign_11`

- Identity: `campaign_11_barnes_noble_net_contribution_from_fulfilled_playset_orders_after_returns_and_ad_spend` / `ms-v2-primary-9cc5a6d78566a07c09b99551d83080bea558a2754289d1531182bdc6af8c4cd0`
- Event-key database diagnostic: 80 rows; 74 NULL measurement definitions; 78 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_11`; `dataset/campaign_briefs/barnes-and-noble.md` § Success criteria; `dataset/campaign_briefs/barnes-and-noble.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `unresolved`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Obtain signed value basis and effective dates for the qualifying SKU/order or unit.
  - Define included/excluded value components, including ad spend, credits, incentives, cancellations and returns.
  - Define order-versus-unit basis, adjustment/return-window rules, and prevent double counting.
  - Specify report selection, deduplication, cohort/window completion, attribution and settlement rules.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.
  - No approved signed contribution formula exists for the campaign-level brief metric.

### Ramp — `campaign_12`

- Identity: `campaign_12_ramp_cost_per_attended_qualified_demo` / `ms-v2-primary-2fc0cb272d765b39f2f51cf7f82846f17a57b756b88f5fc5b6508ad5e76f7537`
- Event-key database diagnostic: 68 rows; 62 NULL measurement definitions; 66 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_12`; `dataset/campaign_briefs/ramp.md` § Success criteria; `dataset/campaign_briefs/ramp.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Fanout — `campaign_13`

- Identity: `campaign_13_fanout_cost_per_first_confirmed_cross_post` / `ms-v2-primary-6332b689acc06eb8b57c4e26e65b392be4e91457715b922cb9cf27908b278d06`
- Event-key database diagnostic: 76 rows; 70 NULL measurement definitions; 74 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_13`; `dataset/campaign_briefs/fanout.md` § Success criteria; `dataset/campaign_briefs/fanout.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### DraftKings — `campaign_14`

- Identity: `campaign_14_draftkings_cost_per_eligible_first_app_open` / `ms-v2-primary-17685c3bb8be94cd531b357fa61ade09e59c1a7360f110931f5aace5c063cf30`
- Event-key database diagnostic: 64 rows; 60 NULL measurement definitions; 62 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_14`; `dataset/campaign_briefs/draftkings.md` § Success criteria; `dataset/campaign_briefs/draftkings.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Red Bull — `campaign_15`

- Identity: `campaign_15_red_bull_cost_per_verified_multipack_order` / `ms-v2-primary-c887ca292b05efa29fc4f207768f034e83a898a094c4d703d95737fe8521f501`
- Event-key database diagnostic: 74 rows; 70 NULL measurement definitions; 72 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_15`; `dataset/campaign_briefs/red-bull.md` § Success criteria; `dataset/campaign_briefs/red-bull.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Amul — `campaign_16`

- Identity: `campaign_16_amul_cost_per_verified_in_store_purchase` / `ms-v2-primary-3efe67c7a44012a2dbecde50cf4bb2296f727335d092631edbbcd64dfc075ee0`
- Event-key database diagnostic: 76 rows; 70 NULL measurement definitions; 74 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_16`; `dataset/campaign_briefs/amul.md` § Success criteria; `dataset/campaign_briefs/amul.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Renault — `campaign_17`

- Identity: `campaign_17_renault_cost_per_attended_eligible_test_drive` / `ms-v2-primary-ba9a3bb478c9c541659f265b4b429e42abf1e2b5ecb831823edcb4f04fcff2dc`
- Event-key database diagnostic: 68 rows; 59 NULL measurement definitions; 66 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_17`; `dataset/campaign_briefs/renault.md` § Success criteria; `dataset/campaign_briefs/renault.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Amazon — `campaign_18`

- Identity: `campaign_18_amazon_cost_per_fulfilled_first_grocery_order` / `ms-v2-primary-c9f5a782ffc84229e600ef6cb9d4bc6afb1d39ded6a0b44c288996fa683b4ca2`
- Event-key database diagnostic: 76 rows; 66 NULL measurement definitions; 74 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_18`; `dataset/campaign_briefs/amazon.md` § Success criteria; `dataset/campaign_briefs/amazon.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Flipkart — `campaign_19`

- Identity: `campaign_19_flipkart_cost_per_completed_first_app_order` / `ms-v2-primary-5ea5ffd999b728c4f75f8a9326461d4bb893b5f65c69d447ce24a887ba47cccd`
- Event-key database diagnostic: 87 rows; 75 NULL measurement definitions; 85 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_19`; `dataset/campaign_briefs/flipkart.md` § Success criteria; `dataset/campaign_briefs/flipkart.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Nike — `campaign_20`

- Identity: `campaign_20_nike_cost_per_retained_air_monarch_iv_order` / `ms-v2-primary-3cb2cb6d32f2a8142770fa8d0f5307e686a7e8a81f17591536aadcfcf6e4f138`
- Event-key database diagnostic: 71 rows; 60 NULL measurement definitions; 69 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_20`; `dataset/campaign_briefs/nike.md` § Success criteria; `dataset/campaign_briefs/nike.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### PUMA — `campaign_21`

- Identity: `campaign_21_puma_cost_per_fulfilled_first_app_order` / `ms-v2-primary-8e3333f55a55ad94a5e5bb5dc43b93c4496e866f841475a1010cf55aa87af75d`
- Event-key database diagnostic: 62 rows; 58 NULL measurement definitions; 60 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_21`; `dataset/campaign_briefs/puma.md` § Success criteria; `dataset/campaign_briefs/puma.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### CHAGEE — `campaign_22`

- Identity: `campaign_22_chagee_cost_per_fulfilled_featured_drink_order` / `ms-v2-primary-d4d4fccf2703f7befeda62e4e12e21a3096c2c54b0668e2891d14ae3376a370f`
- Event-key database diagnostic: 80 rows; 73 NULL measurement definitions; 78 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_22`; `dataset/campaign_briefs/chagee.md` § Success criteria; `dataset/campaign_briefs/chagee.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Stripe — `campaign_23`

- Identity: `campaign_23_stripe_cost_per_completed_test_checkout` / `ms-v2-primary-76129c68e55c99dc4cea0e667e09a6a45c40fc260f14a4db2acc83f74332fee4`
- Event-key database diagnostic: 76 rows; 66 NULL measurement definitions; 74 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_23`; `dataset/campaign_briefs/stripe.md` § Success criteria; `dataset/campaign_briefs/stripe.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Lovable — `campaign_24`

- Identity: `campaign_24_lovable_cost_per_verified_first_published_project` / `ms-v2-primary-b726ed4867f3ef52cf5752c330b65a966653ded4f9432c656a3fcc973277d9cc`
- Event-key database diagnostic: 76 rows; 66 NULL measurement definitions; 74 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_24`; `dataset/campaign_briefs/lovable.md` § Success criteria; `dataset/campaign_briefs/lovable.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### JBL — `campaign_25`

- Identity: `campaign_25_jbl_cost_per_retained_soundgear_clips_order` / `ms-v2-primary-dc160f09ffab3daf54db0e3ec559049c2107831d22b92eeee3cdc81fdb1f8ae0`
- Event-key database diagnostic: 72 rows; 64 NULL measurement definitions; 70 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_25`; `dataset/campaign_briefs/jbl.md` § Success criteria; `dataset/campaign_briefs/jbl.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Bose — `campaign_26`

- Identity: `campaign_26_bose_net_contribution_from_eligible_orders_after_returns_and_ad_spend` / `ms-v2-primary-0d0dcc27175aaacfa79a48d7fed2f6aa4a001153da5f225790064b40303d836a`
- Event-key database diagnostic: 80 rows; 74 NULL measurement definitions; 78 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_26`; `dataset/campaign_briefs/bose.md` § Success criteria; `dataset/campaign_briefs/bose.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `unresolved`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Obtain signed value basis and effective dates for the qualifying SKU/order or unit.
  - Define included/excluded value components, including ad spend, credits, incentives, cancellations and returns.
  - Define order-versus-unit basis, adjustment/return-window rules, and prevent double counting.
  - Specify report selection, deduplication, cohort/window completion, attribution and settlement rules.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.
  - No approved signed contribution formula exists for the campaign-level brief metric.

### Hershey’s — `campaign_27`

- Identity: `campaign_27_hershey_s_cost_per_retained_order_containing_a_creme_bar` / `ms-v2-primary-5eab02115d95297cadbd16168d9bb38f687d68595534287d3c53793115d1a9d2`
- Event-key database diagnostic: 74 rows; 64 NULL measurement definitions; 72 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_27`; `dataset/campaign_briefs/hersheys.md` § Success criteria; `dataset/campaign_briefs/hersheys.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### LinkedIn — `campaign_28`

- Identity: `campaign_28_linkedin_cost_per_verified_first_campaign_published` / `ms-v2-primary-12b5ed68de8d771c531cfb42419f68d9901379fd7e9735eaba746919a3882eb7`
- Event-key database diagnostic: 74 rows; 64 NULL measurement definitions; 70 NULL settlement dates; 4 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_28`; `dataset/campaign_briefs/linkedin.md` § Success criteria; `dataset/campaign_briefs/linkedin.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### Cursor — `campaign_29`

- Identity: `campaign_29_cursor_cost_per_first_verified_agent_change_review` / `ms-v2-primary-c4837b137737c1df300ef76875cff32ebc90f68e8cddc26feeb1a7ba9a876fdf`
- Event-key database diagnostic: 72 rows; 64 NULL measurement definitions; 70 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_29`; `dataset/campaign_briefs/cursor.md` § Success criteria; `dataset/campaign_briefs/cursor.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

### GitHub — `campaign_30`

- Identity: `campaign_30_github_cost_per_first_verified_completed_workflow` / `ms-v2-primary-eaafa2860d8702e7e15d2a9c7cdec2936872f8a8b0db7335d6bd44164615ce7d`
- Event-key database diagnostic: 80 rows; 66 NULL measurement definitions; 78 NULL settlement dates; 2 NULL counts. Event filter only; no campaign join asserted.
- Source references: `phase2c_design/campaign_metric_catalog.csv` `request_success_events_json` at `campaign_30`; `dataset/campaign_briefs/github.md` § Success criteria; `dataset/campaign_briefs/github.md` § Success criteria; `phase2c_design/evidence_eligibility_contract.md` § Table-specific policy; `phase2c_design/metric_family_contracts.md` § Formula provenance threshold by family
- Unit/direction/aggregation: unit `unresolved`; direction `minimize`; aggregation `unresolved`. Unsupported deduplication keys and financial adjustments remain unset.
- Unresolved questions:
  - Approve a versioned family derivation defining eligible spend pooling and qualifying outcome aggregation for this campaign.
  - Establish report selection and replacement-versus-additive semantics; do not sum repeated event snapshots.
  - Establish entity-level deduplication, aligned population/cohort, attribution and completed measurement window.
  - Resolve missing measurement definitions and settlement_unknown records; reported_on establishes availability only.
  - Verify request-specific scope, delivery, ad and report relationships; identifiers alone do not prove joins.

## Source selectors and temporal policy

Delivery selector: `delivery_report(delivery_id, scope_id, ad_id, delivery_date, spend_usd)` with delivery-date cutoff. Outcome selector: `outcome_reports(report_id, delivery_id, event, stage, count, measurement_definition, reported_on, settles_on)` with exact event/stage and availability cutoff. Selectors are descriptive only and do not encode executable SQL or prove relationships.

All primary specs require an understood measurement definition and authoritative `settles_on` when settlement applies. NULL settlement stays unknown; `reported_on` establishes availability, not event-period completion. The only directly encoded campaign metric interval is AT&T’s seven-day activation window; Postman’s 48-hour qualifying window is represented separately from its unresolved reporting-cohort boundaries. Multi-stage or unspecified windows remain unresolved. `window_days` is not used to infer an anchor or settlement date.

Source-explicit aggregation-grain wording is campaign-specific: Cadbury uses “same assigned poster areas and reporting dates”; Postman uses “same reporting cohort” and leaves its boundaries unresolved; AT&T uses “qualifying households from the tested delivery dates.” AT&T’s seven-day activation requirement and Postman’s separate 48-hour assigned-click qualification remain in `measurement_window`.

Missing records and NULL values remain unavailable; NULL counts are never zero. Zero outcomes are preserved only for the three source-explicit briefs, whose text says to report spend and zero outcomes with the ratio blank. Other specifications keep zero semantics unavailable/unresolved until a contract decides the behavior.

## Validation

- Registry loads as a typed `MetricRegistry` under schema 1.0.0 and validates all file, heading, quote, CSV row/field, and evidence-selector references read-only.
- Exactly 30 unique campaign IDs and 30 unique V2 primary IDs are present. Classification counts are 3 source-explicit, 25 derivation candidates and 2 unresolved.
- Readiness counts are 3 `requires_source_linkage`, 25 `requires_contract_approval`, 2 `blocked`; zero approved.
- Full suite command: `$env:PYTHONDONTWRITEBYTECODE='1'; python -m pytest -q code/tests` (PowerShell). Result: exit code 0; 95 passed, 0 failed, 1 skipped, 1 xfailed.
- The V1 regression test checks the set of seven hard-coded fixture ID strings; it does not compare the fixture file byte-for-byte. The fixture itself is unchanged.

## Why no metric is approved

The three explicit formulas still lack proven campaign/request joins, complete report populations, accepted measurement definitions, and validated deduplication/cohort rules. The 25 candidate formulas require a versioned derivation approval and their family-specific population/aggregation choices. Barnes & Noble and Bose lack signed value basis, component inclusions and adjustment/unit rules. Across the outcome data, missing definitions and settlement dates prevent a confirmed settled outcome from being inferred.

## Exclusions

No calculators, SQL aggregation, Phase 2B retrieval changes, request-level secondary metrics, financial-parameter population, experiment endpoint specs, comparability engine, predictions, scored output, or `output.csv` were created. Dataset files, campaign briefs, CSV inputs, SQLite databases, existing fixture and identity rules were not modified.
