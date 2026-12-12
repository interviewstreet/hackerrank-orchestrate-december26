# Phase 2C-C-B-A — Independent Primary Metric Registry Audit

**Executive verdict: PASS WITH LIMITATIONS**

The registry passes completeness, identity, schema, source-resolution, classification and no-calculation checks. The three source-explicit metrics remain gated on source linkage; all 25 candidates remain unapproved; Barnes & Noble and Bose remain blocked. No incorrect campaign IDs, duplicate specs, invalid V2 IDs, fabricated joins or dataset changes were found. Two low-severity reporting/metadata precision issues are recorded below.

**Remediation note (Phase 2C-C-B-A1):** F-01 and F-02 below describe the original audited state. Both were addressed in the A1 corrective branch; see `phase2c_c_b_a1_audit_remediation_report.md` for the before/after values and regression results.

## Repository and commit baseline

- Audit branch: `audit/phase2c-c-b-a-primary-registry`
- Audited population commit / audit-branch baseline: `b3c2a1f209a9af33f8bd9811d901403ef776b844`
- Expected population-commit parent: `918962e0a6ad7134964772d49f9f3e92a1014087`
- Population commit parent verified as the expected Identity V2 implementation commit.
- Pre-existing worktree change: `M log.txt`; preserved without staging or editing.
- The complete population diff against the expected parent contains only three added files: the registry JSON, population test, and population report. No implementation, fixture, Phase 2B, dataset, database, brief, or output file appears in that diff.

## Scope and methodology

Audited the three population deliverables; loaded the JSON through `MetricRegistry` with default source validation; independently recomputed each primary V2 ID using the V2 primary identity fields and canonical UTF-8 JSON/SHA-256 serialization; compared campaign IDs, families and classifications with the population plan and catalog; inspected the three source briefs and their exact quoted passages; validated CSV references, SQLite selectors and schemas read-only; inspected the existing V1 fixture and test assertions; reviewed the complete population diff against its parent; and ran the full test suite.

No source code, registry content, prior tests, fixtures, datasets, SQLite databases, campaign briefs, or output files were changed during this audit. No GitHub CI status was queried or claimed.

## Registry completeness and identity

- Registry JSON validates with schema version `1.0.0`, registry version `1.0.0`, and `released=false`.
- Specifications: 30; all have role `primary`; all 30 catalog campaign IDs appear exactly once; no missing or extra campaigns.
- All 30 metric IDs use `ms-v2-primary-…`; independent identity recomputation produced zero mismatches. No duplicate metric IDs or definition keys were found.
- Families and classifications match the population plan after normalizing its `net_contribution/value` label to the schema enum `net_contribution`.
- Expected and observed classification counts: `source_explicit` 3, `derived_under_contract_candidate` 25, `unresolved` 2.
- Readiness counts: `requires_source_linkage` 3, `requires_contract_approval` 25, `blocked` 2; approved for calculation: 0.
- Objective/family mapping is consistent with the campaign catalog: cost-per-outcome campaigns use `cost_per_outcome`; Target uses `net_fulfilled_units` with the catalog’s `max_confirmed_outcomes` objective; Barnes & Noble and Bose use `net_contribution` / `net_value` but leave direction unresolved.

### All 25 derived candidates

Each row matches the population plan classification. All have unresolved formula provenance, null formula expression/reference, no approval reference, and `requires_contract_approval`. Their metric family and cited success-event/brief distinguish the campaign; the reusable blocker set requires approved spend/outcome population, snapshot selection, deduplication, cohort/window, definition, settlement and source-link decisions. None is calculation-ready.

