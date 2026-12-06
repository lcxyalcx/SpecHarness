# Data Dictionary: task_types

Generated: 2026-12-03
Script: `code/generate_synthetic_task_types.py`
Seed: 20261203
N: 120 (40 tasks × 3 arms, one trial each)

These rows are simulated. They are not model outputs.

| Variable | Type | Description | Distribution | Parameters |
|---|---|---|---|---|
| case | category | Task id | Fixed design | 5 tasks for each type |
| task_type | category | Eight coding changes | Fixed design | 5 tasks each |
| arm | category | weak_only, adaptive, strong_only | Fixed design | balanced |
| success | binary | Hidden tests all passed | Bernoulli | see probabilities below |
| known_cost_usd | continuous | Simulated API cost | Lognormal | median by arm; a failed trial is multiplied by 1.35 |

## Success probabilities

Repair copies the SpecHarness 0.2.4 primary-success rates: 3/15, 5/15, and 6/15.
Every other probability is an assumption, not a measurement.

| Type | Weak | Adaptive | Strong |
|---|---:|---:|---:|
| repair | 0.200 | 0.333 | 0.400 |
| implement | 0.150 | 0.500 | 0.600 |
| revise | 0.100 | 0.300 | 0.550 |
| harden | 0.250 | 0.450 | 0.550 |
| split | 0.100 | 0.350 | 0.500 |
| align | 0.150 | 0.400 | 0.600 |
| extend | 0.200 | 0.450 | 0.500 |
| rollback | 0.100 | 0.300 | 0.550 |

## Cost

Log-space standard deviation is 0.35.
Medians are weak_only 0.004, adaptive 0.014, strong_only 0.064. A failed trial is multiplied by 1.35.
These medians are not the 0.2.4 repository-task ledger.

## Missing data

None.

Realized successes in this draw: 45/120.
