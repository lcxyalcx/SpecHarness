# Workspace tour

[Project home](../README.md) · [User guide](guide.md) · [简体中文](tour.zh-CN.md)

## 1. Give the agent a testable task

Attach a trusted Python project and describe the inputs and behavior you care about.

> Fix the CSV parser. Keep the empty field in `a,,c` and preserve the trailing field in `a,b,`. Verify both with pytest.

![Drafting a CSV fix while other tasks run or wait for approval](../assets/specharness-workbench.png)

Use [background tasks](../assets/specharness-background.png) to open a pending request. Check the proposed diff and test command. [Task approvals](../assets/specharness-approval.png) can cover repeat runs of the same tests. Each file edit still needs approval.

## 2. See when the large model steps in

SpecHarness chooses a starting model based on task complexity. At each step it considers tool results and risk before asking for a review or takeover. In the [offline replay](../assets/specharness-replay.png), select step 2 to compare the draft with the review. Select step 5 for the test result.

![Overview of steps handled by the small model, reviewed or taken over](../assets/specharness-routing.png)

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

## 3. Check the repair

Open **Outputs → Checks** for [evidence by requirement](../assets/specharness-acceptance.png). In the [CSV example](../assets/specharness-scenarios.png), the initial checks missed the bug. A new counterexample reproduced it and passed after the second repair. The [recovery record](../assets/specharness-recovery.png) shows a regression and an approved checkpoint restore.

A passing test suite can miss a branch. **Adaptive checks** explains why it ran an extra probe or inspected requirement coverage. You can also choose L or M in the advanced settings. Here, selectors with a file path worked, but a parameterized test name without a path exposed a bug.

![A targeted example fails on the first edit and passes after the repair](../assets/specharness-coverage.png)

Inspect another [counterexample for cumulative vouchers](../assets/specharness-challenge.png) or save a verified approach in [project notes](../assets/specharness-notes.png).

## 4. Compare strategies

[Paired evaluation](../assets/specharness-evaluation.png) compares outcomes on the same tasks. The [recorded model runs](../assets/specharness-measured.png) show an earlier read-only delegation study. The engineering study uses scripted model responses.

- [Adaptive checks, four matched strategies and an optional live pilot](adaptive-study.md)
- [Earlier coverage study on 50 engineering tasks](../benchmarks/specharness_live/recorded/engineering-v2/report.md)
- [First-step routing](routing-ablation.md) and [failure recovery](recovery-study.md)
- [Recorded delegation study](../benchmarks/specharness_live/recorded/2026-12-15/README.md)
- [SpecAgent research](../README.SpecAgent.md)
