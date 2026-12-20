# Engineering tasks · F / K / L / M

> **Scripted offline study on pinned repository excerpts with historical and reconstructed starting states.** Replies, usage and prices are simulated. This study exercises control flow and cannot predict live model performance.

F uses adaptive independent checks. K adds recovery and an independent challenge. L directs that challenge to requirement gaps. M may reuse low-risk evidence.

Recorded 200/200 trials. Matched 200 trials by task and round. Total spend including unmatched calls is USD 3.930780.

Success requires all hidden checks. Delivery also requires a completion claim. False claims are divided by all claims. Test and edit approvals are simulated. Times exclude the external judge. P95 uses the nearest rank. Costs include unsuccessful trials.

No-edit repairs use file comparisons in every arm. Stalls count detected events. F has no stall detector.

| Arm | Success | Delivery | False claims | No claim | Handoffs | Repairs | No edit / repairs | Stalls | Diagnoses | Plans | Restores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 18/50 (36.0%) | 18/50 (36.0%) | 30/48 (62.5%) | 2 | 0 | 10 | 4/10 (40.0%) | 0 | 0 | 0 | 0 |
| K | 37/50 (74.0%) | 37/50 (74.0%) | 13/50 (26.0%) | 0 | 0 | 27 | 2/27 (7.4%) | 2 | 2 | 2 | 0 |
| L | 48/50 (96.0%) | 48/50 (96.0%) | 2/50 (4.0%) | 0 | 0 | 40 | 4/40 (10.0%) | 4 | 4 | 4 | 0 |
| M | 48/50 (96.0%) | 48/50 (96.0%) | 2/50 (4.0%) | 0 | 0 | 40 | 4/40 (10.0%) | 4 | 4 | 4 | 0 |

| Arm | USD | USD/delivery | Mean s | P95 s | Judge s | Calls | Actions | Actions/task | Blocked actions | Affected trials |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F | 0.659182 | 0.036621 | 1.537 | 2.765 | 0.149 | 321 | 226 | 4.52 | 0 | 0 |
| K | 0.917514 | 0.024798 | 2.286 | 3.270 | 0.146 | 441 | 342 | 6.84 | 0 | 0 |
| L | 1.179124 | 0.024565 | 2.616 | 3.368 | 0.152 | 538 | 386 | 7.72 | 0 | 0 |
| M | 1.174958 | 0.024478 | 2.682 | 3.664 | 0.152 | 536 | 384 | 7.68 | 0 | 0 |

## Independent challenges and task provenance

Counts use matched trials. Caught means at least one failed challenge assertion. Recovered requires both a subsequent delivery and all external checks passing. Withheld passes are externally correct projects without a completion claim.

| Arm | Challenged | Caught | Recovered | Withheld passes | Historical deliveries | Reconstructed deliveries |
|---|---:|---:|---:|---:|---:|---:|
| F | — | — | — | 0 | 12/29 (41.4%) | 6/21 (28.6%) |
| K | 50 | 17 | 17 | 0 | 23/29 (79.3%) | 14/21 (66.7%) |
| L | 50 | 28 | 28 | 0 | 28/29 (96.6%) | 20/21 (95.2%) |
| M | 48 | 28 | 28 | 0 | 28/29 (96.6%) | 20/21 (95.2%) |

## Requirement evidence

A gap has no original example. Passing a gap requires a current challenge receipt. False reuse counts externally incorrect claims after M skipped a challenge.

| Arm | Mapped tasks | Behaviors | Passed gaps / gaps | Reuses | False reuse |
|---|---:|---:|---:|---:|---:|
| L | 50 | 188 | 88/88 (100.0%) | 0 | 0 |
| M | 50 | 188 | 88/88 (100.0%) | 2 | 0 |

## Paired calibration

Use original tasks only. Preserve every K delivery, maintain external pass counts, avoid more false claims or withheld passes and deliver at least once. Rank by more deliveries, fewer false claims, lower USD per delivery, fewer approvals, fewer challenges, then arm name. Transfer tasks only check the frozen choice.

