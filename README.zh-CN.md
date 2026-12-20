# SpecHarness

[English](README.md) · **简体中文**

**SpecHarness 是在本机运行的编程智能体工作台。** 小模型起草，大模型按需审核。你可以在写入前核对代码差异，再看独立验收 Agent 用哪条测试复现了缺陷、修复后是否通过。

[🚀 快速开始](#快速开始) · [🧭 路由流程](#routing) · [📖 使用指南](docs/specharness.md) · [📊 实测结果](benchmarks/specharness_live/recorded/2026-12-15/README.zh-CN.md) · [📦 下载](#下载)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/zh-CN/specharness-replay.png">
  <img alt="离线回放展示读取测试、审核并修正 triple(n)、运行测试和检查交付" src="assets/zh-CN/specharness-demo.webp" width="100%">
</picture>

**10 秒看懂一次审核。** 离线演示中，大模型保留 `double(n)`，只把 `triple(n)` 的乘数从 2 改成 3。[查看静态代码对照](assets/zh-CN/specharness-replay.png)

<a name="快速开始"></a>

## 🚀 快速开始

用 [uv](https://docs.astral.sh/uv/) 从源码启动当前版本。v0.3.1 发行包仍使用旧界面。

```sh
git clone https://github.com/lcxyalcx/SpecHarness.git
cd SpecHarness
uv sync --locked --python 3.11
uv run --locked specharness
```

打开[工作台](http://127.0.0.1:18765/)。界面默认使用英文，点击导航栏的 **中文** 即可切换。选择 **对话 → 离线演示**，即可逐步回放一项七步编码任务。演示使用临时项目、预设回复和模拟单价，无需 API 密钥。

🎬 **点第 2 步**，对照小模型草稿和大模型审核后的代码。**点第 5 步**，查看测试结果。选中步骤后可用 ← 和 → 逐步回看。系统开启“减少动态效果”时，回放默认暂停。

## 🗂️ 处理自己的项目

新工作台默认由 `gpt-5.4-mini` 起草，`gpt-5.4` 审核或接手。两者默认使用 `reasoning_effort=none`，符合 [Chat Completions 工具调用要求](https://developers.openai.com/api/docs/guides/migrate-to-responses)。已保存的模型配置会继续生效。

**想用 GPT-6？** 如果你的网关能将 Chat Completions 的工具调用转换为 [Responses API](https://developers.openai.com/api/docs/guides/deployment-checklist) 请求，可以用 `gpt-6.1-terra` 起草、`gpt-6.3-astra` 审核。服务地址和模型 ID 以网关提供的为准。

1. **连接两个模型。** 打开 **模型配置**，分别为小模型和大模型填写兼容 Chat Completions 的服务地址、模型 ID 和所需凭据。点击 **保存配置**，再到两个模型的设置页分别点击 **测试连接**。填好 token 单价后即可查看预估费用。
2. **交代任务。** 在 **新对话** 中点击 **绑定项目**，选择可信的文件夹。发送第一条消息前，选择 **均衡**、**质量优先** 或 **成本优先**。可以打开 **任务模板** 插入草稿，也可以直接输入需求。
3. **核对改动。** 在会话列表中选择 **待确认**，打开对话查看文件差异或测试命令，逐项确认文件修改，重复测试可选 **本轮授权**。在 **产出** 中对照变更请求、写入记录和测试结果。测试通过后如果又改了文件，需要重新测试。
4. **回看结果。** 打开 **运行轨迹 → 查看完整记录 → 回放步骤**，查看各步的模型调用。回放不会重复执行操作。在 **产出 → 评价与导出** 中可以评价结果或下载会话摘要。

可以先提出一个能用测试验证的请求。

> 修复 CSV 解析器。保留 `a,,c` 中间的空字段，也要保留 `a,b,` 末尾的空字段。用 pytest 分别验证。

![离线示例中正在起草 CSV 修复请求，侧栏同时显示运行中、待确认和排队中的任务](assets/zh-CN/specharness-workbench.png)

### 从复现缺陷到验证交付

绑定项目后，工作台默认开启 **自动验收 → 自动选择**。独立验收 Agent 将最多八项要求转成 Python 用例，覆盖正常输入、边界、异常输入和需要保留的行为。修复缺陷时先在原代码上运行。若缺陷没有复现，独立验收 Agent 可以再补一轮反例。仍未复现时，工作台会在编码前停下，提示你提供失败样例。

在 **产出 → 验收** 逐项查看修改前后的测试结果。工作台最多修复两轮。项目测试通过、只有一项断言失败且没有回归时，首轮修复沿用正常路由。多个场景失败、出现回归、执行出错或进入第二轮修复时，大模型会接手。[验收规则](docs/specharness.md#自动验收) · [CSV 修复示例](assets/zh-CN/specharness-acceptance.png) · [早期四组对照](docs/delivery-ablation.md)

这段离线示例里，正常输入和边界用例都没能复现缺陷。补充的反例在原代码上失败，直到第二轮修复后才通过。

![离线 CSV 示例，展示补充反例、修改前后结果和两轮修复的模型选择](assets/zh-CN/specharness-scenarios.png)

### 修复卡住时怎么办？

绑定项目并开启独立验收后，展开 **验收策略 · F**。默认 F 最多修复两轮。G 检测到停滞后交还用户，H 会先让独立 Agent 分析失败原因，I 还会制定替代方案。如果一次修复引入回归且没有修好原问题，I 可以在你单独确认差异后恢复较优版本。检查点只覆盖内置工具可核对的单个已有 Python 文件。诊断和规划可能增加模型费用。

<details>
<summary>查看一次 CSV 修复如何从两个失败恢复到全部通过</summary>

![离线示例中第一轮修复破坏了带引号字段，用户批准恢复后，第二轮按替代方案修复了两个场景](assets/zh-CN/specharness-recovery.png)

</details>

### 原有测试通过后，再试一个容易漏掉的输入

选择 **J** 在 F 上增加交付前反例复验，或用 **K** 同时启用 I 的失败恢复。原有测试通过后，独立 Agent 根据需求和原验收用例，提出最多三个新输入。新脚本须经授权。若断言失败，修复后会复跑原有测试和同一组反例。两轮修复上限保持不变。预期不明确时，报告会提出需要你确认的问题。

下面的脚本演示中，每消费满 25 元应发一张券。首次修改能通过 25 元的测试，却只给 50 元的订单发了一张券。展开反例可查看断言和复测结果。

![工作台交付报告中，50 元优惠券反例从失败变为通过，原有测试也通过了复测](assets/zh-CN/specharness-challenge.png)

### 哪条需求还缺测试？

选择 **L**，独立验收 Agent 会把需求拆成具体行为，找出原有用例遗漏的分支并定向补测。选择 **M**，如果所有行为均有依据且风险低、每项验收条件都有至少两个用例和两种不同输入，并且本轮无需修复，就复用已有结果。两组都沿用 K 的失败恢复策略，覆盖分析会增加一次模型调用。

下面的离线示例中，带文件路径的测试名已能正确识别，但不带路径的参数化测试名仍会选错运行器。在 **产出 → 验收** 中展开对应行为，可以核对反例、首次失败原因和修复后的复测结果。

![工作台交付报告展示参数化测试名的覆盖缺口、失败断言和修复后的通过记录](assets/zh-CN/specharness-coverage.png)

| 对话入口 | 可以做什么 |
| --- | --- |
| [本轮授权](assets/zh-CN/specharness-approval.png) | 独立用例和项目测试分别授权，同一轮可自动复跑。随时撤销后续授权，文件修改仍须逐次确认。 |
| [项目记忆](assets/zh-CN/specharness-notes.png) | 从已完成的报告提炼经验，或手动添加。勾选后仅在下一轮发给编码 Agent，独立验收不使用记忆。 |
| [后台任务](assets/zh-CN/specharness-background.png) | 不同项目最多并行三个任务，同一目录或上下级目录按顺序排队。可切换到待确认任务，也可以取消排队。 |

保持工作台服务运行，在可信的 Python 项目中执行下列命令即可提交后台任务。终端会打印会话链接，便于返回查看进度和处理授权。

```sh
uv run --locked specharness run --background --project . --checks auto "Fix the CSV parser so it preserves empty fields."
```

工作台在本机运行。调用模型时，服务商可能收到提示词、文件内容和工具结果。测试连接和实际对话都可能产生费用。批准运行测试后，工作台会在本机执行项目代码。[配置模型与授权](docs/specharness.md#开始对话)

<a name="routing"></a>

## 🧭 每一步如何选择模型

主 Agent 管理上下文、执行工具并维护任务状态。**SpecHarness Router** 分两级选模。**任务级路由**为新请求选择起步模型，**逐步路由**从第一步起就生效。即使由小模型起步，第一步的草稿也可能交给大模型审核。

在 **调度总览** 中点击路由图上的节点或左侧条形图，就能筛选下方的调度热力图。再次点击可查看全部步骤。

![离线演示的七步分为四次小模型直出、两次审核和一次接手](assets/zh-CN/specharness-routing.png)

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

**首步选模。** 默认情况下，SpecHarness 会根据新请求判断任务类型、复杂度并预估步数。如果系统已将这一步标为高风险，Router 会跳过分类，直接交给大模型处理。

打开 **模型配置 → 调度策略 → 任务路由**，可以选择 **本地规则**（默认）、**小模型分类（LLM）** 或 **关闭**。本地规则支持中英文，无需额外调用模型。选择小模型分类后，每次评估会多发一次请求，可能产生额外费用。分类失败时自动改用本地规则。[如何查看首步判断](docs/specharness.md#选择首步模型)

**逐步选模。** 三种设置都保留逐步路由。主 Agent 将工具结果写入上下文，Router 据此为下一步选模，无需重新分类。例如，“重构整个项目的分布式调度架构”可以由大模型起步。工具找到相关文件后，下一步就可以交给小模型读取。

子 Agent 在独立的上下文中做只读调查，跳过任务分类，每一步都复用同一个 Router。主 Agent 将子 Agent 返回的调查结论和证据写入上下文，再进入下一步。

| 路径 | 处理方式 |
| --- | --- |
| **小模型直出** | 小模型处理查找文件等常规步骤，网关校验工具参数。 |
| **大模型审核** | 小模型先起草。大模型检查选中的片段，可以原样通过、局部修正或接手整步。 |
| **大模型接手** | 大模型可以直接处理复杂任务的第一步，也可以在遇到高风险操作、工具连续失败或证据不足时接手。 |

**均衡** 沿用已保存的调度策略。**质量优先** 会把草稿中的全部片段送审。**成本优先** 会省去部分可选审核。三种偏好对操作授权的要求相同。[路由偏好详解](docs/chat-policy.md)

## 📊 什么时候切换模型有帮助？

打开 **调度总览 → 配对评测 → 查看实测结果**。页面默认展示 **六步版**，选择 **允许收尾** 即可查看下表对应的结果。两批实测均完成于引入任务路由之前。查看工作台内置的记录不会调用模型或产生费用。

### 子 Agent 能把找到的证据交回来吗？

我们用 GPT-4.1 mini 和 GPT-4.1 测试了四种策略，每种策略都在同一套 12 道合成文件调查题上跑了两轮。通过一题既要答对，也要提供读完所有指定文件的证据。有些子 Agent 在最后一步才读到所需文件，来不及交回调查结果。

复测时，如果子 Agent 在第六步获得新证据，且本次调查已读到文件内容，就可以再做一次不调用工具的总结。每个试次仍然 **最多调用模型 12 次**。四组合计，证据不全的试次从 **12 次降至 1 次**，通过数从 **79/96 升至 90/96**。其中有 4 个在六步版中缺少证据的试次，复测时没有触发额外总结也通过了。两批实测重复使用同一套题，无法把全部变化归因于额外的总结。

| 允许收尾时的策略 | 通过数 | 每通过一题的预估费用 | 平均耗时 |
| --- | ---: | ---: | ---: |
| 子 Agent 固定选模 | 23/24 | $0.00809 | 11.33 秒 |
| 自适应 | 22/24 | $0.00869 | 11.10 秒 |
| 仅小模型 | 23/24 | $0.00200 | 9.40 秒 |
| 仅大模型 | 22/24 | $0.01065 | 7.64 秒 |

**仅小模型** 的通过数并列第一，每通过一题的费用最低。**自适应** 比 **子 Agent 固定选模** 少通过 1 次，每通过一题的费用高 7.4%。预估费用包括失败试次的开销。在 **同题胜负** 中选择 **仅固定选模成功**，即可查看只有固定选模通过的两对记录。点击矩阵中的任一格，可查看该题该轮的两份运行记录。

![自适应与子 Agent 固定选模按题号和轮次配对，共 24 对](assets/zh-CN/specharness-measured.png)

### 代码通过隐藏测试了吗？

另一组实测用 OpenCode 处理了 8 类共 40 道合成 Python 编程题。仅小模型和自适应各通过 **37/40**，仅大模型通过 **39/40**。同一道题要求拒绝 `None` 输入，三组都漏掉了这项检查。

[多场景配对评测](docs/coverage-study.md)用四种策略运行 30 道合成修复题和 2 道权限控制题。在这次**离线脚本**中，仅用独立验收时有 14/30 题通过隐藏测试，加入多场景和一次可选的反例补强后为 23/30，后者的 24 次完成声明中有 1 次误报。[用本轮授权复跑同组任务](benchmarks/specharness_live/recorded/task-grants-v1.json)，确认次数从 193 次降至 112 次，仍逐次确认 46 次写入。脚本结果不能推算真实模型收益。[查看离线复现和付费实测命令](docs/coverage-study.md#可选的真实模型运行)

[首步路由消融实验](docs/routing-ablation.md)另选 9 道多文件题和 3 道常规对照题，固定逐步路由，对比 `off`、`local`、`llm`。可先用离线脚本验证流程，再决定是否运行付费实测。

[研究设计与结果](benchmarks/specharness_live/recorded/2026-12-15/README.zh-CN.md) · [逐题变化](benchmarks/specharness_live/recorded/2026-12-15/comparison.md) · [分题型编码结果](benchmarks/specharness_live/recorded/2026-12-15/coding/task-types.md) · [未通过的检查](benchmarks/specharness_live/recorded/2026-12-15/coding/failed-checks.json)

### 需求覆盖分析找出了哪些遗漏？

[50 个工程任务](docs/engineering-study.md)取自 SpecHarness、SpecAgent 和评测工具的固定源码片段。29 题从历史版本开始，21 题在真实函数上重建缺陷。**200 个离线试次**实际编辑文件并运行测试，模型回复、风险判断、候选修改、计价和审批由脚本模拟。148 个外部判题输入与验收样例、反例分离。

| 策略 | 有效交付 | 误报 / 完成声明 | 每次有效交付模拟美元 | 平均 / P95 秒 | 模拟审批 |
| --- | ---: | ---: | ---: | ---: | ---: |
| F · 原有验收 | 18/50 (36%) | 30/48 (62.5%) | 0.036621 | 1.54 / 2.77 | 226 |
| K · 失败恢复与固定复验 | 37/50 (74%) | 13/50 (26.0%) | 0.024798 | 2.29 / 3.27 | 342 |
| L · 定向复验 | 48/50 (96%) | 2/50 (4.0%) | 0.024565 | 2.62 / 3.37 | 386 |
| M · 自适应复验 | 48/50 (96%) | 2/50 (4.0%) | 0.024478 | 2.68 / 3.66 | 384 |

L 和 M 相比 K 均**多正确交付 11 题**，分别多出 44 次和 42 次审批。M 有两题复用了原有证据，比 L 少两次审批。两组都漏掉了计费跟踪中的取消路径，以及长迁移任务的首次路由。耗时包含本机模拟审批，外部判题单独计时。

原 30 题上 L 和 M 的选取指标相同，按预设的平局规则选出 L。在新增 20 题上，L 保住了 K 做对的 13 题，另多做对 5 题。实际模型的收益仍待实测，**默认策略保持 F**。

[四组配对报告](benchmarks/specharness_live/recorded/engineering-v2/report.md) · [上一轮 F/I/J/K 结果](benchmarks/specharness_live/recorded/engineering-v1/report.md) · [付费试跑与策略校准](docs/engineering-study.md#复现和实测)

请使用新的输出路径。

```sh
uv run --offline --locked python benchmarks/specharness_live/audit_engineering_cases.py
uv run --offline --locked python benchmarks/specharness_live/run_engineering_study.py outputs/engineering-demo
```

### 哪种策略能救回停滞任务？

[12 个多文件项目](benchmarks/specharness_live/recorded/recovery-study-v1/report.md)和 [2 个仓库历史缺陷](benchmarks/specharness_live/recorded/recovery-repo-v1/report.md)分别配对运行 F、G、H、I，共 56 个离线试次。每次都执行真实文件修改、独立验收和外部隐藏测试。模型回复、授权和用量由脚本模拟。有效交付要求隐藏测试全部通过且工作台确认完成。

| 策略 | 多文件项目有效交付 | 误报 / 完成声明 | 每次有效交付模拟费用 | 仓库回放有效交付 |
| --- | ---: | ---: | ---: | ---: |
| F 常规修复 | 5/12 | 1/6 | $0.042762 | 1/2 |
| G 检测停滞 | 4/12 | 1/5 | $0.038179 | 1/2 |
| H 增加独立诊断 | 7/12 | 1/8 | $0.035966 | 2/2 |
| I 增加重规划和检查点恢复 | 10/12 | 1/11 | $0.027324 | 2/2 |

G 在 `parking-pass` 上过早停止。I 在两题上经模拟授权恢复了较优版本，四组都漏掉 `voucher-tiers`。脚本预设了修复候选，结果无法外推到真实模型。[实验设计、实测限制和运行命令](docs/recovery-study.md)

```sh
uv run --offline --locked python benchmarks/specharness_live/run_recovery_study.py outputs/recovery-demo
uv run --offline --locked python benchmarks/specharness_live/run_repo_recovery.py outputs/repo-replay
```

## 💻 终端与 API

要用[三种策略跑五道脚本题](assets/zh-CN/specharness-evaluation.png)，在 **配对评测** 中点击 **运行离线评测**，或执行下面的命令。离线评测用模拟用量检查调度行为，耗时取决于本机运行情况。

```sh
uv run --locked specharness lab --json
```

要比较已有会话，请保持工作台运行，将每道题的会话 ID 填入[配对清单](docs/paired-evaluation.md)。在另一个终端执行下面的命令，将输出保存为 UTF-8 编码的 JSON 文件，再点击 **导入 JSON** 打开。

```sh
uv run --locked specharness compare manifest.json --json
```

在仓库根目录执行下面的命令，可以把实际任务发给已配置的模型。非交互模式下，如果需要确认操作，命令会以状态码 `2` 退出。

```sh
uv run --locked specharness run --headless --project . "Find the CLI entry point and cite the file."
```

本机网关接受 `POST /v1/chat/completions` 请求，模型名填 `specharness`。客户端负责维护对话历史、检查权限和执行获准的工具操作。[接入客户端](docs/specharness.md#已有客户端接入网关) · [运行真实模型对照](docs/delegation-study.md#运行付费对照)

<a name="下载"></a>

## 📦 下载

[v0.3.1 发行包][release] 支持以下平台。要使用最新工作台，请按[快速开始](#快速开始)从源码启动。

| 系统 | 下载 | 解压后启动 |
| --- | --- | --- |
| Windows | [x64][windows] | 双击 `SpecHarness.exe` |
| macOS | [Apple 芯片][mac-arm64] · [Intel][mac-x64] | 运行 `./SpecHarness` |
| Linux | [x64][linux-x64] · [ARM64][linux-arm64] | 运行 `./SpecHarness` |

[Python 3.10+ wheel][wheel] · [Python 源码包][sdist] · [源码 ZIP][source] · [SHA-256 校验清单][checksums]

## 🛠️ 开发

安装依赖后，运行 `uv run --offline --locked pytest -q`。可选集成需要单独安装相应依赖。构建便携包时，Windows 用户在 PowerShell 中运行 `.\packaging\windows\build.ps1`，macOS 或 Linux 用户运行 `bash packaging/unix/build.sh`。默认输出目录为 `outputs/product/`。

SpecHarness 基于 [SpecAgent 的模型协同研究与开源实现](README.SpecAgent.md)。英文使用 Literata，简体中文使用 Noto Serif SC，代码和日志使用等宽字体。

[MIT 许可证](LICENSE) · [第三方声明与字体许可](NOTICE)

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
