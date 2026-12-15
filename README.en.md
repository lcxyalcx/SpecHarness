# SpecHarness

[简体中文](README.md) · **English**

SpecHarness is a local chat and coding workbench. Connect a small model and a large model to ask questions, explore a project, and edit code in your browser. SpecHarness chooses a model for each step and logs the choice, escalation reason, and estimated cost.

[📦 Download v0.3.1][release] · [🐍 Python wheel][wheel] · [📖 User guide (Chinese)](docs/specharness.md)

**Choosing a version.** The downloads below are for v0.3.1. [Run the current source](#run-from-source) to try step playback in Chat, conversation outputs, local task templates, and paired evaluation in the browser. The source also includes changes to routing after tool failures and to project test recovery.

![SpecHarness replay in Chat with the large-model review route highlighted](assets/specharness-replay.png)

*Offline demo, step 2 of 7. The large model reviews and repairs one code segment.* [View the routing overview](assets/specharness-routing.png)

## 🚀 Get started

| Platform | Download | Launch |
| --- | --- | --- |
| Windows x64 | [Windows ZIP][windows] | Extract the ZIP and double-click `SpecHarness.exe`. |
| macOS | [Apple Silicon (arm64)][mac-arm64] · [Intel (x64)][mac-x64] | Extract the archive, open that directory in Terminal, and run `./SpecHarness`. |
| Linux | [x64][linux-x64] · [ARM64][linux-arm64] | Extract the archive, open that directory in a terminal, and run `./SpecHarness`. |

The workbench opens in your browser at [127.0.0.1:18765](http://127.0.0.1:18765/). You can also open that address yourself. Press `Ctrl+C` to stop an instance launched from a terminal.

The Linux archives are built on Ubuntu 22.04. The Python installation below is also available for other distributions.

**Python 3.10+** You can install the [wheel][wheel] on all three platforms. Activate a virtual environment and run these commands from your download directory.

```console
python -m pip install ./specharness-0.3.1-py3-none-any.whl
specharness
```

[Python source distribution][sdist] · [Source ZIP][source] · [SHA-256 checksums][checksums]

### First run

1. Open **Model Settings (模型配置)**. Enter the two Chat Completions-compatible endpoints, their model IDs, and any API keys they require. Save the settings and select **Test saved endpoint (测试已保存的端点)** to check the connection.
2. Send a message in **Chat (对话)**. To work on code, select **Bind project (绑定项目)** and review any approval requests for edits or tests in the conversation.
3. Open **Run History (运行记录)** to see the model, review decision, token usage, and estimated cost for each step.

To try routing before connecting a model, open **Routing Overview (调度总览)**, switch to **Offline Demo (离线演示)**, and select **Run Offline Demo (运行离线演示)**.

![SpecHarness project chat showing a subagent's findings, a test approval, and the test result](assets/specharness-workbench.png)

Existing clients can send requests to the local `POST /v1/chat/completions` endpoint with `specharness` as the model name. [User and integration guide (Chinese)](docs/specharness.md)

## Using the current source

1. Select **Offline Demo (离线演示)** in a new chat to step through the three routes. For an existing conversation, open **运行轨迹 → 查看完整记录 → 回放步骤**. Replaying recorded steps leaves tools idle. [Playback and filters](docs/specharness.md#查看调度总览)
2. Select **Task Templates (任务模板)** or enter `/templates` on its own and press Enter. Insert a template such as “Review changes” into the draft, then add file paths and acceptance criteria. Personal templates stay in browser storage for this site. [Manage and export templates](docs/templates.md)
3. Switch chats while tasks run. Filter by **Awaiting confirmation (待确认)** to review pending requests. Open **Outputs (产出)** to inspect code, tool results, and write receipts by turn. Approvals and writes appear separately. [Follow tasks and inspect outputs](docs/workbench.md)
4. If built-in project tests fail, find no tests, or skip every test, the workbench requests another check. Each affected runner must pass after the last write. Unresolved verification returns exit code 1 in `--headless` mode. [Routing and recovery](docs/routing.md)
5. In a new chat, choose **Quality first (质量优先)**, **Balanced (均衡)**, or **Cost first (成本优先)** below the message box. The first message locks the preference for that chat. **Outputs (产出)** shows approval, rejection, and stop counts and time spent waiting for confirmation. [Chat routing preferences and interventions](docs/chat-policy.md)
6. When a chat ends, open **产出 → 评价与导出** to record whether the task was solved, partially solved, or unsolved. You can select a reason and download a local de-identified JSON file with the assessment, routing preference, intervention counts, wait time, steps, and estimated cost. [Chat feedback and export](docs/chat-policy.md#评价与导出)

## 🧭 How models work together

- **Small model handles the step.** The small model usually handles file reads, edits with a clear target, and short answers backed by tool results. The gateway validates tool arguments and the output format.
- **Large model reviews the draft.** With Draft-Verifier, the small model drafts the step and the large model checks flagged actions or claims. The reviewer can accept the draft, repair part of it, or take over the step.
- **Large model takes over.** Critical steps, repeated tool failures, and subagent reports without usable evidence go directly to the large model. SpecHarness chooses again on the next step using the latest tool results.

The agent can delegate independent read-only investigations to subagents. The parent agent checks each report against the file evidence the subagent returns. A critical investigation starts on the large model, with a fresh model choice at each later step. Selective review uses strict JSON Schema by default. You can check support on the large-model endpoint from Model Settings. [Routing rules and review responses (Chinese)](docs/specharness.md#路由与局部修复)

## 🧪 Run an evaluation

Use the scripted models to exercise direct output, review, repair, takeover, and recovery after a failure.

```console
specharness lab --json
```

With the current source, save the command output as JSON and select **调度总览 → 配对评测 → 导入 JSON**, or run the same offline evaluation directly with **运行离线评测**. Each of five scripted tasks runs under three strategies. Costs use simulated token usage. Compare the adaptive or small-model-only group against the large-model baseline. Check individual outcomes, pair coverage, and the change after removing the slowest pair. [Browser evaluation](docs/evaluation.md)

[View the offline evaluation screenshot](assets/specharness-evaluation.png). It shows scripted data. Local timings cannot establish real model latency.

For existing runs, keep the workbench open and record each task's session IDs in a [paired manifest](docs/paired-evaluation.md). This command reads the saved results and produces an importable report.

```console
specharness compare manifest.json --json > report.json
```

To compare your own models on the same tasks, save the endpoints and token prices first. The live run makes billable API calls. For endpoints that require authentication, provide the keys through the environment variables named in your settings.

```console
specharness lab --live --rounds 1 --json
```

The Lab targets are **86% task success**, a **27% reduction in mean end-to-end time**, and a **75.1% reduction in API cost per successful task**. Both reductions use the large-model-only runs on the same tasks as the baseline. Cost includes calls from failed trials. Add `--require-lab-targets` to the live command to check the targets against complete paired data. [Metrics and historical results (Chinese)](docs/specharness.md#specagent-lab)

**Historical sample.** Across three rounds of five fixed coding tasks, the adaptive group succeeded in 7/15 trials and the large-model baseline in 8/15. Mean elapsed time fell by about 36.8%, or just 1.6% after excluding the slowest pair. The reduction in API cost per successful task rounded to 75.1%. The sample was sensitive to one slow pair and cannot establish how the current source performs on other tasks. [Historical evaluation protocol](benchmarks/specharness_live/README.md)

### Four-arm read-only delegation study

This separate study runs the same synthetic read-only tasks with fixed model selection per delegation, adaptive routing, large-model-only, and small-model-only. In the fixed group, the subagent keeps one model for each delegation while the parent agent still routes each step. Live runs make billable OpenAI API calls and require an explicit budget. [Tasks, scoring, and live runner](docs/delegation-study.md)

Open **调度总览 → 配对评测 → 查看实测结果** to explore the bundled OpenAI trial records without an API key. The original six-step workflow ran four strategies on 12 synthetic tasks twice. Fixed subagent selection passed 22 of 24 trials and adaptive routing passed 20. Select a paired outcome to inspect the cases where the strategies diverged. [Measurements and follow-up design](benchmarks/specharness_live/recorded/2026-12-15/README.md)

To examine your own results, generate a report offline from saved trial records, then open **调度总览 → 配对评测 → 导入 JSON**. The browser reads the file locally. Review matched-pair coverage for each metric, examine routes by worker, and filter outcomes by task type and diagnosis. [Generate and read a four-arm report](docs/study-report.md)

Select **允许收尾** for a second run with the same call limit and one optional tool-free summary after the last evidence-gathering step. Across the four arms, 90/96 trials passed versus 79/96 previously. Adaptive routing still passed one fewer trial than the fixed subagent baseline. These repeated fixtures are diagnostic. Changes in model behavior between runs can also affect the results. [Matched changes](benchmarks/specharness_live/recorded/2026-12-15/comparison.md) · [Workbench screenshot](assets/specharness-measured.png)

### Eight types of coding tasks

OpenCode ran 40 synthetic Python tasks under three strategies. All three passed every hidden test in five categories. For cross-module consistency, the small model, adaptive router and large model passed 3/5, 4/5 and 4/5 respectively. All three missed the same check for handling `None`. [Results by category](benchmarks/specharness_live/recorded/2026-12-15/coding/task-types.md) · [Failure analysis](benchmarks/specharness_live/recorded/2026-12-15/README.md) · [Run the study](docs/coding-study.md)

## Run from source

Use the current repository checkout and run these commands from the directory containing `pyproject.toml`. The downloadable release source ZIP is pinned to v0.3.1.

```console
uv sync --locked --python 3.11.16
uv run --locked specharness
```

Run the tests and offline Lab in a second terminal. Tests requiring optional dependencies may skip. Prefix other `specharness` commands with `uv run --locked` when the virtual environment is inactive.

```console
uv run --offline --locked pytest -q
uv run --offline --locked specharness lab --json
```

To build a Windows x64 distribution, run the PowerShell script.

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1
```

To build a portable archive for your current macOS or Linux platform and architecture, run the shell script.

```bash
bash packaging/unix/build.sh
```

Both scripts write to `outputs/product/` by default.

## Credits and license

SpecHarness builds on SpecAgent's research and open-source implementation of model collaboration. [Upstream project, paper, and benchmarks](README.SpecAgent.md) · [MIT License](LICENSE) · [Third-party notices](NOTICE)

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