Original candidate **L**. Advisory status **offline_rehearsal**. No defaults change automatically.

Changes below are relative to K within each cohort. Approvals count all actions. Challenges count tasks with a designed probe, including reruns only once.

| Cohort | Arm | Delivery | False claims | Gained / lost | Quality guard | Δ USD/delivery | Δ P95 | Δ approvals | Δ challenges |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| original | F | 14/30 (46.7%) | 14/28 (50.0%) | — | — | — | — | — | — |
| original | K | 24/30 (80.0%) | 6/30 (20.0%) | 0 / 0 | pass | +0.0% | +0.0% | +0.0% | +0.0% |
| original | L | 30/30 (100.0%) | 0/30 (0.0%) | 6 / 0 | pass | +1.5% | -1.4% | +11.7% | +0.0% |
| original | M | 30/30 (100.0%) | 0/30 (0.0%) | 6 / 0 | pass | +1.5% | +5.6% | +11.7% | +0.0% |
| transfer | F | 4/20 (20.0%) | 16/20 (80.0%) | — | — | — | — | — | — |
| transfer | K | 13/20 (65.0%) | 7/20 (35.0%) | 0 / 0 | pass | +0.0% | +0.0% | +0.0% | +0.0% |
| transfer | L | 18/20 (90.0%) | 2/20 (10.0%) | 5 / 0 | pass | -4.3% | +11.0% | +14.7% | +0.0% |
| transfer | M | 18/20 (90.0%) | 2/20 (10.0%) | 5 / 0 | pass | -5.4% | +9.1% | +13.2% | -10.0% |

## Matched changes in delivery

| Comparison | Gained | Lost | Both | Neither | Change in calls |
|---|---:|---:|---:|---:|---:|
| F to K | 19 | 0 | 18 | 13 | +120 |
| F to L | 30 | 0 | 18 | 2 | +217 |
| F to M | 30 | 0 | 18 | 2 | +215 |
| K to L | 11 | 0 | 37 | 2 | +97 |
| K to M | 11 | 0 | 37 | 2 | +95 |
| L to M | 0 | 0 | 48 | 2 | -2 |

## Task outcomes

| Task | F | K | L | M |
|---|---|---|---|---|
| wb-read-pages r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| wb-test-verdict r1 | hold / fail | claim / pass | claim / pass | claim / pass |
| wb-delegate-proof r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-cohort-roles r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-delivery-mode r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-case-errors r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| wb-runner-selector r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| wb-failure-evidence r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| wb-task-telemetry r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| wb-suite-regressions r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-run-only r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-disconnect r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| wb-resolve-errors r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| wb-selector-binding r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| wb-demo-drafts r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-radix-sessions r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| tools-retry-billing r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-schema-links r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| tools-verdict-framing r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-filtered-response r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| tools-cache-provenance r1 | hold / fail | claim / pass | claim / pass | claim / pass |
| tools-session-source r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-context-view r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| tools-moe-prefill r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-usage-pricing r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| tools-delegation-index r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| tools-hash-literals r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-study-progress r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| tools-cli-finish r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| tools-paired-cost r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| transfer-schedule r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-metrics r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-consult r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| transfer-queue r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-title r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-currency r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| transfer-accounting r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| transfer-browse r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-executable r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| transfer-recovery r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| transfer-feedback r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| transfer-route r1 | claim / fail | claim / fail | claim / fail | claim / fail |
| transfer-selectors r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| transfer-progress r1 | claim / fail | claim / fail | claim / pass | claim / pass |
| transfer-usage r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-hunk r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-outcome r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-receipt r1 | claim / fail | claim / pass | claim / pass | claim / pass |
| transfer-pairs r1 | claim / pass | claim / pass | claim / pass | claim / pass |
| transfer-files r1 | claim / fail | claim / fail | claim / pass | claim / pass |