| Campaign | Campaign name | Metric family | Metric spec ID | Audit result |
|---|---|---|---|---|
| `campaign_01` | IKEA | `cost_per_outcome` | `ms-v2-primary-ffd3cbc95cadc9f3edd4262b00395289de4a43df79df3932a551d208f53525bb` | Matches plan; formula unresolved; approval required. |
| `campaign_02` | Target | `net_fulfilled_units` | `ms-v2-primary-368aaf5f67b9aa85437ac073efc1265e200aca8a6a5a237b2ce0449a81273c7c` | Matches plan; formula unresolved; approval required. |
| `campaign_03` | Starbucks | `cost_per_outcome` | `ms-v2-primary-f7aec1b00dfe70d2dcb0514277ac58927053ce429808fbf088299cf680d875dc` | Matches plan; formula unresolved; approval required. |
| `campaign_07` | DailyObjects | `cost_per_outcome` | `ms-v2-primary-3f1920aebf3594c3cf0a7319d4aaa29f63aae4721049a28badabe16de237338a` | Matches plan; formula unresolved; approval required. |
| `campaign_08` | Apple | `cost_per_outcome` | `ms-v2-primary-08e65a246b669b43028da6d8e42523edb69e92230a755b1d34d3c5277f330739` | Matches plan; formula unresolved; approval required. |
| `campaign_09` | Samsung | `cost_per_outcome` | `ms-v2-primary-8b923e9d53ca16bcff4a9e7129cd1efc202db03ccdc2e37ae1dc94658a9b8a9c` | Matches plan; formula unresolved; approval required. |
| `campaign_10` | NVIDIA | `cost_per_outcome` | `ms-v2-primary-cb207606540b9c3b2e0e2d61d6afc26b1d4b67275851360fa5948dabc138c245` | Matches plan; formula unresolved; approval required. |
| `campaign_12` | Ramp | `cost_per_outcome` | `ms-v2-primary-2fc0cb272d765b39f2f51cf7f82846f17a57b756b88f5fc5b6508ad5e76f7537` | Matches plan; formula unresolved; approval required. |
| `campaign_13` | Fanout | `cost_per_outcome` | `ms-v2-primary-6332b689acc06eb8b57c4e26e65b392be4e91457715b922cb9cf27908b278d06` | Matches plan; formula unresolved; approval required. |
| `campaign_14` | DraftKings | `cost_per_outcome` | `ms-v2-primary-17685c3bb8be94cd531b357fa61ade09e59c1a7360f110931f5aace5c063cf30` | Matches plan; formula unresolved; approval required. |
| `campaign_15` | Red Bull | `cost_per_outcome` | `ms-v2-primary-c887ca292b05efa29fc4f207768f034e83a898a094c4d703d95737fe8521f501` | Matches plan; formula unresolved; approval required. |
| `campaign_16` | Amul | `cost_per_outcome` | `ms-v2-primary-3efe67c7a44012a2dbecde50cf4bb2296f727335d092631edbbcd64dfc075ee0` | Matches plan; formula unresolved; approval required. |
| `campaign_17` | Renault | `cost_per_outcome` | `ms-v2-primary-ba9a3bb478c9c541659f265b4b429e42abf1e2b5ecb831823edcb4f04fcff2dc` | Matches plan; formula unresolved; approval required. |
| `campaign_18` | Amazon | `cost_per_outcome` | `ms-v2-primary-c9f5a782ffc84229e600ef6cb9d4bc6afb1d39ded6a0b44c288996fa683b4ca2` | Matches plan; formula unresolved; approval required. |
| `campaign_19` | Flipkart | `cost_per_outcome` | `ms-v2-primary-5ea5ffd999b728c4f75f8a9326461d4bb893b5f65c69d447ce24a887ba47cccd` | Matches plan; formula unresolved; approval required. |
| `campaign_20` | Nike | `cost_per_outcome` | `ms-v2-primary-3cb2cb6d32f2a8142770fa8d0f5307e686a7e8a81f17591536aadcfcf6e4f138` | Matches plan; formula unresolved; approval required. |
| `campaign_21` | PUMA | `cost_per_outcome` | `ms-v2-primary-8e3333f55a55ad94a5e5bb5dc43b93c4496e866f841475a1010cf55aa87af75d` | Matches plan; formula unresolved; approval required. |
| `campaign_22` | CHAGEE | `cost_per_outcome` | `ms-v2-primary-d4d4fccf2703f7befeda62e4e12e21a3096c2c54b0668e2891d14ae3376a370f` | Matches plan; formula unresolved; approval required. |
| `campaign_23` | Stripe | `cost_per_outcome` | `ms-v2-primary-76129c68e55c99dc4cea0e667e09a6a45c40fc260f14a4db2acc83f74332fee4` | Matches plan; formula unresolved; approval required. |
| `campaign_24` | Lovable | `cost_per_outcome` | `ms-v2-primary-b726ed4867f3ef52cf5752c330b65a966653ded4f9432c656a3fcc973277d9cc` | Matches plan; formula unresolved; approval required. |
| `campaign_25` | JBL | `cost_per_outcome` | `ms-v2-primary-dc160f09ffab3daf54db0e3ec559049c2107831d22b92eeee3cdc81fdb1f8ae0` | Matches plan; formula unresolved; approval required. |
| `campaign_27` | Hershey’s | `cost_per_outcome` | `ms-v2-primary-5eab02115d95297cadbd16168d9bb38f687d68595534287d3c53793115d1a9d2` | Matches plan; formula unresolved; approval required. |
| `campaign_28` | LinkedIn | `cost_per_outcome` | `ms-v2-primary-12b5ed68de8d771c531cfb42419f68d9901379fd7e9735eaba746919a3882eb7` | Matches plan; formula unresolved; approval required. |
| `campaign_29` | Cursor | `cost_per_outcome` | `ms-v2-primary-c4837b137737c1df300ef76875cff32ebc90f68e8cddc26feeb1a7ba9a876fdf` | Matches plan; formula unresolved; approval required. |
| `campaign_30` | GitHub | `cost_per_outcome` | `ms-v2-primary-eaafa2860d8702e7e15d2a9c7cdec2936872f8a8b0db7335d6bd44164615ce7d` | Matches plan; formula unresolved; approval required. |

