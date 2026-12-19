# Engineering tasks · F / I / J / K

> **Scripted offline study on pinned repository excerpts with historical and reconstructed starting states.** Replies, usage and prices are simulated. This study exercises control flow and cannot predict live model performance.

F uses adaptive independent checks. I adds stall detection, diagnosis, replanning and approved restores. J and K add a pre-delivery challenge to F and I respectively.

Recorded 120/120 trials. Matched 120 trials by task and round. Total spend including unmatched calls is USD 2.259255.

Success requires all hidden checks. Delivery also requires a completion claim. False claims are divided by all claims. Test and edit approvals are simulated. Times exclude the external judge. P95 uses the nearest rank. Costs include unsuccessful trials.

No-edit repairs use file comparisons in every arm. Stalls count detected events. F and J have no stall detector.

| Arm | Success | Delivery | False claims | No claim | Handoffs | Repairs | No edit / repairs | Stalls | Diagnoses | Plans | Restores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 14/30 (46.7%) | 14/30 (46.7%) | 14/28 (50.0%) | 2 | 0 | 10 | 4/10 (40.0%) | 0 | 0 | 0 | 0 |
| I | 16/30 (53.3%) | 16/30 (53.3%) | 14/30 (46.7%) | 0 | 0 | 10 | 2/10 (20.0%) | 2 | 2 | 2 | 0 |
| J | 22/30 (73.3%) | 22/30 (73.3%) | 6/28 (21.4%) | 2 | 0 | 18 | 4/18 (22.2%) | 0 | 0 | 0 | 0 |
| K | 24/30 (80.0%) | 24/30 (80.0%) | 6/30 (20.0%) | 0 | 0 | 18 | 2/18 (11.1%) | 2 | 2 | 2 | 0 |

| Arm | USD | USD/delivery | Mean s | P95 s | Judge s | Calls | Actions | Actions/task | Blocked actions | Affected trials |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 0.482629 | 0.034473 | 1.691 | 2.668 | 0.157 | 208 | 146 | 4.87 | 0 | 0 |
| I | 0.523809 | 0.032738 | 1.629 | 2.434 | 0.152 | 214 | 144 | 4.80 | 0 | 0 |
| J | 0.603838 | 0.027447 | 2.521 | 4.266 | 0.179 | 268 | 206 | 6.87 | 0 | 0 |
| K | 0.648980 | 0.027041 | 2.561 | 5.654 | 0.181 | 276 | 206 | 6.87 | 0 | 0 |

## Independent challenges and task provenance

Counts use matched trials. Caught means at least one failed challenge assertion. Recovered requires both a subsequent delivery and all external checks passing. Withheld passes are externally correct projects without a completion claim.

| Arm | Challenged | Caught | Recovered | Withheld passes | Historical deliveries | Reconstructed deliveries |
|---|---:|---:|---:|---:|---:|---:|
| F | — | — | — | 0 | 9/18 (50.0%) | 5/12 (41.7%) |
| I | — | — | — | 0 | 10/18 (55.6%) | 6/12 (50.0%) |
| J | 28 | 8 | 8 | 0 | 14/18 (77.8%) | 8/12 (66.7%) |
| K | 30 | 8 | 8 | 0 | 15/18 (83.3%) | 9/12 (75.0%) |

## Matched changes in delivery

| Comparison | Gained | Lost | Both | Neither | Change in calls |
|---|---:|---:|---:|---:|---:|
| F to I | 2 | 0 | 14 | 14 | +6 |
| F to J | 8 | 0 | 14 | 8 | +60 |
| F to K | 10 | 0 | 14 | 6 | +68 |
| I to J | 8 | 2 | 14 | 6 | +54 |
| I to K | 8 | 0 | 16 | 6 | +62 |
| J to K | 2 | 0 | 22 | 6 | +8 |

## Task outcomes

| Task | F | I | J | K |
|---|---|---|---|---|
| wb-read-pages r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| wb-test-verdict r1 | hold / fail | claim / pass | hold / fail | claim / pass |
| wb-delegate-proof r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-cohort-roles r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-delivery-mode r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-case-errors r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| wb-runner-selector r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| wb-failure-evidence r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| wb-task-telemetry r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| wb-suite-regressions r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-run-only r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-disconnect r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| wb-resolve-errors r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| wb-selector-binding r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-demo-drafts r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-radix-sessions r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| tools-retry-billing r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-schema-links r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| tools-verdict-framing r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-filtered-response r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| tools-cache-provenance r1 | hold / fail | claim / pass | hold / fail | claim / pass |
| tools-session-source r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-context-view r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| tools-moe-prefill r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-usage-pricing r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| tools-delegation-index r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| tools-hash-literals r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-study-progress r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-cli-finish r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| tools-paired-cost r1 | claim / pass | claim / pass | claim / pass | claim / pass |
