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

Try **Chat → Offline demo** in a new conversation. It uses scripted replies in a temporary project. No API key or model calls are needed. Select **2** to compare the draft with the corrected line, **5** for the test result and **7** for the final check. Use ← and → to step through the replay or Home and End to jump to either end. With reduced motion enabled, playback starts paused.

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
3. Review proposed diffs and test commands before choosing an approval scope or **Deny**. Tests execute project code on your machine.
4. Check **Outputs → Tools** for write receipts and test results. Each runner used that turn must finish successfully with at least one passing test. Rerun tests after a later edit or if tests failed, none ran or all were skipped.

Open **Run trace** for routing decisions, usage and estimated costs. Replay earlier steps in **Run history** without rerunning tools. After a task, use **Outputs → Feedback & export** to rate the outcome or download a de-identified summary.

In **Overview**, switch between **Live runs** and **Offline demo**. Pick a route on the diagram or in the list of step counts to filter the activity heatmap. Pick it again to clear the filter.

### Automatic acceptance checks

Attach a trusted Python project. **Auto-check code** is on by default for both the built-in agent and OpenCode. Choose a mode or turn checks off before sending. General chat, read-only questions and requests just to run existing tests follow the usual flow.

| Workbench | `acceptance_mode` | How the workbench checks the change |
| --- | --- | --- |
| **Auto** (default) | `auto` | Designs multiple scenarios. Bug fixes use before-and-after checks and can request extra counterexamples once. Other tasks run the tests after editing. |
| **Standard** | `standard` | The coding agent reuses or adds a named project test for each requirement. |
| **Independent** | `independent` | A separate agent designs tests before coding. The workbench runs them after edits, then runs the project suite. |
| **Before & after** | `compare` | Also runs the same independent tests on the original project. Requires at least one bug to reproduce. |

**Adaptive checks** is the default strategy for new project chats with independent checks. Balanced adds a probe for a reproduced bug and checks coverage for compound requests. Economy can finish a simple fix with the original evidence. Quality always maps requirements and adds targeted checks. All three escalate when a repair was needed, multiple Python source files changed or the evidence is sparse. The delivery report explains each decision. [Decision rules, CLI and paired study](adaptive-study.md)

**Review the plan.** One extra small-model call extracts up to eight requirements, with a local fallback. Split longer lists across messages. To require a particular test, name it in the request, for example `tests/test_csv.py::test_empty`. Choose pytest or unittest in the request, or let the workbench detect the runner. The full project suite and every matching instance of each required test must pass. Missing or skipped required tests remain unverified.

**Inspect the tests.** The independent agent receives the original request and read-only project access. Auto asks for 2–24 scenarios across all requirements. Look for typical inputs, boundaries, invalid inputs and behavior to preserve. Each defect needs at least one failing assertion on the original code. When the first examples pass, the agent can add up to eight counterexamples for missing reproductions and rerun the expanded suite. Previously observed outcomes must stay consistent. If a defect still cannot be reproduced, give the agent a failing example in a new request. The test script is frozen before coding.

**Choose the approval scope.** Check the command and source. By default every edit and test run waits for approval. When offered, **Allow for this task** covers matching reruns of either the independent script or the project suite for this turn. These are separate grants. A new script, runner or tracked test configuration requires another decision. Custom pytest discovery disables suite reuse. When you attach a subfolder, the workbench also asks each time if a parent directory contains a possible pytest configuration or hook, or if it cannot check for one. Edits and model-requested commands never inherit either grant. Use **Revoke** to stop future automatic reruns. Grants expire when the turn stops, ends or the server restarts. Automatic reruns stay in the activity log and do not increment human confirmations.

Only approve tests in a trusted environment. Each run can execute changed project code locally with your account's permissions. Denying an action or stopping ends automatic repair. Model calls can incur charges.

**Read the evidence.** In **Before & after**, each fix needs an assertion failure before edits and a pass afterward. An initial pass, skip or execution error cannot establish reproduction. Tests for behavior to preserve must pass both before and after. With independent tests, changes to existing tests or tracked test configuration (including `conftest.py` and `pyproject.toml`) make the result unverified. Add new regression coverage in a separate file.

**Follow repairs.** The first repair uses ordinary routing if a single assertion fails, the project tests pass and no behavior regressed. The large model takes over for a regression, a missing or skipped check, a runtime error, multiple failed scenarios or requirements, or a second attempt. A scenario that passed before editing and now fails counts as a regression. The workbench uses test receipts to choose the route. The decision applies to that repair only. The report lists the reason and route for up to two attempts.

**Challenge a passing candidate.** Choose J for F with pre-delivery checks or K for I with those checks. In the CLI use `--checks auto --recovery K`. After the original checks pass, one additional large-model call proposes one to three novel examples. Review the expectations and approve the new script separately. Any remaining repairs must pass both the original tests and these same probes. An unclear expectation, refusal or missing receipt leaves the task incomplete. See the [engineering study](../benchmarks/specharness_live/recorded/engineering-v1/report.md).