No candidate classification was found to be unsupported by the authoritative population-plan matrix. Target’s distinct net-unit family is retained and its cancellation/return and order-line questions remain explicit.

## Three source-explicit metrics

For each, the stored brief quote was checked against the exact `Success criteria` source text, and source validation succeeded. Formula expressions copy the brief’s formula sentence(s); numerator/denominator preserve the stated cohort. Zero outcomes are preserved while a zero cost denominator produces an unavailable/blank ratio. All remain `requires_source_linkage`, not executable.

Exact brief passages checked:

- **Cadbury:** “Cost per confirmed free-gift claim. Divide paid ad spend by confirmed free-gift claims in the same assigned poster areas and reporting dates. When a group has zero confirmed claims, report its spend and zero claims and leave the ratio blank.”
- **Postman:** “Cost per unique confirmed guide download. Divide ad spend by confirmed downloads from the same reporting cohort. If the cohort has zero confirmed downloads, report its spend and zero downloads and leave the ratio blank.”
- **AT&T:** “Cost per household with all four lines active. Divide campaign spend for the tested delivery dates by the number of qualifying households from those dates. Use cohorts whose seven-day activation window has closed. For zero qualifying households, report spend and zero outcomes and leave the ratio blank.”

| Campaign | Metric spec ID | Formula expression | Numerator | Denominator | Zero handling |
|---|---|---|---|---|---|
| `campaign_04` | `ms-v2-primary-32bf9c554aef3b06d546f5908616218e0719e0ec93b69749c68196a781472659` | Divide paid ad spend by confirmed free-gift claims in the same assigned poster areas and reporting dates. | Paid ad spend in the same assigned poster areas and reporting dates. | Confirmed free-gift claims in the same assigned poster areas and reporting dates. | zero outcomes `preserve`; zero denominator `unavailable` |
| `campaign_05` | `ms-v2-primary-9a35d6251f5be7342b1f04b50da382d075ea209d38d035961ee65dc72cbf8901` | Divide ad spend by confirmed downloads from the same reporting cohort. | Ad spend from the same reporting cohort. | Confirmed downloads from the same reporting cohort. | zero outcomes `preserve`; zero denominator `unavailable` |
| `campaign_06` | `ms-v2-primary-86ed1032d48e9091c4b95ceba27d6ad4cc7e053beba987f2ff4c9acd542fd556` | Divide campaign spend for the tested delivery dates by the number of qualifying households from those dates. Use cohorts whose seven-day activation window has closed. | Campaign spend for the tested delivery dates. | Qualifying households from those tested delivery dates whose seven-day activation window has closed. | zero outcomes `preserve`; zero denominator `unavailable` |

- **Cadbury (`campaign_04`):** the brief says paid ad spend divided by confirmed free-gift claims in the same assigned poster areas and reporting dates; for zero claims, report spend and zero claims and leave the ratio blank. Stored numerator and denominator retain those areas/dates; no unstated attribution model or window was added.
- **Postman (`campaign_05`):** the brief says ad spend divided by confirmed downloads from the same reporting cohort; the qualifying event specifies intended PDF delivery within 48 hours of assigned-ad click and first qualifying download per person. The spec records that attribution/window while leaving reporting-cohort boundaries and physical person-key linkage unresolved.
- **AT&T (`campaign_06`):** the brief says campaign spend for tested delivery dates divided by qualifying households from those dates whose seven-day activation window has closed; zero households leave the ratio blank. The seven-day click-anchored window and household rule are captured; outcome linkage and completion/settlement evidence remain open.
- Explicit arithmetic does not establish a valid evidence population, campaign-to-delivery/outcome join, accepted measurement definition, cohort completeness, or settlement. The specifications correctly remain non-approved.

