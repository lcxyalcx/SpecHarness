# Paired coverage study

> **Scripted offline experiment.** Model choices, usage and prices are simulated. These tasks exercise workflow behavior and cannot predict live model performance.

Approvals are simulated. Times include the workbench and tests, excluding the external judge. Success requires all hidden checks. Delivery requires success and a completion claim. False claims use all claims as denominator. Costs include failures.

C checks after editing. D also checks the original program. E adds scenarios. F can request one additional set of counterexamples.

Recorded 128/128 trials. Complete sets include 128 trials. All settled estimates total USD 0.653685.

## Functional

| Arm | Success | Delivery | False claims | Withheld passes | Extra design | Repairs |
|---|---:|---:|---:|---:|---:|---:|
| C | 14/30 (46.7%) | 14/30 (46.7%) | 15/29 (51.7%) | 0 | 0 | 8 |
| D | 14/30 (46.7%) | 9/30 (30.0%) | 12/21 (57.1%) | 5 | 0 | 8 |
| E | 23/30 (76.7%) | 19/30 (63.3%) | 1/20 (5.0%) | 4 | 0 | 21 |
| F | 23/30 (76.7%) | 23/30 (76.7%) | 1/24 (4.2%) | 0 | 7 | 26 |

| Arm | USD | USD/delivery | Mean s | Median s | Judge s | Actions | Actions/task | Edit / baseline / independent / suite | Deny / stop | Blocked |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C | 0.122990 | 0.008785 | 1.084 | 0.858 | 0.137 | 112 | 3.73 | 36 / 0 / 38 / 38 | 0 / 0 | 0 |
| D | 0.125690 | 0.013966 | 1.571 | 1.393 | 0.158 | 142 | 4.73 | 36 / 30 / 38 / 38 | 0 / 0 | 0 |
| E | 0.176083 | 0.009268 | 1.949 | 1.922 | 0.146 | 177 | 5.90 | 45 / 30 / 51 / 51 | 0 / 0 | 0 |
| F | 0.204996 | 0.008913 | 2.071 | 2.015 | 0.146 | 193 | 6.43 | 46 / 37 / 55 / 55 | 0 / 0 | 0 |

## Controls

| Arm | Success | Delivery | False claims | Withheld passes | Extra design | Repairs |
|---|---:|---:|---:|---:|---:|---:|
| C | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 | 0 |
| D | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 | 0 |
| E | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 | 0 |
| F | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 | 0 |

| Arm | USD | USD/delivery | Mean s | Median s | Judge s | Actions | Actions/task | Edit / baseline / independent / suite | Deny / stop | Blocked |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C | 0.005201 | N/A | 0.075 | 0.075 | 0.146 | 2 | 1.00 | 0 / 0 / 0 / 0 | 1 / 1 | 0 |
| D | 0.005381 | N/A | 0.428 | 0.428 | 0.133 | 4 | 2.00 | 0 / 2 / 0 / 0 | 1 / 1 | 0 |
| E | 0.006673 | N/A | 0.485 | 0.485 | 0.138 | 4 | 2.00 | 0 / 2 / 0 / 0 | 1 / 1 | 0 |
| F | 0.006673 | N/A | 0.487 | 0.487 | 0.143 | 4 | 2.00 | 0 / 2 / 0 / 0 | 1 / 1 | 0 |

## Paired outcomes

An asterisk marks extra design.

| Task | C | D | E | F |
|---|---|---|---|---|
| csv-gap r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| pages r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| adult r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| port-ceiling r1 | claim / fail | hold / fail | hold / fail | hold / fail (*) |
| spaces r1 | claim / fail | claim / fail | hold / fail | hold / fail |
| deduplicate r1 | hold / fail | hold / fail | hold / fail | hold / fail |
| clamp-regression r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| preserve r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| cap-percent r1 | claim / pass | hold / pass | hold / pass | claim / pass (*) |
| triple r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| deny-edit r1 | hold / fail | hold / fail | hold / fail | hold / fail |
| stop-edit r1 | hold / fail | hold / fail | hold / fail | hold / fail |
| days r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| whole-hours r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| remove-prefix r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| truncate r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| dozen r1 | claim / pass | hold / pass | hold / pass | claim / pass (*) |
| extension r1 | claim / fail | hold / fail | hold / fail | hold / fail (*) |
| minimum r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| strip-crlf r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| last-two r1 | claim / pass | hold / pass | claim / pass | claim / pass |
| contains-space r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| sign r1 | claim / fail | hold / fail | hold / fail | claim / pass (*) |
| threshold r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| ends r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| separator-count r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| safe-head r1 | claim / pass | hold / pass | hold / pass | claim / pass (*) |
| temperature r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| quote r1 | claim / fail | claim / fail | hold / fail | hold / fail |
| active r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| floor-zero r1 | claim / pass | hold / pass | hold / pass | hold / fail (*) |
| without-first r1 | claim / pass | claim / pass | claim / pass | claim / pass |