**Check requirement coverage.** Choose L or M in **Adaptive checks → Advanced strategy** or add `--checks auto --recovery M` to a project command. Both include I’s recovery. Once the original tests pass, an independent large-model call maps up to 24 behaviors to the original examples. L requests a probe for every gap or one for the highest-risk behavior if all have evidence. M skips this second call and the new test run only when all behaviors are covered and low risk, each criterion has at least two test methods and two distinct inputs, and no repair was needed. An ambiguous expectation or more than three gaps blocks completion. Review the proposed assertions. A model can still miss or misinterpret a requirement.

For the API, set `recovery_policy` to `L` or `M` with independent checks. Read `requirement_coverage.decision` and `reason` on the acceptance event. Expand `behaviors` to see each criterion ID, risk and supporting test names. Match the behavior ID to `challenge.cases[].behavior` for probe history. Only tests from the latest edit count. The [paired study](../benchmarks/specharness_live/recorded/engineering-v2/report.md) evaluates these choices on 50 functions.

**Choose a recovery policy.** With independent checks, open **Adaptive checks → Advanced strategy** or pass `--checks auto --recovery I` to `specharness run` with a project. F keeps the two attempts above. G stops when a repair stalls. H can use an independent diagnosis for the next attempt. I also requests a new plan and, if the edit caused a clear regression, can offer to restore the earlier file. Only a verified change to one existing Python file by the built-in tools is eligible. Read and approve the restore diff separately, then check the new result. Diagnosis and planning may send failure details and code changes to your configured provider and incur additional fees. See the [matched offline results](../benchmarks/specharness_live/recorded/recovery-study-v1/report.md).

Open **Outputs → Checks** or expand the **Delivery report** in chat. Compare test IDs, assertions, failures and repair attempts. The report shows the mode used, project suite counts, elapsed time including approval waits, estimated cost, interventions and changed paths for this turn. Incomplete pricing or usage leaves cost unknown. The panel shows up to 12 matching project results per check per attempt, prioritizing failures. All instances count toward the verdict. A pass covers only the assertions exercised.

**Copy** includes paths and test evidence. The local chat retains the report. The feedback download omits this content.

**Enable checks in API clients.** For `POST /api/chats/{id}/messages`, send `"acceptance": true` and `"acceptance_mode": "auto"` to match the workbench. Clients that send only `"acceptance": true` keep `standard`. Omitting `acceptance` or sending `false` leaves checks off.

Read the `acceptance` field of the event with `kind: "acceptance"`. Check `phase` for the overall result and `suite` for the project tests. Each entry in `items[].evidence` uses `attempt` values of `-1` for the original project, `0` for the initial edits and `1` or `2` for repairs. The `delivery` object contains `elapsed_ms`, `cost_usd`, `interventions`, `files` and `suite_counts`.

For controlled comparisons, CLI and API clients can choose `coverage` for multiple scenarios without extra counterexamples or `adaptive` to allow one extra round. Both infer whether to check the original program. Inspect `items[].scenarios`, `strengthened` and `recovery` for the evidence and routing decisions. For an event offering `scope_offer`, send `{"allow":true,"scope":"task"}` to `POST /api/chats/{id}/permissions/{permission_id}` to allow matching reruns. Send `{}` to `POST /api/chats/{id}/revoke` to clear both grants.

The [offline comparison](delivery-ablation.md) runs local tests with scripted model responses, approvals and pricing. Its scores and timings describe those scenarios. They cannot predict live model quality, charges or user wait time.

### Background tasks and project notes

Choose **Background tasks** in Chat to switch between active tasks, see why a task is queued, or cancel it before it starts. The local service runs up to three tasks including those waiting for approval, with up to 32 more queued. Jobs in the same directory or nested directories run in submission order. Closing the browser leaves the service running. Restarting the service ends unfinished work and does not resubmit it. Files already written remain on disk.

In **Project notes**, add a note yourself or review and save a suggestion from a completed delivery. Chats attached to the same resolved folder share up to 12 local notes of 400 characters each. **Include notes in my next message** opts that coding turn in. The original task still drives routing. The independent verifier receives no notes. Never save credentials. Deletion removes a note from future requests, including queued turns. It cannot recall data already sent to a provider.

With the service running, `specharness run --background --project . --checks auto "Fix the parser"` prints a link without opening the browser. Add `--use-memory` to include saved notes. Use `--headless` instead of `--background` to wait in the terminal. Type `t` only when the prompt offers repeat tests. CLI checks are opt-in.

API clients can post `{"text":"Use the CSV fixture"}` or `{"remove":"<note id>"}` to `/api/chats/{id}/memory`. Preview notes with `POST /api/project-notes` and `{"project":"<absolute directory>"}`. Add `"use_memory":true` to a message to opt in. Include the ordered `memory_ids` from the preview to reject a submission if the notes changed in another tab. Check `status`, `queue_position` and `queue_reason` on a queued chat. The usual stop endpoint also cancels queued work.

### Paired coverage study

The [recorded comparison](../benchmarks/specharness_live/recorded/coverage-study-v1/report.md) separates hidden success, verified delivery and false completion claims. C runs after edits, D adds reproduction, E adds scenarios and F permits extra counterexamples. The following commands use scripted responses and temporary Python projects. Use fresh output paths.

