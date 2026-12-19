# Paired recovery study

> **Scripted offline study on historical repository excerpts.** Replies, usage and prices are simulated. This study exercises control flow and cannot predict live model performance.

F uses multi-scenario checks with one optional expansion. G detects stalled repairs. H adds an independent diagnosis. I adds replanning and checkpoint restoration.

Recorded 8/8 trials. Matched 8 trials by task and round. Total spend including unmatched calls is USD 0.208896.

Success requires all hidden checks. Delivery also requires a completion claim. False claims are divided by all claims. Test and edit approvals are simulated. Times exclude the external judge. P95 uses the nearest rank. Costs include unsuccessful trials.

No-edit repairs use file comparisons in every arm. Stalls count detected events. F has no stall detector, so its zero does not establish progress.

| Arm | Success | Delivery | False claims | No claim | Handoffs | Repairs | No edit / repairs | Stalls | Diagnoses | Plans | Restores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 1/2 (50.0%) | 1/2 (50.0%) | 0/1 (0.0%) | 1 | 0 | 3 | 2/3 (66.7%) | 0 | 0 | 0 | 0 |
| G | 1/2 (50.0%) | 1/2 (50.0%) | 0/1 (0.0%) | 1 | 1 | 2 | 1/2 (50.0%) | 1 | 0 | 0 | 0 |
| H | 2/2 (100.0%) | 2/2 (100.0%) | 0/2 (0.0%) | 0 | 0 | 3 | 1/3 (33.3%) | 1 | 1 | 0 | 0 |
| I | 2/2 (100.0%) | 2/2 (100.0%) | 0/2 (0.0%) | 0 | 0 | 3 | 1/3 (33.3%) | 1 | 1 | 1 | 0 |

| Arm | USD | USD/delivery | Mean s | P95 s | Judge s | Calls | Actions | Actions/task | Blocked actions | Affected trials |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 0.044164 | 0.044164 | 2.749 | 2.809 | 0.173 | 20 | 15 | 7.50 | 0 | 0 |
| G | 0.037792 | 0.037792 | 1.838 | 2.466 | 0.177 | 18 | 11 | 5.50 | 0 | 0 |
| H | 0.062234 | 0.031117 | 2.285 | 2.664 | 0.177 | 22 | 14 | 7.00 | 0 | 0 |
| I | 0.064706 | 0.032353 | 2.259 | 2.577 | 0.172 | 23 | 14 | 7.00 | 0 | 0 |

## Matched changes in delivery

| Comparison | Gained | Lost | Both | Neither | Change in calls |
|---|---:|---:|---:|---:|---:|
| F to G | 0 | 0 | 1 | 1 | -2 |
| F to H | 1 | 0 | 1 | 0 | +2 |
| F to I | 1 | 0 | 1 | 0 | +3 |
| G to H | 1 | 0 | 1 | 0 | +4 |
| G to I | 1 | 0 | 1 | 0 | +5 |
| H to I | 0 | 0 | 2 | 0 | +1 |

## Task outcomes

| Task | F | G | H | I |
|---|---|---|---|---|
| same-requirement r1 | hold / fail | hold / fail | claim / pass | claim / pass |
| inherited-discovery r1 | claim / pass | claim / pass | claim / pass | claim / pass |
