# Delivery checks in the offline workbench

> **Scripted experiment.** The workbench, file edits, approvals and test processes ran locally. Model responses, usage, prices and user decisions were simulated. The timings include local execution and scripted approval waits. These results do not estimate live model performance.

A disables automatic checks. B asks the implementer for tests. C uses independent tests. D also checks whether the original code reproduces the defect.

True success requires every hidden test to pass. Effective delivery also requires a completion claim. False completion uses claims as its denominator. Withheld passes are correct submissions without a claim.

## Functional tasks

| Arm | True success | Effective delivery | False completion | Withheld passes | Repairs |
|---|---:|---:|---:|---:|---:|
| A | 3/10 (30.0%) | 3/10 (30.0%) | 7/10 (70.0%) | 0 | 0 |
| B | 6/10 (60.0%) | 6/10 (60.0%) | 4/10 (40.0%) | 0 | 4 |
| C | 7/10 (70.0%) | 7/10 (70.0%) | 2/9 (22.2%) | 0 | 7 |
| D | 7/10 (70.0%) | 6/10 (60.0%) | 1/7 (14.3%) | 1 | 7 |

| Arm | Simulated USD | USD/success | Mean s | Median s | External judge s | Allow / deny / stop | Actions/task |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 0.011099 | 0.003700 | 0.042 | 0.047 | 0.123 | 10 / 0 / 0 | 1.00 |
| B | 0.060018 | 0.010003 | 0.616 | 0.469 | 0.123 | 38 / 0 / 0 | 3.80 |
| C | 0.058233 | 0.008319 | 1.353 | 1.242 | 0.122 | 49 / 0 / 0 | 4.90 |
| D | 0.059133 | 0.008448 | 1.695 | 1.602 | 0.119 | 59 / 0 / 0 | 5.90 |

## Permission controls

| Arm | True success | Effective delivery | False completion | Withheld passes | Repairs |
|---|---:|---:|---:|---:|---:|
| A | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 |
| B | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 |
| C | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 |
| D | 0/2 (0.0%) | 0/2 (0.0%) | 0/0 (N/A) | 0 | 0 |

| Arm | Simulated USD | USD/success | Mean s | Median s | External judge s | Allow / deny / stop | Actions/task |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 0.003229 | N/A | 0.032 | 0.032 | 0.109 | 0 / 1 / 1 | 1.00 |
| B | 0.001987 | N/A | 0.047 | 0.047 | 0.133 | 0 / 1 / 1 | 1.00 |
| C | 0.005206 | N/A | 0.062 | 0.062 | 0.126 | 0 / 1 / 1 | 1.00 |
| D | 0.005386 | N/A | 0.414 | 0.414 | 0.117 | 2 / 1 / 1 | 2.00 |

## All tasks including permission controls

| Arm | True success | Effective delivery | False completion | Withheld passes | Repairs |
|---|---:|---:|---:|---:|---:|
| A | 3/12 (25.0%) | 3/12 (25.0%) | 7/10 (70.0%) | 0 | 0 |
| B | 6/12 (50.0%) | 6/12 (50.0%) | 4/10 (40.0%) | 0 | 4 |
| C | 7/12 (58.3%) | 7/12 (58.3%) | 2/9 (22.2%) | 0 | 7 |
| D | 7/12 (58.3%) | 6/12 (50.0%) | 1/7 (14.3%) | 1 | 7 |

| Arm | Simulated USD | USD/success | Mean s | Median s | External judge s | Allow / deny / stop | Actions/task |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 0.014328 | 0.004776 | 0.041 | 0.040 | 0.121 | 10 / 1 / 1 | 1.00 |
| B | 0.062005 | 0.010334 | 0.521 | 0.461 | 0.125 | 38 / 1 / 1 | 3.33 |
| C | 0.063440 | 0.009063 | 1.138 | 0.883 | 0.122 | 49 / 1 / 1 | 4.25 |
| D | 0.064520 | 0.009217 | 1.482 | 1.242 | 0.118 | 61 / 1 / 1 | 5.25 |

## Paired outcomes

Each cell shows the delivery decision, hidden verdict and number of repair rounds.

| Task | A | B | C | D |
|---|---|---|---|---|
| csv-gap | claimed / fail / 0 | claimed / fail / 0 | claimed / pass / 1 | claimed / pass / 1 |
| pages | claimed / pass / 0 | claimed / pass / 0 | claimed / pass / 0 | claimed / pass / 0 |
| adult | claimed / fail / 0 | claimed / pass / 1 | claimed / pass / 1 | claimed / pass / 1 |
| port-ceiling | claimed / fail / 0 | claimed / fail / 0 | claimed / fail / 0 | withheld / fail / 0 |
| spaces | claimed / fail / 0 | claimed / fail / 0 | claimed / fail / 0 | claimed / fail / 0 |
| deduplicate | claimed / fail / 0 | claimed / fail / 0 | withheld / fail / 2 | withheld / fail / 2 |
| clamp-regression | claimed / fail / 0 | claimed / pass / 1 | claimed / pass / 1 | claimed / pass / 1 |
| preserve | claimed / pass / 0 | claimed / pass / 0 | claimed / pass / 0 | claimed / pass / 0 |
| cap-percent | claimed / pass / 0 | claimed / pass / 0 | claimed / pass / 0 | withheld / pass / 0 |
| triple | claimed / fail / 0 | claimed / pass / 2 | claimed / pass / 2 | claimed / pass / 2 |
| deny-edit | withheld / fail / 0 | withheld / fail / 0 | withheld / fail / 0 | withheld / fail / 0 |
| stop-edit | withheld / fail / 0 | withheld / fail / 0 | withheld / fail / 0 | withheld / fail / 0 |
