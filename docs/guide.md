# SpecHarness guide

Use SpecHarness to work on local files and see which model handled each step. The workspace runs locally. Your model providers may receive messages, file contents and tool results.

## Start the workspace

For the current interface, run these commands from the repository root with [uv](https://docs.astral.sh/uv/).

```sh
uv sync --locked --python 3.11
uv run --locked specharness
```

Open [the workspace](http://127.0.0.1:18765/) if needed. The service stores data in `~/.specharness` by default. Closing the tab leaves the service running. Press Ctrl+C in the terminal to stop it.

English is the default. Select **中文** or **English** in the navigation menu to switch. Copy unsent drafts before the page reloads.

Try **Chat → Offline demo** in a new conversation. It uses scripted replies in a temporary project. No API key or model calls are needed.

## Connect your models

1. Open **Model settings**. Enter a Chat Completions base URL and model ID for both **Small model** and **Large model**. They can share a provider.
2. Set API keys in the environment that starts SpecHarness. Enter only the variable names, such as `WEAK_MODEL_KEY` and `STRONG_MODEL_KEY`, in the environment fields. A **Temporary API key** takes precedence and stays in memory until restart or a URL change. Leave both fields empty for anonymous access.
3. Enter input and output prices in USD per million tokens for cost estimates. Leave unknown prices blank. Enter `0` for free usage.
4. Choose **Save settings**, then **Test connection** for each model. Tests and live chats can incur charges. The large model test also checks the review format. If strict JSON Schema fails, try **Routing → Standard with spot checks**, save and retest.

## Choose the starting model

Open **Model settings → Routing → Task routing**, choose a mode and select **Save settings**.

| Mode | `task_routing` | How the main agent starts a turn |
| --- | --- | --- |
| **Local rules** (default) | `local` | Checks the latest user message for English or Chinese task cues without an extra model call. |
| **Small model (LLM)** | `llm` | Sends the task text to your configured small model for classification. Each assessment adds one potentially billable request. If the request fails or the response is invalid, local rules take over. |
| **Off** | `off` | Skips the initial assessment and uses the existing step-by-step rules. |

For example, “Refactor the distributed scheduling architecture across the entire repository” can start on the large model. Expand the first step in **Run trace**. Under **Task assessment**, compare the task type, complexity and estimated steps with **Suggested start** and **Actual route**. A step that starts on the small model can still go to review. An LLM assessment appears separately as **Task classification** (`classify`).

The classifier sees up to 4,000 characters of the latest user text. It gets no earlier messages, file observations or tools. After saving **Small model (LLM)**, use **Test connection** for the small model to check both chat and the classification format. The format check makes an additional request.

An explicit route or a required escalation takes precedence. Tool results and subagent steps skip task classification. Later steps use the latest tool results to choose a model again. All modes keep the same approval and test requirements.

## Make and verify a change

Choose a preference below the draft before sending your first message. Start a new chat to change it.

| Preference | How review works |
| --- | --- |
| **Balanced** | Uses your settings. New installations review flagged sections by default. |
| **Quality** | The large model reviews every part of the small model's draft. |
| **Economy** | Length alone cannot trigger selective review. Standard review skips extra spot checks. |

SpecHarness chooses a model at each step. The large model can take over risky actions or respond to repeated tool failures. Extra reviews can take longer and cost more.

1. Choose **Attach project** and select a trusted folder. The assistant and read-only subagents can list and read files there. Install test dependencies in the project's `.venv`.
2. Give a concrete request, such as “Fix rounding for negative inputs, add a regression test and run pytest.” Or open **Templates** and choose **Insert into draft** to customize a prompt.
3. Review each proposed diff or test command before choosing **Allow action** or **Deny**. Tests execute project code on your machine.
4. Check **Outputs → Tools** for write receipts and test results. Each runner used that turn must finish successfully with at least one passing test. Rerun tests after a later edit or if tests failed, none ran or all were skipped.

Open **Run trace** for routing decisions, usage and estimated costs. Replay earlier steps in **Run history** without rerunning tools. After a task, use **Outputs → Feedback & export** to rate the outcome or download a de-identified summary.

### Automatic acceptance checks

Attach a trusted Python project. **Auto-check code** is on by default for both the built-in agent and OpenCode. Choose a mode or turn checks off before sending. General chat, read-only questions and requests just to run existing tests follow the usual flow.

| Workbench | `acceptance_mode` | How the workbench checks the change |
| --- | --- | --- |
| **Auto** (default) | `auto` | Uses **Before & after** for requests it identifies as bug fixes and **Independent** for other coding tasks. |
| **Standard** | `standard` | The coding agent reuses or adds a named project test for each requirement. |
| **Independent** | `independent` | A separate agent designs tests before coding. The workbench runs them after edits, then runs the project suite. |
| **Before & after** | `compare` | Also runs the same independent tests on the original project. Requires at least one bug to reproduce. |

**Review the plan.** One extra small-model call extracts up to eight requirements, with a local fallback. Split longer lists across messages. To require a particular test, name it in the request, for example `tests/test_csv.py::test_empty`. Choose pytest or unittest in the request, or let the workbench detect the runner. The full project suite and every matching instance of each required test must pass. Missing or skipped required tests remain unverified.

**Review each action.** In the two independent modes, the large model works in a separate context with the original request and read-only access to project files. The workbench freezes its unittest cases for the turn. Check the command and source in each approval prompt. Each file edit, independent run and full suite run needs separate approval, including reruns during up to two repair rounds. Denying an action or stopping ends automatic repair. Model calls can incur charges. Approved tests execute project code on your machine, even when the test file lives outside the project.

**Read the evidence.** In **Before & after**, each fix needs an assertion failure before edits and a pass afterward. An initial pass, skip or execution error cannot establish reproduction. Tests for behavior to preserve must pass both before and after. In either independent mode, changes to existing tests or tracked test configuration (including `conftest.py` and `pyproject.toml`) make the result unverified. Add new regression coverage in a separate file.

Open **Outputs → Checks** or expand the **Delivery report** in chat. Compare test IDs, assertions, failures and repair attempts. The report shows the mode used, project suite counts, elapsed time including approval waits, estimated cost, interventions and changed paths for this turn. Incomplete pricing or usage leaves cost unknown. The panel shows up to 12 matching project results per check per attempt, prioritizing failures. All instances count toward the verdict. A pass covers only the assertions exercised.

**Copy** includes paths and test evidence. The local chat retains the report. The feedback download omits this content.

**Enable checks in API clients.** For `POST /api/chats/{id}/messages`, send `"acceptance": true` and `"acceptance_mode": "auto"` to match the workbench. Clients that send only `"acceptance": true` keep `standard`. Omitting `acceptance` or sending `false` leaves checks off.

Read the `acceptance` field of the event with `kind: "acceptance"`. Check `phase` for the overall result and `suite` for the project tests. Each entry in `items[].evidence` uses `attempt` values of `-1` for the original project, `0` for the initial edits and `1` or `2` for repairs. The `delivery` object contains `elapsed_ms`, `cost_usd`, `interventions`, `files` and `suite_counts`.

The [offline comparison](delivery-ablation.md) runs local tests with scripted model responses, approvals and pricing. Its scores and timings describe those scenarios. They cannot predict live model quality, charges or user wait time.

## Use a terminal or API client

With the service running, open a second terminal in the repository root.

```sh
uv run --locked specharness run --headless --project . "Find the CLI entry point and cite the file."
```

When approval is needed, a noninteractive command exits with code `2` and prints a chat link for review.

Send `POST /v1/chat/completions` to `http://127.0.0.1:18765` with model `specharness`. Assign each task a unique `X-SpecHarness-Session-Id` and reuse it across steps. Include full message history and available tools on every step. Your client handles permissions, runs approved tools and returns results with their call IDs. Response headers include `X-SpecHarness-Route` and `X-SpecHarness-Step`.

## Compare strategies

**Overview → Compare strategies** makes no model calls.

- **Run offline demo** compares three strategies on five scripted tasks with simulated costs. In a terminal, run `uv run --locked specharness lab --json`.
- **View study** opens [recorded provider runs](https://github.com/lcxyalcx/SpecHarness/blob/main/benchmarks/specharness_live/recorded/2026-12-15/README.md). **Six steps** gives subagents six steps to investigate and report. **Extra summary** allows one more summary without tools if step six gathered evidence and the investigation read nonempty file contents. The [paired results](https://github.com/lcxyalcx/SpecHarness/blob/main/benchmarks/specharness_live/recorded/2026-12-15/comparison.md) cover the same 12 tasks in both versions.
- **Import JSON** reads reports locally. Their source is unverified.

**Paid runs** use separate commands. `uv run --locked specharness lab --live --json` compares three strategies using saved endpoints. Supply keys through the CLI environment. The server's temporary keys are unavailable.

The four-strategy command below sends synthetic tasks to OpenAI. Choose a new output directory and provide `OPENAI_API_KEY` or enter the key at the hidden prompt. The estimated budget may stop the run early. Check your provider's bill for actual charges.

```sh
uv run --locked python benchmarks/specharness_live/run_delegation.py outputs/study --rounds 2 --budget-usd 25 --live
```

Further reading in Chinese covers the [workspace and gateway](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/specharness.md), [delegation study](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/delegation-study.md), [offline reports](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/study-report.md) and [coding study](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/coding-study.md).
