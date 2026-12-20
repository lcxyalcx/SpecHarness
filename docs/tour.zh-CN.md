# 工作台图解

[返回首页](../README.zh-CN.md) · [使用指南](specharness.md) · [English](tour.md)

## 1. 从一个可以验证的任务开始

绑定可信的 Python 项目，在新对话中给出具体输入和预期行为。

> 修复 CSV 解析器。保留 `a,,c` 中间的空字段，也要保留 `a,b,` 末尾的空字段。用 pytest 分别验证。

![在工作台起草 CSV 修复请求，侧栏显示其他任务的状态](../assets/zh-CN/specharness-workbench.png)

在[后台任务](../assets/zh-CN/specharness-background.png)中可以切换到等待确认的对话。先检查文件差异和测试命令。[本轮授权](../assets/zh-CN/specharness-approval.png)可用于复跑同一组测试，文件修改仍需要逐次确认。

## 2. 查看哪一步用了大模型

工作台会先根据任务复杂度选择起始模型，再根据每一步的工具结果和风险决定是否审核或接手。在[离线回放](../assets/zh-CN/specharness-replay.png)中选择第 2 步，对照草稿和审核结果。选择第 5 步查看测试结果。

![路由总览展示小模型直接处理、大模型审核和接手的步骤](../assets/zh-CN/specharness-routing.png)

<details>
<summary>展开查看两级路由的完整流程</summary>

```mermaid
flowchart TD
    user([用户请求]) --> agent[主 Agent 执行循环]
    agent -->|新请求的首步| task
    agent -->|后续步骤或跳过分类| step

    subgraph router["SpecHarness Router"]
        task["任务级路由 · 首步任务分类<br/>本地规则或小模型<br/>类型、复杂度、预计步数"]
        task -->|小模型或大模型起步| step["逐步路由 · Python 规则<br/>操作风险、工具结果、证据"]
    end

    step --> direct[小模型直出]
    step --> draft[小模型起草]
    step --> takeover[大模型接手]
    draft --> review[大模型审核]

    direct ---> decision[返回当前步决策]
    review --> decision
    takeover ---> decision

    decision --> tool[执行工具]
    decision --> delegate[委派子 Agent]
    decision --> reply([回复用户])
    delegate --> sub["只读调查<br/>每一步都使用同一个 Router"]
    tool --->|工具结果| context[更新上下文]
    sub -->|调查结论和证据| context
    context -->|下一步| agent
```

</details>

## 3. 核对修复依据

打开 **产出 → 验收** 查看[逐项测试证据](../assets/zh-CN/specharness-acceptance.png)。在 [CSV 示例](../assets/zh-CN/specharness-scenarios.png)中，最初的用例没能复现问题，独立验收 Agent 补充的反例在第二轮修复后才通过。[失败恢复记录](../assets/zh-CN/specharness-recovery.png)会显示何时出现回归、恢复了哪个检查点。

已有测试全部通过时，仍可能遗漏某个分支。「按需复验」会说明为什么补测或检查需求覆盖。也可以在高级策略中手动选择 L 或 M。下图中，带路径的测试名已被正确识别，未带路径的参数化测试名仍需补测。

![需求覆盖报告逐项列出测试依据，并展开失败后通过的定向反例](../assets/zh-CN/specharness-coverage.png)

也可以查看[优惠券反例](../assets/zh-CN/specharness-challenge.png)，或把已确认的处理方式保存到[项目记忆](../assets/zh-CN/specharness-notes.png)。

## 4. 比较策略

[配对评测](../assets/zh-CN/specharness-evaluation.png)可以在同一批任务上对照结果。[历史实测界面](../assets/zh-CN/specharness-measured.png)展示的是较早的只读委派实验，和本轮脚本化验收实验分开统计。

- [按需复验、四组配对与实测命令](adaptive-study.zh-CN.md)
- [此前 50 个工程任务的需求覆盖对照](engineering-study.md)
- [首步路由实验](routing-ablation.md)和[失败恢复实验](recovery-study.md)
- [只读委派的历史实测结果](../benchmarks/specharness_live/recorded/2026-12-15/README.zh-CN.md)
- [SpecAgent 模型协同研究](../README.SpecAgent.md)