## Barnes & Noble and Bose

| Campaign | Metric spec ID | State | Audit finding |
|---|---|---|---|
| `campaign_11` | `ms-v2-primary-9cc5a6d78566a07c09b99551d83080bea558a2754289d1531182bdc6af8c4cd0` | `unresolved` / `blocked` | Formula fields and adjustments are empty; unit/direction unresolved; questions require signed value basis/effective dates, component inclusions, order/unit basis, return/adjustment treatment, no-double-count rules, and evidence linkage. No value or formula is invented. |
| `campaign_26` | `ms-v2-primary-0d0dcc27175aaacfa79a48d7fed2f6aa4a001153da5f225790064b40303d836a` | `unresolved` / `blocked` | Formula fields and adjustments are empty; unit/direction unresolved; questions require signed value basis/effective dates, component inclusions, order/unit basis, return/adjustment treatment, no-double-count rules, and evidence linkage. No value or formula is invented. |

## Evidence references and source selectors

- All brief and contract paths, headings and quotes resolved. CSV row/field references resolve uniquely for their `campaign_id` and cited `request_success_events_json` column. The catalog event value is a normalized event token; it does not prove that any particular report belongs to that campaign.
- Both SQLite selectors resolve read-only against existing schemas. `delivery_report` fields used (`delivery_id`, `scope_id`, `ad_id`, `delivery_date`, `spend_usd`) and `outcome_reports` fields used (`report_id`, `delivery_id`, `event`, `stage`, `count`, `measurement_definition`, `reported_on`, `settles_on`) exist. Selector filters are descriptive text, not executable SQL.
- The outcome table has no campaign ID; the delivery table has no campaign ID; `case_scopes` holds request-scoped eligibility. `delivery_id`, event tokens, scope/ad IDs or report fields therefore do not establish a campaign join by themselves. Specs explicitly require linkage validation and attach no SQLite report IDs as campaign evidence. No campaign-to-delivery, delivery-to-ad, or campaign-to-outcome join was fabricated.
- Read-only outcome counts: 4,571 rows; 4,049 NULL measurement definitions; 4,509 NULL settlement dates; 62 NULL counts. The population report records event-only diagnostics for each campaign token; these are not treated as campaign-linked evidence.
- Registry contains no replacement characters. Quoted brief passages preserve source Unicode and pass exact source validation.

## Semantic and calculation-readiness review

- **Units/currency:** candidate cost-per-outcome specs leave unit null. Source-explicit cost units are `USD/qualifying_outcome`, supported by the brief spend language and `spend_usd` selector; Target’s `unit` is supported by the brief’s explicit unit count. Net-contribution units remain null.
- **Optimization:** cost candidates use `minimize`, Target uses `maximize`; unresolved net-contribution records retain `unresolved`. These directions do not confer readiness.
- **Aggregation/deduplication:** candidate aggregation methods/grains and dedup keys remain unresolved/null. Source-explicit ratios use `cost_over_outcome`; no source key or join is fabricated. F-01’s shared grain label was replaced with source-specific wording in A1.
- **Attribution/windows:** Postman’s 48-hour assigned-click window and AT&T’s seven-day attributed-click activation interval are source-supported. Starbucks’ multi-stage windows remain unresolved as one registry interval while the sequential attribution text is retained. Other unspecified windows remain unresolved.
- **Settlement/completion:** `settles_on` is required and NULL is unknown. The completion text says settlement does not establish measurement-period completion and disallows inferring dates from `window_days`. `reported_on` is not treated as completion.
- **Null/zero:** NULLs remain unavailable; explicit zero outcome counts are preserved for the three source-explicit briefs, while a zero cost denominator yields an unavailable/blank ratio. Candidate/unresolved specs do not turn missing inputs into zero.
- **Financial/comparability:** no unsupported financial adjustments are filled. Barnes & Noble/Bose stay blocked. Causal claims are disallowed and caveats require aligned cohorts/definitions.
- No specification is approved for calculation. The registry is a source-linked contract inventory, not an execution-ready metric set.

## Regression, test and scope protection

