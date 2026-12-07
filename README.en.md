# SpecHarness

[简体中文](README.md) · **English**

SpecHarness is a local chat and coding workbench. Connect a small model and a large model to ask questions, explore a project, and edit code in your browser. SpecHarness chooses a model for each step and logs the choice, escalation reason, and estimated cost.

[📦 Download v0.3.1][release] · [🐍 Python wheel][wheel] · [📖 User guide (Chinese)](docs/specharness.md)

![SpecHarness routing overview showing direct small-model output, large-model review, and large-model takeover](assets/specharness-routing.png)

*Offline demo · Four weeks of simulated runs, with the last seven days in the heatmap.*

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

To compare your own models on the same tasks, save the endpoints and token prices first. The live run makes billable API calls. For endpoints that require authentication, provide the keys through the environment variables named in your settings.

```console
specharness lab --live --rounds 1 --json
```

The Lab targets are **86% task success**, a **27% reduction in mean end-to-end time**, and a **75.1% reduction in API cost per successful task**. Both reductions use the large-model-only runs on the same tasks as the baseline. Cost includes calls from failed trials. Add `--require-lab-targets` to the live command to check the targets against complete paired data. [Metrics and historical results (Chinese)](docs/specharness.md#specagent-lab)

## 🛠️ Run from source

Clone the repository or extract the source ZIP, then run these commands from the directory containing `pyproject.toml`.

```console
uv sync --locked --python 3.11.16
uv run --locked specharness
uv run --locked pytest -q tests/specharness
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
