# Should a subagent switch models mid-task?

[简体中文](README.zh-CN.md) · [Project home](../../../../README.md) · [Open the study in SpecHarness](../../../../docs/guide.md#compare-strategies)

**Recorded on December 15, 2026.** On 12 synthetic file investigations, Adaptive passed fewer trials and cost more per pass than Fixed per subagent in both versions. The clearest problem was getting evidence back to the parent. After we allowed a final summary, **missing evidence fell from 12 trials to 1** and **passes rose from 79/96 to 90/96** across four strategies.

For teams building read-only agents that must justify their answers, check whether the agent can report what it found before paying for more model reviews. These runs used real models on a small, repeated task set. They measure workflow behavior under a call limit. They cannot tell you which model will work best on your repositories.

In **Overview → Compare strategies → View study**, switch between **Six steps** and **Extra summary** to inspect the same tasks. Viewing the records makes no model calls.

![Extra summary results comparing Adaptive with Fixed per subagent on matching tasks](../../../../assets/specharness-measured.png)

## What counted as a pass?

A parent agent assigned a read-only investigation to a subagent. The final answer had to match the expected value **and type** in the required JSON format. One successful subagent run also had to return the full contents of every required file as evidence. A correct guess failed, as did complete evidence with a wrong answer.

Each strategy ran the same 12 tasks twice, for 24 trials per strategy in each version. We used `gpt-4.1-mini-2025-04-14` and `gpt-4.1-2025-04-14`.

- **Fixed per subagent** used the small model for a `routine` assignment and the large model for a `critical` one. The parent chose the label when delegating. The subagent kept that model for the entire assignment.
- **Adaptive** used the same routing policy for the parent, then chose at each subagent step whether to use the small model, the large model or a review.
- **Small only** and **Large only** each used one model throughout, including for the parent.

All costs below use standard input and output rates in USD, including failed trials. Cost per pass divides total cost by passes. Mean time includes every trial. The ledgers also record estimates with reported cache discounts. Only the provider can confirm the bill.

## Six steps vs. an extra summary

In [v2](https://github.com/lcxyalcx/SpecHarness/tree/7b2dfbbdfa54c638884628a4a6f89b47be1ebc69), a subagent had six steps to investigate **and** report. If it read the last file on step six, it could no longer send its findings back. Missing evidence accounted for 12 of 17 failures, all on four tasks that required multiple files. All 12 used six steps, but so did 10 passing trials. The v2 logs omit tool names, so step counts alone cannot identify why a trial failed.

In **v3**, if step six gathered new evidence and the investigation had read nonempty file contents, the subagent could take one extra step to summarize without tools. The same **12-call limit** still covered the parent, subagent, summary and reviews. An extra call could leave the parent unable to answer.

| Six steps · v2 | Passed | Missing evidence | Wrong answer or format¹ | Total | Per pass | Mean time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed per subagent | 22/24 | 2 | 0 | $0.16590 | $0.00754 | 13.91 s |
| Adaptive | 20/24 | 3 | 1 | $0.18955 | $0.00948 | 13.76 s |
| Small only | 20/24 | 2 | 2 | $0.04454 | $0.00223 | 12.25 s |
| Large only | 17/24 | 5 | 2 | $0.20724 | $0.01219 | 7.68 s |

| Extra summary · v3 | Passed | Missing evidence | Wrong answer or format¹ | Total | Per pass | Mean time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed per subagent | 23/24 | 0 | 1 | $0.18607 | $0.00809 | 11.33 s |
| Adaptive | 22/24 | 0 | 2 | $0.19120 | $0.00869 | 11.10 s |
| Small only | 23/24 | 0 | 1 | $0.04598 | $0.00200 | 9.40 s |
| Large only | 22/24 | 1 | 1 | $0.23435 | $0.01065 | 7.64 s |

¹ Only trials with complete evidence count in this column. Totals and per-pass costs are rounded independently.

**Which baseline matters?** In v3, Adaptive matched Large only on passes at 18.4% less per pass but took 45.3% longer on average. Against Fixed per subagent, Adaptive passed one fewer trial and cost 7.4% more per pass. Small only tied for the most passes at the lowest cost. Keep it in the comparison when deciding whether to add routing.

| Adaptive vs. Fixed per subagent | Both passed | Only Adaptive | Only Fixed | Both failed | Adaptive cost per pass vs. Fixed |
| --- | ---: | ---: | ---: | ---: | ---: |
| v2 | 19 | 1 | 3 | 1 | +25.7% |
| v3 | 21 | 1 | 2 | 0 | +7.4% |

The parent assigned different complexity labels in 4 of 24 v2 pairs and 2 of 24 v3 pairs. Check `delegate_complexity` in the subagent steps because trial summaries can omit it when evidence is missing. These pairs compare complete workflows. They cannot isolate the effect of a single model switch.

### Did the extra summary explain all 11 additional passes?

Before reviewing v3, we chose to match trials by task, round and strategy, verify task hashes and keep every trial. We tracked missing evidence and passes first, then summary use, call limits, cost and time. Both batches used the same grading rules and models, with temperature set to zero, four workers and up to 1,024 output tokens per call.

| v2 → v3 | Failed → passed | Passed → failed | Passed with extra summary / used it |
| --- | ---: | ---: | ---: |
| Fixed per subagent | 2 | 1 | 5/5 |
| Adaptive | 3 | 1 | 1/1 |
| Small only | 3 | 0 | 2/2 |
| Large only | 6 | 1 | 5/5 |
| **Total** | **14** | **3** | **13/13** |

Of the 13 trials that used the extra summary, eight had lacked evidence in v2 and five had already passed. The other four v2 trials with missing evidence passed without using the extra summary. On `window-boundary`, Adaptive regressed to an invalid reply in round one and recovered in round two. Neither round used the extra summary.

Total calls went from 743 to 765, estimated cost from $0.6072 to $0.6576 and mean time from 11.90 s to 9.87 s. One v3 trial used all 12 calls. Neither batch had a trial stop because of the cap. The batches ran sequentially. Agents can change plans, and network latency and local load vary. The retest helps diagnose regressions, but attributing the entire gain or speedup to the summary would overstate the evidence.

[Paired changes](comparison.md) · [Study design](../../../../docs/delegation-study.md) · [Scoring and reports](../../../../docs/study-report.md)

- **v2** · [Report](delegated/report.md) · [Manifest](delegated/manifest.json) · [Trials and steps](delegated/rows.jsonl) · [Usage ledger](delegated/ledger.jsonl) · [Importable JSON](../../../../src/specharness/static/delegated-study.json)
- **v3** · [Report](delegated-v3/report.md) · [Manifest](delegated-v3/manifest.json) · [Trials and steps](delegated-v3/rows.jsonl) · [Usage ledger](delegated-v3/ledger.jsonl) · [Importable JSON](../../../../src/specharness/static/delegated-study-v3.json)

## Where would extra checks help a coding agent?

In a separate study with the same model snapshots, OpenCode 2.3.2 ran 40 synthetic Python tasks once per strategy, for 120 trials. Each trial started from identical files in a fresh temporary project. A pass required a normal exit and all hidden tests to pass. An external process ran the tests after the agent finished. This study did not test the extra summary.

| Task category · 5 tasks each | Small only | Adaptive | Large only | Failed checks involved |
| --- | ---: | ---: | ---: | --- |
| Fix a bug | 5 | 5 | 5 | — |
| Implement a specification | 5 | 4 | 5 | End of a page range |
| Change an existing contract | 5 | 5 | 5 | — |
| Reject invalid input | 4 | 4 | 5 | Invalid port numbers |
| Extract a new entry point | 5 | 5 | 5 | — |
| Align behavior across modules | 3 | 4 | 4 | Weekday abbreviations and null handling |
| Extend behavior compatibly | 5 | 5 | 5 | — |
| Roll back on failure | 5 | 5 | 5 | — |
| **Passed** | **37/40** | **37/40** | **39/40** | |
| **Total cost** | **$0.13825** | **$0.23805** | **$0.64462** | |
| **Cost per pass** | **$0.00374** | **$0.00643** | **$0.01653** | |

Small only was cheapest in all five categories where every strategy passed every task. For example, the five bug fixes cost $0.01454 with Small only, $0.02518 with Adaptive and $0.07343 with Large only. Five tasks per category leave little room to generalize.

On `blank-text`, both modules had to raise `ValueError` for `None`. All three strategies failed `test_rejects_none`. For teams maintaining shared contracts, a useful next experiment is to compare writing and running explicit boundary checks against adding model review alone. Use fresh cases and real user tasks before changing defaults.

[Costs, timings and paired results](coding/task-types.md) · [Plan](coding/plan.json) · [Trials](coding/runs.jsonl) · [Usage ledger](coding/ledger.jsonl) · [Failed checks](coding/failed-checks.json) · [Coding study design](../../../../docs/coding-study.md)

The failure records retain the task, strategy, check name and outcome from `unittest`. As in the read-only study, network latency and local load affect timings. You can verify them against the test names and failure counts. Generated patches and tracebacks were not retained, so the records cannot establish the exact code defect.

## Verify the records offline

From the repository root with dependencies already cached, run the following in a POSIX shell. The tests reconcile all 312 trial records with their ledgers and rebuild the reports in memory. The second command prints the paired comparison. Neither command contacts a model.

```sh
study=benchmarks/specharness_live/recorded/2026-12-15
uv run --offline --locked python -m pytest -q tests/specharness/test_recorded_receipts.py
uv run --offline --locked python benchmarks/specharness_live/compare_delegation.py "$study/delegated" "$study/delegated-v3"
```

[PowerShell instructions](../../../../docs/study-report.md#离线复算已发布的两批数据) · [Receipt checks](../../../../tests/specharness/test_recorded_receipts.py)
