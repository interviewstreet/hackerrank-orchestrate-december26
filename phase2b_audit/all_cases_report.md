# Phase 2B all sample cases retrieval validation

- Sample requests: **37**
- Structural failures: **0**
- Cases with evidence caveats: **37**
- Retrieval exceptions: **0**

These caveats describe limitations in available evidence, including missing settlement dates and measurement definitions. They are not retrieval failures. Downstream metric computation must preserve pending, partial-window, settlement-unknown, missing-definition, and unavailable states; it must not coerce them to zero or confirmed results.

## Evidence status totals

| status | records |
|---|---:|
| confirmed | 978 |
| pending | 60 |
| partial_window | 65 |
| settlement_unknown | 1514 |
| unavailable | 0 |

Outcome records missing `measurement_definition`: **1044**.

## Empty optional evidence

Cases with no experiment records: 35; cases with no video segment records: 20. These are successful empty query results and are not counted as failures.

## Case diagnostics

| case | campaign | status | scopes E/I/U | deliveries | outcomes | secondary | experiments | video | warnings | failed checks |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| case_01 | campaign_03 | pass | 2/0/0 | 4 | 8 | 5 | 2 | 4 | 21 | — |
| case_02 | campaign_01 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 0 | 102 | — |
| case_03 | campaign_02 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 0 | 102 | — |
| case_04 | campaign_03 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 32 | 102 | — |
| case_05 | campaign_04 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 40 | 102 | — |
| case_06 | campaign_05 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_07 | campaign_06 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 16 | 82 | — |
| case_08 | campaign_07 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 16 | 102 | — |
| case_09 | campaign_08 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_10 | campaign_09 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_11 | campaign_10 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_12 | campaign_11 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_13 | campaign_12 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_14 | campaign_13 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 0 | 102 | — |
| case_15 | campaign_14 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_16 | campaign_15 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_17 | campaign_16 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_18 | campaign_17 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_19 | campaign_18 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_20 | campaign_19 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 0 | 102 | — |
| case_21 | campaign_20 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_22 | campaign_21 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_23 | campaign_22 | pass | 2/2/0 | 20 | 40 | 22 | 0 | 0 | 102 | — |
| case_24 | campaign_23 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_25 | campaign_24 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_26 | campaign_25 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_27 | campaign_26 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 16 | 82 | — |
| case_28 | campaign_27 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_29 | campaign_28 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 0 | 82 | — |
| case_30 | campaign_29 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_31 | campaign_30 | pass | 2/2/0 | 16 | 32 | 18 | 0 | 32 | 82 | — |
| case_32 | campaign_22 | pass | 1/0/0 | 2 | 4 | 2 | 2 | 0 | 10 | — |
| case_33 | campaign_19 | pass | 1/0/0 | 1 | 2 | 1 | 0 | 0 | 5 | — |
| case_34 | campaign_03 | pass | 1/0/0 | 1 | 2 | 1 | 0 | 4 | 5 | — |
| case_35 | campaign_17 | pass | 1/0/0 | 2 | 4 | 2 | 0 | 0 | 10 | — |
| case_636 | campaign_30 | pass | 1/0/0 | 2 | 4 | 2 | 0 | 0 | 6 | — |
| case_637 | campaign_30 | pass | 1/0/0 | 2 | 4 | 2 | 0 | 0 | 6 | — |
