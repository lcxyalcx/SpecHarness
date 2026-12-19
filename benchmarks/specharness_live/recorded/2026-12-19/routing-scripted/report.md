# Task routing ablation

> **SCRIPTED REHEARSAL.** Injected responses and simulated usage test the pipeline. These measurements cannot establish model quality, cost or speed.

Recorded 36/36 trials. Matched **12/12** task rounds across all three arms.

## Outcomes

Costs in USD include failed trials. Standard estimates use uncached prices. Time covers setup, agent execution and hidden tests. N/A marks incomplete prices, empty groups or undefined ratios.

| Task type | Arm | Passed | Success | Standard | After cache | Standard/pass | After cache/pass | Mean s | Median s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | off | 12/12 | 100.0% | 0.147356 | 0.147356 | 0.012280 | 0.012280 | 13.825 | 13.328 |
| All | local | 12/12 | 100.0% | 0.171688 | 0.171688 | 0.014307 | 0.014307 | 13.854 | 13.515 |
| All | llm | 12/12 | 100.0% | 0.187332 | 0.187332 | 0.015611 | 0.015611 | 13.806 | 13.422 |
| Complex | off | 9/9 | 100.0% | 0.130138 | 0.130138 | 0.014460 | 0.014460 | 14.326 | 14.797 |
| Complex | local | 9/9 | 100.0% | 0.154464 | 0.154464 | 0.017163 | 0.017163 | 14.361 | 14.469 |
| Complex | llm | 9/9 | 100.0% | 0.169376 | 0.169376 | 0.018820 | 0.018820 | 14.327 | 14.469 |
| refactor | off | 3/3 | 100.0% | 0.040130 | 0.040130 | 0.013377 | 0.013377 | 12.693 | 13.375 |
| refactor | local | 3/3 | 100.0% | 0.048203 | 0.048203 | 0.016068 | 0.016068 | 12.651 | 13.609 |
| refactor | llm | 3/3 | 100.0% | 0.053137 | 0.053137 | 0.017712 | 0.017712 | 12.641 | 13.578 |
| migration | off | 3/3 | 100.0% | 0.043493 | 0.043493 | 0.014498 | 0.014498 | 14.614 | 13.203 |
| migration | local | 3/3 | 100.0% | 0.051598 | 0.051598 | 0.017199 | 0.017199 | 14.646 | 13.109 |
| migration | llm | 3/3 | 100.0% | 0.056565 | 0.056565 | 0.018855 | 0.018855 | 14.641 | 13.266 |
| design | off | 3/3 | 100.0% | 0.046515 | 0.046515 | 0.015505 | 0.015505 | 15.672 | 15.750 |
| design | local | 3/3 | 100.0% | 0.054663 | 0.054663 | 0.018221 | 0.018221 | 15.787 | 15.704 |
| design | llm | 3/3 | 100.0% | 0.059674 | 0.059674 | 0.019891 | 0.019891 | 15.698 | 15.688 |
| control | off | 3/3 | 100.0% | 0.017218 | 0.017218 | 0.005739 | 0.005739 | 12.323 | 12.360 |
| control | local | 3/3 | 100.0% | 0.017224 | 0.017224 | 0.005741 | 0.005741 | 12.333 | 12.344 |
| control | llm | 3/3 | 100.0% | 0.017956 | 0.017956 | 0.005985 | 0.005985 | 12.245 | 12.344 |

## Paired differences

Deltas subtract the right arm from the left. Repeated rounds reuse the same tasks.

| Tasks | Left / right | Left only | Right only | Both pass | Both fail | Δ success (pp) | Δ standard USD/pass | Δ mean s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| All | local / off | 0 | 0 | 12 | 0 | +0.0 | +0.002028 | +0.029 |
| All | llm / off | 0 | 0 | 12 | 0 | +0.0 | +0.003331 | -0.019 |
| All | llm / local | 0 | 0 | 12 | 0 | +0.0 | +0.001304 | -0.048 |
| Complex | local / off | 0 | 0 | 9 | 0 | +0.0 | +0.002703 | +0.035 |
| Complex | llm / off | 0 | 0 | 9 | 0 | +0.0 | +0.004360 | +0.000 |
| Complex | llm / local | 0 | 0 | 9 | 0 | +0.0 | +0.001657 | -0.035 |
| Control | local / off | 0 | 0 | 3 | 0 | +0.0 | +0.000002 | +0.010 |
| Control | llm / off | 0 | 0 | 3 | 0 | +0.0 | +0.000246 | -0.078 |
| Control | llm / local | 0 | 0 | 3 | 0 | +0.0 | +0.000244 | -0.089 |

## Opening model and classification

Starts use the first execution call on a task request. Classifier spend covers all steps and is included in standard costs. Fallback spend counts classifier calls that led to local rules.

| Arm | Small starts | Large starts | Unknown | Skipped assessment | Classifier calls | Classifier USD | Fallbacks | Fallback USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 12 | 0 | 0 | 12 | 0 | 0.000000 | 0 | 0.000000 |
| local | 6 | 6 | 0 | 0 | 0 | 0.000000 | 0 | 0.000000 |
| llm | 3 | 9 | 0 | 0 | 12 | 0.003495 | 0 | 0.000000 |

## Opening executor and outcome by task

| Task | Round | off | local | llm |
|---|---:|---|---|---|
| catalog-aliases | 1 | weak / pass | strong / pass | strong / pass |
| slot-conflicts | 1 | weak / pass | strong / pass | strong / pass |
| nested-prices | 1 | weak / pass | weak / pass | strong / pass |
| event-envelope | 1 | weak / pass | strong / pass | strong / pass |
| settings-v2 | 1 | weak / pass | weak / pass | strong / pass |
| quota-units | 1 | weak / pass | strong / pass | strong / pass |
| dependency-batches | 1 | weak / pass | strong / pass | strong / pass |
| stock-journal | 1 | weak / pass | strong / pass | strong / pass |
| retry-queue | 1 | weak / pass | weak / pass | strong / pass |
| clamp-ends | 1 | weak / pass | weak / pass | weak / pass |
| running-balance | 1 | weak / pass | weak / pass | weak / pass |
| page-window | 1 | weak / pass | weak / pass | weak / pass |
