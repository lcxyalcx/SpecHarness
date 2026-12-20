# SpecHarness

**English** · [简体中文](README.zh-CN.md)

**SpecHarness is a local workspace for coding agents.** Watch a small model draft a change and a large model review selected edits. Approve the diff, then see whether the tests that reproduced the bug now pass.

[🚀 Quick start](#quick-start) · [🧭 Routing](#routing) · [📖 User guide](docs/guide.md) · [📊 Study results](benchmarks/specharness_live/recorded/2026-12-15/README.md) · [📦 Downloads](#downloads)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/specharness-replay.png">
  <img alt="Offline replay from reading the tests to correcting triple(n) and running the suite" src="assets/specharness-demo.webp" width="100%">
</picture>

**10 seconds from the offline demo.** The reviewer keeps `double(n)` and changes just one line in `triple(n)`. [Inspect the code change in a still image](assets/specharness-replay.png)

<a name="quick-start"></a>

## 🚀 Quick start

Run the current workspace from source with [uv](https://docs.astral.sh/uv/). The published v0.3.1 packages predate the interface shown here.

```sh
git clone https://github.com/lcxyalcx/SpecHarness.git
cd SpecHarness
uv sync --locked --python 3.11
uv run --locked specharness
```

Open [the workspace](http://127.0.0.1:18765/) and choose **Chat → Offline demo**. The seven-step demo uses scripted responses, simulated prices and a temporary project. You can try it without an API key. English is the default. Select **中文** in the navigation bar to switch languages.

🎬 **Select step 2** to compare the draft with the reviewer’s correction. Jump to **step 5** for the test result. With a step selected, use ← and → to move through the replay. The player starts paused when your device requests reduced motion.

## 🗂️ Work on your own project

New workspaces start with `gpt-5.4-mini` for drafts and `gpt-5.4` for review and takeover. Both default to `reasoning_effort=none`, as [Chat Completions tool calls require](https://developers.openai.com/api/docs/guides/migrate-to-responses). Saved settings take precedence.

**Using GPT-6?** If your gateway translates Chat Completions tool calls to the [Responses API](https://developers.openai.com/api/docs/guides/deployment-checklist), try `gpt-6.1-terra` for drafts and `gpt-6.3-astra` for review. Use the gateway’s base URL and model IDs.

1. **Connect two models.** In **Model settings**, enter the base URL and model ID for each Chat Completions endpoint. Set credentials as needed, then choose **Save settings** and **Test connection**. Enter token prices to see cost estimates.
2. **Give the agent a task.** In **New chat**, choose **Attach project** and select a trusted folder. Pick **Balanced**, **Quality** or **Economy** before sending the first message. You can start from **Templates** or write your own request.
3. **Check the change.** Open **Pending** to inspect a proposed diff or test command. Review every edit. You can allow repeat tests for one task. In **Outputs**, compare the proposed changes with the actual writes and test results. If the agent edits a file after a passing test, it needs to run the tests again.
4. **Review the outcome.** Open **Run trace → View full run → Replay steps** to inspect model calls without repeating any actions. In **Outputs → Feedback & export**, rate the result or download a chat summary.

Try giving the agent a testable request.

> Fix the CSV parser. Keep the empty field in `a,,c` and preserve the trailing field in `a,b,`. Verify both with pytest.

![Scripted workspace with a draft CSV request and other tasks running, waiting for approval and queued](assets/specharness-workbench.png)

### From bug report to verified change

**Auto-check code → Auto** is on by default for project chats. An independent agent turns up to eight requirements into Python tests for normal inputs, boundaries, invalid inputs and behavior to preserve. For a bug fix it runs the tests before editing. If a bug does not reproduce, the agent can add counterexamples once. If the evidence is still missing, the workbench asks for a failing example before coding.

Open **Outputs → Checks** to compare each scenario before and after edits. The workbench can try two repairs. A single failing assertion keeps normal routing when the project suite passes and no behavior regressed. Multiple failed scenarios, regressions, execution errors or a second repair trigger the large model. [Check modes](docs/guide.md#automatic-acceptance-checks) · [CSV example](assets/specharness-acceptance.png) · [Earlier four-arm study](docs/delivery-ablation.md)

In this scripted CSV example, the first two checks missed the bug. The added counterexample failed on the original code and passed after the second repair.

![Scripted CSV example with the added counterexample and both repair decisions](assets/specharness-scenarios.png)

### When a repair stalls

With independent checks enabled on a project, open **Strategy · F**. The default **F** allows two repairs. **G** hands a stalled repair back to you. **H** asks an independent agent for a diagnosis. **I** also proposes a different plan. If a repair breaks working behavior without fixing a failure, I can offer to undo that repair. Review the diff and approve it separately. This requires a verified edit to a single existing Python file by the built-in tools. Diagnosis and planning can add model charges.

<details>
<summary>See how a CSV fix recovers after breaking a second check</summary>

![Scripted CSV report showing a regression, an approved restore, an independent diagnosis and a verified second repair](assets/specharness-recovery.png)

</details>

### Challenge a fix after the original tests pass

Choose **J** to add pre-delivery checks to F, or **K** to combine them with I’s recovery. An independent agent uses the request and original tests to propose up to three new inputs. Review the new script before it runs. If an assertion fails, the workbench reruns the original tests and the same probes after repairs. The two-repair limit still applies. When an expectation is unclear, the report asks for clarification.

In this scripted example, every 25 units spent should earn one voucher. The first edit passed at 25 but awarded only one voucher at 50. Expand the check to see the assertion and the result after repair.

![The voucher check at 50 changes from failed to passed alongside the original test results](assets/specharness-challenge.png)

### Which requirement still needs a test?

Choose **L** to map the request to individual behaviors and test the gaps. **M** can reuse the original results when every behavior is covered and low risk, every criterion has at least two tests with distinct inputs, and no repair was needed. Both keep K’s recovery policy. Coverage analysis adds a model call.

In this scripted example, a file-based selector passed, but a parameterized name without a path still selected the wrong runner. Open **Outputs → Checks** to inspect the missing behavior, the targeted example and its result after repair.

![Delivery report showing a missing pytest selector case, the failed assertion and the passing rerun](assets/specharness-coverage.png)

| In Chat | What you control |
| --- | --- |
| [Allow for this task](assets/specharness-approval.png) | Approve reruns of the same independent tests or project suite separately. Revoke future reruns at any time. File edits still require individual approval. |
| [Project notes](assets/specharness-notes.png) | Save a lesson from a completed report or add a note yourself. Opt in for the next coding turn. The independent verifier does not receive notes. |
| [Background tasks](assets/specharness-background.png) | Run up to three tasks across separate folders. Tasks in the same or nested folders queue in order. Open a pending approval or cancel a queued task here. |

With the workspace running, submit a task from a trusted Python project. The command prints a chat link. Keep the local service running to process the queue.

```sh
uv run --locked specharness run --background --project . --checks auto "Fix the CSV parser so it preserves empty fields."
```

The workspace runs on your machine. Live providers may receive prompts, file contents and tool results. Connection tests and live chats can incur charges. Approved tests run project code locally. [Model setup and permissions](docs/guide.md#connect-your-models)

<a name="routing"></a>

## 🧭 How a step gets routed

The main agent manages context, runs tools and tracks task state. Within the **SpecHarness Router**, **task-level routing** chooses the starting model for a new request. **Step-level routing** applies from the first step onward. Even when the small model starts, the large model can review its draft.

In **Overview**, select a route on the diagram or its bar to filter the activity heatmap. Select it again to see all steps.

![Seven steps split between four small-model calls, two reviews and one takeover](assets/specharness-routing.png)

<details>
<summary>Follow a request through both routing stages</summary>

```mermaid
flowchart TD
    user([User request]) --> agent[Main agent loop]
    agent -->|Classify on the first step| task
    agent -->|Later steps or skipped classification| step

    subgraph router["SpecHarness Router"]
        task["Task-level routing<br/>Local rules or small model<br/>Task type, complexity<br/>and estimated steps"]
        task -->|Start with the small or large model| step["Step-level routing<br/>Python rules weigh risk,<br/>tool results and evidence"]
    end

    step --> direct["Small model<br/>responds directly"]
    step --> draft["Small model<br/>drafts a response"]
    step --> takeover["Large model<br/>takes over"]
    draft --> review["Large model<br/>reviews the draft"]

    direct ---> decision["Return this step's decision<br/>to the main agent"]
    review --> decision
    takeover ---> decision

    decision --> tool[Run a tool]
    decision --> delegate[Delegate to a subagent]
    decision --> reply([Reply to the user])
    delegate --> sub["Read-only investigation<br/>Same router at each step"]
    tool --->|Tool result| context[Update context]
    sub -->|Findings and evidence| context
    context -->|Next step| agent
```

</details>

**Choosing the starting model.** By default, SpecHarness classifies the new request by task type, complexity and estimated step count. If the host marks the step as high risk, the router skips classification and sends it directly to the large model.

In **Model settings → Routing → Task routing**, choose **Local rules** (default), **Small model (LLM)** or **Off**. Local rules work in English and Chinese without an extra model call. The LLM option adds one potentially billable call per assessment and falls back to local rules if classification fails. [How to check the first step](docs/guide.md#choose-the-starting-model)

**Routing each step.** All three modes keep step-level routing active. The main agent adds tool results to its context, and the router chooses the next model without repeating task classification. For example, the large model can start a repository-wide refactor. Once a tool locates the relevant file, the small model can read it on the next step.

A subagent investigates files in a separate context using read-only tools. It skips task classification, uses the same step-level routing and returns its findings and evidence to the main agent.

| Route | What happens |
| --- | --- |
| **Small model** | The small model handles a routine step such as a file lookup. The gateway checks the tool arguments. |
| **Review** | The small model drafts a response. The large model checks selected sections and can accept them, correct them or take over the step. |
| **Takeover** | The large model can open a complex task or take over when an action is risky, tools fail repeatedly or the agent lacks evidence. |

**Balanced** follows the saved routing settings. **Quality** sends every draft section for review. **Economy** skips some optional reviews. All three keep the same approval requirements. [Preference details](docs/guide.md#make-and-verify-a-change)

## 📊 When does switching models help?

Open **Overview → Compare strategies → View study**. The viewer opens on **Six steps**. Choose **Extra summary** to see the results below. Both versions are bundled with the workspace and cost nothing to inspect. These runs predate task routing.

### Can a subagent return the evidence it found?

We ran 12 synthetic file investigations twice under each of four strategies with GPT-4.1 mini and GPT-4.1. A pass required a correct answer and evidence from every required file. Some subagents spent their last step reading the right file and never reported what they found.

When the sixth step gathered new evidence and the subagent had read file contents, we let it write one final summary without tools. The **12-call limit** per trial stayed the same. Across all four strategies, missing evidence fell from **12 trials to 1** and passes rose from **79/96 to 90/96**. Four cases that previously lacked evidence passed without using the extra summary. The two batches repeated the same tasks, so the summary alone cannot explain the change.

| Strategy with the extra summary | Passed | Estimated cost per pass | Mean time |
| --- | ---: | ---: | ---: |
| Fixed per subagent | 23/24 | $0.00809 | 11.33 s |
| Adaptive | 22/24 | $0.00869 | 11.10 s |
| Small only | 23/24 | $0.00200 | 9.40 s |
| Large only | 22/24 | $0.01065 | 7.64 s |

**Small only** tied for the most passes at the lowest cost. **Adaptive** passed one fewer trial than **Fixed per subagent** and cost 7.4% more per pass. Estimates include failed trials. Under **Paired outcomes**, select **Fixed wins** to inspect the two cases where only the fixed strategy passed. Select any cell in the matrix to inspect that pair of runs.

![Adaptive and Fixed per subagent compared on the same 24 task and round pairs](assets/specharness-measured.png)

### Did the code pass hidden tests?

A separate OpenCode study ran 40 synthetic Python tasks across eight categories. Small only and Adaptive each passed **37/40**. Large only passed **39/40**. All three missed a requirement to reject `None` on the same task.

The [paired coverage study](benchmarks/specharness_live/recorded/coverage-study-v1/report.md) runs 30 synthetic fixes and two permission controls under four policies. In this **scripted offline** run, 14/30 tasks passed hidden tests with independent checks alone and 23/30 with multiple scenarios and one optional round of counterexamples. One of 24 completion claims in the latter group was wrong. [Replaying that group with task approvals](benchmarks/specharness_live/recorded/task-grants-v1.json) reduced confirmations from 193 to 112, including the same 46 edits. These results describe the fixtures. [Run an offline replay or configure a paid model comparison](docs/guide.md#paired-coverage-study).

The [first-step routing experiment](docs/routing-ablation.md) compares `off`, `local` and `llm` on nine multi-file tasks and three controls. It keeps step-level routing fixed. Run the scripted rehearsal locally to check the setup before starting a paid study.

[Study design and results](benchmarks/specharness_live/recorded/2026-12-15/README.md) · [Paired changes](benchmarks/specharness_live/recorded/2026-12-15/comparison.md) · [Coding results by task type](benchmarks/specharness_live/recorded/2026-12-15/coding/task-types.md) · [Failed checks](benchmarks/specharness_live/recorded/2026-12-15/coding/failed-checks.json)

### What did requirement coverage catch?

The [50 engineering tasks](docs/engineering-study.md) use pinned functions from SpecHarness, SpecAgent and their evaluation tools. Twenty-nine start from historical code and 21 reconstruct a defect in a real function. In **200 scripted offline trials**, the workbench edited files and ran tests. Replies, risks, proposed changes, prices and approvals were simulated. All 148 hidden inputs were separate from the examples used by the agents.

| Strategy | Verified deliveries | False claims / claims | Simulated USD / delivery | Mean / P95 (s) | Approvals |
| --- | ---: | ---: | ---: | ---: | ---: |
| F · Original checks | 18/50 (36%) | 30/48 (62.5%) | 0.036621 | 1.54 / 2.77 | 226 |
| K · Recovery + challenge | 37/50 (74%) | 13/50 (26.0%) | 0.024798 | 2.29 / 3.27 | 342 |
| L · Targeted challenge | 48/50 (96%) | 2/50 (4.0%) | 0.024565 | 2.62 / 3.37 | 386 |
| M · Adaptive challenge | 48/50 (96%) | 2/50 (4.0%) | 0.024478 | 2.68 / 3.66 | 384 |

L and M each delivered **11 more correct fixes** than K, with 44 and 42 more approvals respectively. M reused evidence twice and saved two approvals relative to L. Both still missed cancellation during accounting and routing for long migration tasks. Timings include local approval handling and exclude the external judge.

On the original 30 tasks L and M tied on the selection criteria. The tie-break picked L. On the 20 new tasks it retained all 13 of K’s correct deliveries and added five. This rehearsal cannot establish live performance. **F remains the default.**

[Paired report](benchmarks/specharness_live/recorded/engineering-v2/report.md) · [Earlier F/I/J/K results](benchmarks/specharness_live/recorded/engineering-v1/report.md) · [Optional paid pilot and calibration](docs/guide.md#engineering-pilot)

Use a fresh output path.

```sh
uv run --offline --locked python benchmarks/specharness_live/audit_engineering_cases.py
uv run --offline --locked python benchmarks/specharness_live/run_engineering_study.py outputs/engineering-demo
```

### Which repairs recovered?

We ran F, G, H and I on [12 multi-file projects](benchmarks/specharness_live/recorded/recovery-study-v1/report.md) and [two historical SpecHarness defects](benchmarks/specharness_live/recorded/recovery-repo-v1/report.md) in separate matched sets. All 56 offline trials used the workbench, real files, independent checks and an external judge. Model replies, usage and approvals were scripted. Delivery requires both a completion claim and a clean hidden test run.

| Policy | Multi-file deliveries | False claims / claims | Simulated USD / delivery | Historical deliveries |
| --- | ---: | ---: | ---: | ---: |
| F · Standard repairs | 5/12 | 1/6 | $0.042762 | 1/2 |
| G · Detect stalls | 4/12 | 1/5 | $0.038179 | 1/2 |
| H · Add independent diagnosis | 7/12 | 1/8 | $0.035966 | 2/2 |
| I · Add replanning and restore | 10/12 | 1/11 | $0.027324 | 2/2 |

G stopped too early on `parking-pass`. I restored two checkpoints with simulated approval. All four policies missed `voucher-tiers`. The scripted fixes are predefined, so these outcomes cannot predict live model performance. [Protocol, safeguards and live commands](docs/recovery-study.md)

```sh
uv run --offline --locked python benchmarks/specharness_live/run_recovery_study.py outputs/recovery-demo
uv run --offline --locked python benchmarks/specharness_live/run_repo_recovery.py outputs/repo-replay
```

## 💻 Terminal and API

To try [five scripted tasks under three strategies](assets/specharness-evaluation.png), select **Run offline demo** in **Compare strategies** or run the command below. This checks routing behavior with simulated usage. The timings reflect your local machine.

```sh
uv run --locked specharness lab --json
```

To compare existing sessions, keep the workspace running and prepare a [paired manifest](docs/paired-evaluation.md) with the session IDs for each task. Run this in a second terminal. Save the output as UTF-8 JSON and open it with **Import JSON**.

```sh
uv run --locked specharness compare manifest.json --json
```

To send a live task to your configured models from the repository root, use the following command. A noninteractive run exits with code `2` if it needs approval.

```sh
uv run --locked specharness run --headless --project . "Find the CLI entry point and cite the file."
```

The gateway accepts `POST /v1/chat/completions` with model `specharness`. Your client maintains history, checks permissions and runs approved tools. [Client setup](docs/guide.md#use-a-terminal-or-api-client) · [Running a live comparison](docs/guide.md#compare-strategies)

<a name="downloads"></a>

## 📦 Downloads

The [v0.3.1 release][release] is available for the platforms below. For the latest workspace, follow the [source instructions](#quick-start).

| System | Archive | Start after extracting |
| --- | --- | --- |
| Windows | [x64][windows] | Open `SpecHarness.exe` |
| macOS | [Apple silicon][mac-arm64] · [Intel][mac-x64] | Run `./SpecHarness` |
| Linux | [x64][linux-x64] · [ARM64][linux-arm64] | Run `./SpecHarness` |

[Python 3.10+ wheel][wheel] · [Source package][sdist] · [Source ZIP][source] · [SHA-256 checksums][checksums]

## 🛠️ Development

After setup, run `uv run --offline --locked pytest -q`. Optional integrations require their own dependencies. To build a portable archive, run `.\packaging\windows\build.ps1` in PowerShell or `bash packaging/unix/build.sh` on macOS or Linux. Both write to `outputs/product/` by default.

SpecHarness builds on [SpecAgent's research and open-source implementation](README.SpecAgent.md) of model collaboration. The workspace bundles Literata for English and Noto Serif SC for Simplified Chinese. Code and logs use monospace fonts.

[MIT license](LICENSE) · [Third-party notices and font license](NOTICE)

[release]: https://github.com/lcxyalcx/SpecHarness/releases/tag/v0.3.1
[windows]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/SpecHarness-Windows-x64.zip
[mac-arm64]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/SpecHarness-macOS-arm64.tar.gz
[mac-x64]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/SpecHarness-macOS-x64.tar.gz
[linux-x64]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/SpecHarness-Linux-x64.tar.gz
[linux-arm64]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/SpecHarness-Linux-arm64.tar.gz
[wheel]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/specharness-0.3.1-py3-none-any.whl
[sdist]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/specharness-0.3.1.tar.gz
[source]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/SpecHarness-0.3.1-GitHub-source.zip
[checksums]: https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.1/SHA256SUMS.txt
