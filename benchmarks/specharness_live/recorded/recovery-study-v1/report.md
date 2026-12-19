# Paired recovery study

> **Scripted offline study on restricted synthetic projects.** Replies, usage and prices are simulated. This study exercises control flow and cannot predict live model performance.

F uses multi-scenario checks with one optional expansion. G detects stalled repairs. H adds an independent diagnosis. I adds replanning and checkpoint restoration.

Recorded 48/48 trials. Matched 48 trials by task and round. Total spend including unmatched calls is USD 0.891528.

Success requires all hidden checks. Delivery also requires a completion claim. False claims are divided by all claims. Test and edit approvals are simulated. Times exclude the external judge. P95 uses the nearest rank. Costs include unsuccessful trials.

No-edit repairs use file comparisons in every arm. Stalls count detected events. F has no stall detector, so its zero does not establish progress.

| Arm | Success | Delivery | False claims | No claim | Handoffs | Repairs | No edit / repairs | Stalls | Diagnoses | Plans | Restores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 5/12 (41.7%) | 5/12 (41.7%) | 1/6 (16.7%) | 6 | 0 | 17 | 10/17 (58.8%) | 0 | 0 | 0 | 0 |
| G | 4/12 (33.3%) | 4/12 (33.3%) | 1/5 (20.0%) | 7 | 7 | 10 | 4/10 (40.0%) | 7 | 0 | 0 | 0 |
| H | 7/12 (58.3%) | 7/12 (58.3%) | 1/8 (12.5%) | 4 | 4 | 17 | 5/17 (29.4%) | 8 | 7 | 0 | 0 |
| I | 10/12 (83.3%) | 10/12 (83.3%) | 1/11 (9.1%) | 1 | 1 | 17 | 5/17 (29.4%) | 8 | 7 | 7 | 2 |

| Arm | USD | USD/delivery | Mean s | P95 s | Judge s | Calls | Actions | Actions/task | Blocked actions | Affected trials |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 0.213808 | 0.042762 | 2.415 | 2.920 | 0.124 | 143 | 99 | 8.25 | 0 | 0 |
| G | 0.152714 | 0.038179 | 1.726 | 2.977 | 0.175 | 121 | 76 | 6.33 | 0 | 0 |
| H | 0.251760 | 0.035966 | 2.219 | 3.805 | 0.137 | 155 | 94 | 7.83 | 0 | 0 |
| I | 0.273244 | 0.027324 | 2.155 | 3.239 | 0.159 | 163 | 97 | 8.08 | 0 | 0 |

## Matched changes in delivery

| Comparison | Gained | Lost | Both | Neither | Change in calls |
|---|---:|---:|---:|---:|---:|
| F to G | 0 | 1 | 4 | 7 | -22 |
| F to H | 2 | 0 | 5 | 5 | +12 |
| F to I | 5 | 0 | 5 | 2 | +20 |
| G to H | 3 | 0 | 4 | 5 | +34 |
| G to I | 6 | 0 | 4 | 2 | +42 |
| H to I | 3 | 0 | 7 | 2 | +8 |

## Task outcomes

| Task | F | G | H | I |
|---|---|---|---|---|
| stock-cartons r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| mail-alias r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| parcel-breaks r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| ticket-bucket r1 | hold / fail | hold / fail | claim / pass | claim / pass |
| parking-pass r1 | claim / pass | hold / fail | claim / pass | claim / pass |
| release-track r1 | hold / fail | hold / fail | claim / pass | claim / pass |
| invoice-credit r1 | hold / fail | hold / fail | hold / fail | claim / pass |
| region-rules r1 | hold / fail | hold / fail | hold / fail | claim / pass |
| image-chunks r1 | hold / fail | hold / fail | hold / fail | claim / pass |
| path-root r1 | hold / fail | hold / fail | hold / fail | hold / fail |
| voucher-tiers r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| journal-key r1 | claim / pass | claim / pass | claim / pass | claim / pass |
