# SpecHarness

**A local workspace for coding agents.**

[Quick start](#quick-start) · [User guide](docs/guide.md) · [Study results](benchmarks/specharness_live/recorded/2026-12-15/README.md) · [Downloads](#downloads) · [简体中文](README.zh-CN.md)

Attach a project, ask for a change and review the diff before the agent writes it. SpecHarness chooses a model for each step. Open the run trace to see what triggered a review, which tools ran and how much each call cost.

![A new chat with a project picker, task templates and routing preferences](assets/specharness-workbench.png)

## Quick start

Run the latest workspace from source with [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/lcxyalcx/SpecHarness.git
cd SpecHarness
uv sync --locked --python 3.11
uv run --locked specharness
```

Open [localhost](http://127.0.0.1:18765/) and choose **Chat → Offline demo**. Step through a seven-step repair in a temporary project. The demo uses scripted responses and simulated prices. No API key is required.

To work on your own code, connect two Chat Completions models in **Model settings**. Select **Attach project** in a new chat and try a request like this one.

> Find out why the parser drops empty fields. Show me a failing test, make the smallest fix and run the tests again.

Only attach folders you trust. The workspace runs on your machine. Live providers may receive prompts, file contents and tool results. Approved tests execute local code. [Set up models and permissions](docs/guide.md#connect-your-models)

## How a step gets routed

A file lookup and a risky edit can happen in the same conversation. The agent can switch models between them, even within a delegated task.

| Route | What happens |
| --- | --- |
| **Small model** | The small model handles a routine step, such as reading a file. The gateway checks the tool arguments. |
| **Review** | The small model drafts a response. A larger model checks selected sections and can accept them, repair them or take over. This is the Draft-Verifier path. |
| **Takeover** | The large model handles the step directly when the action is risky, tools fail repeatedly or the agent lacks evidence. |

Choose **Balanced**, **Quality** or **Economy** before sending the first message. Review file changes and test commands as they come up. **Outputs** keeps proposed changes, actual writes and test results separate. An edit after a passing test calls for another test run.

![The offline replay stops at a review that corrected the implementation of triple](assets/specharness-replay.png)

Replay a step in **Run history** without executing it again. Use **Overview** to [inspect routing activity](assets/specharness-routing.png) across runs.

## When does switching models help?

We tested four routing strategies on the same 12 file investigations, with two rounds per strategy. A correct answer needed evidence from every required file. Some agents used their last step to read the right file and never reported what they found.

We added an optional summary step with tools disabled and kept the same 12-call limit. Across all four strategies, missing evidence fell from **12 trials to 1**, and passes rose from **79/96 to 90/96**. These were repeated synthetic tasks, and model responses varied between runs.

| Strategy with the extra summary | Passed | Estimated cost per pass | Mean time |
| --- | ---: | ---: | ---: |
| Fixed per subagent | 23/24 | $0.00809 | 11.33 s |
| Adaptive | 22/24 | $0.00869 | 11.10 s |
| Small only | 23/24 | $0.00200 | 9.40 s |
| Large only | 22/24 | $0.01065 | 7.64 s |

On these tasks, switching models mid-task cost 7.4% more per pass than keeping one model per subagent and passed one fewer trial. The first change worth testing was giving the agent time to return evidence. For a new workload, compare against a single-model baseline before enabling more reviews.

Open **Overview → Compare strategies → View study** to inspect the paired outcomes. The [study notes and records](benchmarks/specharness_live/recorded/2026-12-15/README.md) include per-task changes, failures and a separate 40-task coding study. Reading the records makes no API calls.

![Comparison of adaptive routing and a fixed model per subagent](assets/specharness-measured.png)

## Terminal and API

With the workspace running, open a second terminal in the repository root.

```sh
uv run --locked specharness run --headless --project . "Find the CLI entry point and cite the file."
```

The local gateway also accepts `POST /v1/chat/completions` with model `specharness`. Your client keeps the conversation history, checks permissions and runs approved tools. [Connect a client](docs/guide.md#use-a-terminal-or-api-client)

To run [five scripted tasks under three strategies](assets/specharness-evaluation.png) or compare recorded sessions from a [paired manifest](docs/paired-evaluation.md), use the commands below. Import the JSON in **Compare strategies**. The [guide](docs/guide.md#compare-strategies) covers separate, billable live runs.

```sh
uv run --locked specharness lab --json
uv run --locked specharness compare manifest.json --json
```

## Downloads

The [v0.3.1 release][release] predates the workspace shown above. Use [the source instructions](#quick-start) for the latest interface, replay and study viewer.

| System | Archive | Start after extracting |
| --- | --- | --- |
| Windows | [x64][windows] | Open `SpecHarness.exe` |
| macOS | [Apple silicon][mac-arm64] · [Intel][mac-x64] | Run `./SpecHarness` |
| Linux | [x64][linux-x64] · [ARM64][linux-arm64] | Run `./SpecHarness` |

[Python 3.10+ wheel][wheel] · [Source package][sdist] · [Source ZIP][source] · [SHA-256 checksums][checksums]

## Development

After setup, run `uv run --offline --locked pytest -q`. Optional integrations require their own dependencies. To build a portable archive for your platform, run `.\packaging\windows\build.ps1` from PowerShell or `bash packaging/unix/build.sh` on macOS or Linux. Both write to `outputs/product/` by default.

SpecHarness builds on [SpecAgent's research and open-source implementation](README.SpecAgent.md) of model collaboration. The workspace bundles Source Serif 4 for offline use.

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