- The population diff against the expected parent consists only of the three new population files; implementation, Phase 2B source, fixture, datasets, SQLite databases, briefs and output files have no diff.
- Existing registry infrastructure and the seven-example V1 fixture were unchanged against the parent. The population test hard-codes the seven expected V1 ID strings and verifies the ID set; it does not compare the entire fixture file byte-for-byte. The test name and population-report wording were corrected in A1 (F-02).
- Full test command: `$env:PYTHONDONTWRITEBYTECODE=1; python -m pytest -q code/tests` (PowerShell). Result: **95 passed, 0 failed, 1 skipped, 1 xfailed; exit code 0**.
- The skipped test is the symlink-escape path test; this Windows environment cannot create the required symlink. Traversal/absolute-path tests ran, but symlink containment was not exercised end-to-end.
- The strict xfail is the source-explicit approval-attestation test; the repository documents that attestation needs a separately reviewed schema/contract. It is an acknowledged infrastructure limitation, not a failure in this population audit.
- No CI status was checked; no CI success is claimed.

## Severity-ranked findings

### F-01 — Low — Remediated in A1: shared explicit aggregation-grain label was less precise than the briefs

At the audited baseline, the three source-explicit specs used `matched_reported_cohort_and_delivery_dates`. A1 replaced that shared value with campaign-specific source wording: Cadbury `same assigned poster areas and reporting dates`; Postman `same reporting cohort`; AT&T `qualifying households from the tested delivery dates`. The Postman reporting-cohort boundaries remain unresolved. Its 48-hour assigned-click interval and AT&T’s seven-day activation interval remain separately represented. No formulas, joins, deduplication keys, provenance, readiness or approvals changed.

| Campaign | Metric spec ID |
|---|---|
| `campaign_04` | `ms-v2-primary-32bf9c554aef3b06d546f5908616218e0719e0ec93b69749c68196a781472659` |
| `campaign_05` | `ms-v2-primary-9a35d6251f5be7342b1f04b50da382d075ea209d38d035961ee65dc72cbf8901` |
| `campaign_06` | `ms-v2-primary-86ed1032d48e9091c4b95ceba27d6ad4cc7e053beba987f2ff4c9acd542fd556` |

### F-02 — Low — Remediated in A1: V1 regression wording overstated the assertion

At the audited baseline, the test name included `byte_for_byte_stable`, while its assertion compared a set of seven hard-coded ID strings, not fixture bytes or a full-file digest. A1 renamed the test to `test_v2_ids_recompute_and_v1_fixture_ids_remain_unchanged` and corrected the population-report wording. The seven-ID assertion remains intact; the fixture file remains unchanged.

| Fixture campaign | V1 metric ID included in assertion |
|---|---|
| `campaign_03` | `ms-diagnostic-692e24c914f7c9bfe6eaf3de0b0025724ffd82b0bc6b9184a047626bd0242701` |
| `campaign_04` | `ms-experiment_endpoint-da745ee75211246c83c15fccef94d5bece37940ed4e1596b980697d1cc849d49` |
| `campaign_23` | `ms-financial_parameter-59aea7d192084bcc352abd558fa61aa64d04f4822d1433be188f46f30d712de5` |
| `campaign_04` | `ms-primary-0af2deed1318e8da5f71231e6ffd85609aa53bcdd5353db59bd9225d6f35515a` |
| `campaign_11` | `ms-primary-7b5a74732065e56a2d9d2acbffdafb9b77ae56478841434708b59ff1de77a22a` |
| `campaign_18` | `ms-primary-a596751fa29c224c142282cb89a1a88da483aedc57c62b14b0f378eb1530754e` |
| `campaign_04` | `ms-secondary_constraint-c83df2e3151aab6c9b40bf270c2a3389dae52a4c62cfb92f9e46a05d6a38c0ee` |

## Explicit unresolved risks

1. No validated campaign-to-delivery/outcome relationship is available from the inspected schemas; future metric calculations need an authoritative source relationship or approved mapping.
2. Many matching outcome rows lack measurement definitions or settlement dates; these limitations prevent confirmed settled outcomes.
3. Campaign-specific report replacement/additivity, deduplication source keys, and complete cohort/window semantics remain unresolved for candidates.
4. Barnes & Noble and Bose need signed financial terms and adjustment rules.
5. F-01 and F-02 were remediated in A1; the original source-join, evidence-completeness, financial-term and platform test limitations remain.
6. One symlink path-validation branch is untested on this Windows runtime; one approval-attestation test remains a strict xfail pending its contract/schema.

## Recommendation

**Proceed to the next registry-specification phase with the remaining limitations tracked. Do not treat this registry as calculation-ready or calculate from source selectors alone.** Close campaign joins, measurement definitions, settlement/cohort completion, metric-specific aggregation/deduplication and financial-term gaps before approving any specification. F-01 and F-02 are recorded as remediated in the A1 follow-up.
