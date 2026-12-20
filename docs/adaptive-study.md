# Adaptive checks and paired evaluation

[简体中文](adaptive-study.zh-CN.md) · [User guide](guide.md) · [Offline results](../benchmarks/specharness_live/recorded/adaptive-v1/report.md)

## What changes in a chat

Attach a trusted Python project and leave **Auto-check code → Auto** enabled. New chats use **Adaptive checks**. Choose **Balanced**, **Economy** or **Quality** before the first message. To pin an existing strategy, expand **Adaptive checks → Advanced strategy** and select F through M. Standard mode uses project tests alone and keeps F.

For a bug fix, the agent first tries to reproduce the defect. After editing, the independent examples, named tests and project suite must pass. The workbench then chooses how much more evidence to collect. Open **Outputs → Checks** to see the decision, the reasons and the test history.

| First matching condition | Economy | Balanced | Quality |
| --- | --- | --- | --- |
| High risk or weak evidence | Coverage | Coverage | Coverage |
| Multiple criteria, a compound request or skipped project tests | Probe | Coverage | Coverage |
| A reproduced fix with sufficient evidence | Base | Probe | Coverage |
| Other localized changes with sufficient evidence | Base | Base | Coverage |

- **Base** finishes with the verified results already in hand.
- **Probe** asks the large model for one to three new examples in a separate context. Review and approve the new test script.
- **Coverage** first asks the large model to map behaviors to tests, then probes each gap or the highest-risk covered behavior. Unclear expectations, more than three gaps or invalid evidence block delivery.

The [local decision rule](../src/specharness/adaptive.py) uses the request, checklist and host observations. Escalation signals include migrations, broad changes, sensitive operations, edits to multiple Python source files, prior repairs, extra reproduction attempts, a fallback checklist or fewer than two distinct inputs for any criterion. Language cues are heuristic. A model can still omit a behavior. Review proposed assertions before running them.

All three depths use stall detection, diagnosis and replanning. The decision freezes on the first green run. A failed probe must pass again alongside the original checks after any further edit. All checks share two repair attempts. Edits, new scripts and checkpoint restoration retain their own approvals. Model calls can incur charges.

With the local workspace running, use the CLI in a trusted project.

```sh
specharness run --project . --checks auto --recovery adaptive --policy balanced "Fix CSV parsing so a trailing comma preserves the empty field."
```

For HTTP, set `policy` to `balanced`, `cost` or `quality` when creating the chat. Send `acceptance: true`, `acceptance_mode: "auto"` and `recovery_policy: "adaptive"` with the message. The acceptance event's `adaptive` object records `preference`, `level` and `reasons`. A pending decision means the initial checks have yet to pass. CLI and HTTP callers omitting the recovery policy retain F. The older `--checks adaptive` controls additional reproduction attempts before editing.

## Compare four strategies

The [runner](../benchmarks/specharness_live/run_adaptive_study.py) uses 50 isolated Python defects from this repository, including 29 historical and 21 reconstructed starting points. [Task provenance and external checks](engineering-study.md)

| Arm | Verification | Model selection |
| --- | --- | --- |
| `F` | Original checks and up to two repairs | Workbench routing |
| `L` | Recovery plus a coverage map and targeted probes | Workbench routing |
| `adaptive` | Adaptive checks with Balanced | Workbench routing |
| `strong` | Adaptive checks with Balanced | Large model for every call, including planning and verification |

Compare adaptive with L to assess verification depth. Compare adaptive with strong to assess routing under the same verification rule. Model outputs can affect later decisions. F also differs in failure recovery.

Run from the repository root with locked dependencies installed. Use a new output directory for each run. The first command runs all 200 trials locally. The second rebuilds the reports from the saved plan and trial rows.

```sh
uv run --offline --locked python benchmarks/specharness_live/run_adaptive_study.py outputs/adaptive-demo
uv run --offline --locked python benchmarks/specharness_live/report_recovery_study.py outputs/adaptive-demo
```

Each task and round uses fresh projects, rotating policy order and the same external checks. An effective delivery requires both a completion claim and all hidden checks passing. False claims are divided by all completion claims. Cost per delivery includes failures. P95 includes approval waits and excludes the external judge. Only complete matched blocks contribute to comparisons. Total charges include interrupted work.

The [archived run](../benchmarks/specharness_live/recorded/adaptive-v1/report.md) uses real edits and test execution with scripted model replies, approvals, token estimates and prices. All 50 requests are bug fixes. These results test the workflow. Model quality, actual billing, user wait time and performance on other projects require live evidence.

Open **Overview → Compare strategies → Import JSON** and select the [archived report](../benchmarks/specharness_live/recorded/adaptive-v1/report.json) or your own `report.json`. Expand **Verification depth and model calls** to see the mix of checks and model usage. The workspace labels imported results as unverified and processes them locally.

![The four matched strategies and verification depths in the offline report](../assets/specharness-adaptive-study.png)

### What happened in the offline run

Adaptive checks delivered the same 48 fixes as L and the large-model-only arm. They mapped coverage on 46 tasks and added independent probes without a map on four. This saved four model calls relative to L (534 versus 538) with the same 386 simulated approvals. Every task was a bug fix, so Balanced always ran a probe. The [workflow tests](../tests/specharness/test_coverage.py) also exercise the base path on a localized change.

All three arms missed the same two cases. `transfer-accounting` omitted accounting when a stop signal was already present. `transfer-route` missed long, medium-complexity migrations. Both failures passed every behavior the scripted planner listed. The external judge caught the omissions. Running other tests concurrently during the rehearsal also affects local timings.

## Optional paid pilot

Run in an isolated, trusted environment. Live trials send prompts, code and tool results to the configured providers and execute generated Python locally. Set `SPECHARNESS_CONFIG` to the path of a trusted workbench configuration with both model IDs, positive input and output prices per million tokens and the correct credential environment variables. Set those variables outside the repository. Remote providers require HTTPS.

```sh
uv run --locked python benchmarks/specharness_live/run_adaptive_study.py outputs/adaptive-live --live --config "$SPECHARNESS_CONFIG" --budget-usd 3 --cases wb-runner-selector transfer-currency --arms F L adaptive strong --rounds 1
```

This example requests eight trials. Select at least two arms and one to five rounds. Use `--list-cases` to see task IDs. Live mode requires an explicit case list, configuration, budget and interactive terminal. Each edit, restore, test and external judge needs approval. Only `core/target.py` is editable. Use OS isolation for untrusted code.

The estimated budget applies to the entire run, up to USD 30. Each trial allows up to 40 model calls with up to 4,096 output tokens per call. Reservations use configured prices and token estimates. Set provider-side limits to control actual charges. On a refusal, insufficient funds or missing usage, review `plan.json`, `runs.jsonl`, `ledger.jsonl` and `report.json` before starting another run. `uv --offline` only controls dependency access. Omit `--live` and all provider options for a scripted run.
