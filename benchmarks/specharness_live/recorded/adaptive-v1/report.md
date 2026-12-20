# Engineering tasks · F / L / adaptive / strong

> **Scripted offline study on pinned repository excerpts with historical and reconstructed starting states.** Replies, usage and prices are simulated. This study exercises control flow and cannot predict live model performance.

F uses multi-scenario independent checks. L always maps requirements and adds targeted challenges after those checks pass. Adaptive chooses a verification level using the Balanced preference. Strong uses the same adaptive policy and runs every step on the strong model, including planning and verification.

Recorded 200/200 trials. Matched 200 trials by task and round. Total spend including unmatched calls is USD 4.985799.

Success requires all hidden checks. Delivery also requires a completion claim. False claims are divided by all claims. Test and edit approvals are simulated. Times exclude the external judge. P95 uses the nearest rank. Costs include unsuccessful trials.

No-edit repairs use file comparisons in every arm. Stalls count detected events. F has no stall detector.

| Arm | Success | Delivery | False claims | No claim | Handoffs | Repairs | No edit / repairs | Stalls | Diagnoses | Plans | Restores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 18/50 (36.0%) | 18/50 (36.0%) | 30/48 (62.5%) | 2 | 0 | 10 | 4/10 (40.0%) | 0 | 0 | 0 | 0 |
| L | 48/50 (96.0%) | 48/50 (96.0%) | 2/50 (4.0%) | 0 | 0 | 40 | 4/40 (10.0%) | 4 | 4 | 4 | 0 |
| adaptive | 48/50 (96.0%) | 48/50 (96.0%) | 2/50 (4.0%) | 0 | 0 | 40 | 4/40 (10.0%) | 4 | 4 | 4 | 0 |
| strong | 48/50 (96.0%) | 48/50 (96.0%) | 2/50 (4.0%) | 0 | 0 | 40 | 4/40 (10.0%) | 4 | 4 | 4 | 0 |

| Arm | USD | USD/delivery | Mean s | P95 s | Judge s | Calls | Actions | Actions/task | Blocked actions | Affected trials |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 0.659182 | 0.036621 | 1.687 | 3.185 | 0.166 | 321 | 226 | 4.52 | 0 | 0 |
| L | 1.179124 | 0.024565 | 2.990 | 5.656 | 0.174 | 538 | 386 | 7.72 | 0 | 0 |
| adaptive | 1.167800 | 0.024329 | 2.857 | 3.875 | 0.176 | 534 | 386 | 7.72 | 0 | 0 |
| strong | 1.979692 | 0.041244 | 2.909 | 5.323 | 0.179 | 470 | 386 | 7.72 | 0 | 0 |

## Independent challenges and task provenance

Counts use matched trials. Caught means at least one failed challenge assertion. Recovered requires both a subsequent delivery and all external checks passing. Withheld passes are externally correct projects without a completion claim.

| Arm | Challenged | Caught | Recovered | Withheld passes | Historical deliveries | Reconstructed deliveries |
|---|---:|---:|---:|---:|---:|---:|
| F | — | — | — | 0 | 12/29 (41.4%) | 6/21 (28.6%) |
| L | 50 | 28 | 28 | 0 | 28/29 (96.6%) | 20/21 (95.2%) |
| adaptive | 50 | 28 | 28 | 0 | 28/29 (96.6%) | 20/21 (95.2%) |
| strong | 50 | 28 | 28 | 0 | 28/29 (96.6%) | 20/21 (95.2%) |

## Adaptive verification decisions

A pending trial stopped before the decision. Base keeps the original checks. Challenge adds independent examples. Coverage also maps requirements to tests. The level is the chosen plan, even if the subsequent verification failed.

| Arm | Pending | Base | Challenge | Coverage | Gaps passed | Strong calls |
|---|---:|---:|---:|---:|---:|---:|
| adaptive | 0 | 0 | 4 | 46 | 82/82 (100.0%) | 240/534 (44.9%) |
| strong | 0 | 0 | 4 | 46 | 82/82 (100.0%) | 470/470 (100.0%) |

The study uses the same scripted replies across arms. Differences in model calls and simulated cost reflect routing, without measuring model quality.

## Matched changes in delivery

| Comparison | Gained | Lost | Both | Neither | Change in calls |
|---|---:|---:|---:|---:|---:|
| F to L | 30 | 0 | 18 | 2 | +217 |
| F to adaptive | 30 | 0 | 18 | 2 | +213 |
| F to strong | 30 | 0 | 18 | 2 | +149 |
| L to adaptive | 0 | 0 | 48 | 2 | -4 |
| L to strong | 0 | 0 | 48 | 2 | -68 |
| adaptive to strong | 0 | 0 | 48 | 2 | -64 |

## Task outcomes

| Task | F | L | adaptive | strong |
|---|---|---|---|---|
| wb-read-pages r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-test-verdict r1 | hold / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-delegate-proof r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-cohort-roles r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-delivery-mode r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-case-errors r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-runner-selector r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-failure-evidence r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-task-telemetry r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-suite-regressions r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-run-only r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-disconnect r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-resolve-errors r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-selector-binding r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| wb-demo-drafts r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-radix-sessions r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-retry-billing r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-schema-links r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-verdict-framing r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-filtered-response r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-cache-provenance r1 | hold / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-session-source r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-context-view r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-moe-prefill r1 | claim / pass | claim / pass | claim / pass / challenge | claim / pass / challenge |
| tools-usage-pricing r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-delegation-index r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-hash-literals r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-study-progress r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-cli-finish r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| tools-paired-cost r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-schedule r1 | claim / fail | claim / pass | claim / pass / challenge | claim / pass / challenge |
| transfer-metrics r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-consult r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-queue r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-title r1 | claim / fail | claim / pass | claim / pass / challenge | claim / pass / challenge |
| transfer-currency r1 | claim / pass | claim / pass | claim / pass / challenge | claim / pass / challenge |
| transfer-accounting r1 | claim / fail | claim / fail | claim / fail / coverage | claim / fail / coverage |
| transfer-browse r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-executable r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-recovery r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-feedback r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-route r1 | claim / fail | claim / fail | claim / fail / coverage | claim / fail / coverage |
| transfer-selectors r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-progress r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-usage r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-hunk r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-outcome r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-receipt r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-pairs r1 | claim / pass | claim / pass | claim / pass / coverage | claim / pass / coverage |
| transfer-files r1 | claim / fail | claim / pass | claim / pass / coverage | claim / pass / coverage |