```sh
uv run --offline --locked python benchmarks/specharness_live/run_coverage_study.py outputs/coverage-demo
uv run --offline --locked python benchmarks/specharness_live/compare_task_grants.py outputs/coverage-demo/grants.json
```

**Optional paid run.** Point `SPECHARNESS_CONFIG` to a trusted workbench `config.json` with both model IDs, prices per million tokens and credential environment variable names. Set those variables outside the repository. This example runs two synthetic tasks with two policies. The provider receives the prompts. The budget uses configured prices and token estimates, so set a provider-side spending limit if required.

```sh
uv run --locked python benchmarks/specharness_live/run_coverage_study.py outputs/coverage-live --live --config "$SPECHARNESS_CONFIG" --budget-usd 1 --arms E F --cases sign cap-percent --rounds 1
```

The harness restricts edits and test syntax to these fixtures and simulates confirmations. Run it in an isolated environment. The ledger records reservations and usage. Missing usage or insufficient remaining budget stops the run. Incomplete pairs stay out of the paired metrics. [Study protocol and limits in Chinese](coverage-study.md)

### Adaptive verification study

Compare F, L, adaptive checks and an all-large-model baseline on the same 50 tasks. See the [offline report and optional live pilot](adaptive-study.md).

### Engineering pilot

The [offline engineering report](../benchmarks/specharness_live/recorded/engineering-v2/report.md) compares F, K, L and M. The 50 Python tasks use isolated source excerpts. All start with a defect detected by at least one private check. Each task runs once per strategy in rotating order. Compare the same task and round across all selected strategies. Missing trials stay out of matched results, but their charges still count.

**Optional paid pilot.** Use the model configuration described above. Run in a trusted isolated environment with a fresh output directory. Each edit, test, restore and external judge invocation needs interactive review. Tests execute local code. The provider receives prompts, project excerpts and tool results. The estimated budget is for the whole batch and may stop it early. The example uses six original tasks and six new tasks.

```sh
study=benchmarks/specharness_live/run_engineering_study.py
uv run --locked python "$study" outputs/live-pilot --live \
  --config "$SPECHARNESS_CONFIG" --budget-usd 3 --arms F K L M --rounds 1 \
  --cases wb-runner-selector wb-read-pages wb-test-verdict tools-cache-provenance \
    tools-schema-links tools-paired-cost transfer-schedule transfer-accounting \
    transfer-queue transfer-selectors transfer-usage transfer-files
```

For all 50 tasks, use another output directory and replace the names after `--cases` with `$(uv run --locked python "$study" --list-cases)`. Select a budget of at most USD 30 and one to five rounds. The runner stops on missing usage, a refusal or insufficient budget. Read `report.md` and the itemized ledger together.

Calibration first requires preserving each K delivery on the original 30 tasks. Among eligible strategies it favors more correct deliveries, fewer false claims, lower cost per delivery, fewer approvals and fewer challenges, then alphabetical order. The additional 20 tasks can disqualify that candidate. Only a complete live comparison can recommend a strategy for review. The tool never changes your settings. [Protocol and task provenance](engineering-study.md)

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
- **View study** opens [recorded provider runs](https://github.com/lcxyalcx/SpecHarness/blob/main/benchmarks/specharness_live/recorded/2026-12-15/README.md). **Six steps** gives subagents six steps to investigate and report. **Extra summary** allows one more summary without tools if step six gathered evidence and the investigation read nonempty file contents. The [paired results](https://github.com/lcxyalcx/SpecHarness/blob/main/benchmarks/specharness_live/recorded/2026-12-15/comparison.md) cover the same 12 tasks in both versions. Each column under **Paired outcomes** compares the same task and round. Use the arrow keys to preview a pair and Enter to see the two runs.
- **Import JSON** reads reports locally. Their source is unverified.

**Paid runs** use separate commands. `uv run --locked specharness lab --live --json` compares three strategies using saved endpoints. Supply keys through the CLI environment. The server's temporary keys are unavailable.

The four-strategy command below sends synthetic tasks to OpenAI. Choose a new output directory and provide `OPENAI_API_KEY` or enter the key at the hidden prompt. The estimated budget may stop the run early. Check your provider's bill for actual charges.

```sh
uv run --locked python benchmarks/specharness_live/run_delegation.py outputs/study --rounds 2 --budget-usd 25 --live
```

Further reading in Chinese covers the [workspace and gateway](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/specharness.md), [delegation study](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/delegation-study.md), [offline reports](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/study-report.md) and [coding study](https://github.com/lcxyalcx/SpecHarness/blob/main/docs/coding-study.md).

## Downloads and development

[Release v0.3.1](https://github.com/lcxyalcx/SpecHarness/releases/tag/v0.3.1) includes Windows, macOS and Linux archives. Use the source instructions above for the current interface.

After setup, run `uv run --offline --locked pytest -q`. To build a portable archive, run `.\packaging\windows\build.ps1` in PowerShell or `bash packaging/unix/build.sh` on macOS or Linux. The default output directory is `outputs/product/`.
