# SpecHarness

[English](README.md) · **简体中文**

**SpecHarness 是一款在本机运行的编程智能体工作台。** 绑定项目后，你可以让智能体修复问题，并在它写入文件前核对改动。SpecHarness 每一步都会重新选择模型。回放任务时，你可以看到切换模型的原因、工具返回的结果和每次调用的预估费用。

[🚀 快速开始](#快速开始) · [🧭 路由流程](#routing) · [📖 使用指南](docs/specharness.md) · [📊 实测结果](benchmarks/specharness_live/recorded/2026-12-15/README.zh-CN.md) · [📦 下载](#下载)

![新对话中可以绑定项目、插入任务模板和选择路由偏好](assets/zh-CN/specharness-workbench.png)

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

🎬 **在第 2 步暂停。** 小模型起草了两个函数，都把输入乘以 2。大模型审核时保留了 `double(n)`，只把 `triple(n)` 的返回值改为 `n * 3`。这就是 Draft-Verifier 在写入文件前局部修正草稿的过程。

![第 2 步回放显示大模型只修正了草稿中的一处错误](assets/zh-CN/specharness-replay.png)

## 🗂️ 处理自己的项目

新工作台默认由 `gpt-5.4-mini` 起草，`gpt-5.4` 审核或接手。两者默认使用 `reasoning_effort=none`，符合 [Chat Completions 工具调用要求](https://developers.openai.com/api/docs/guides/migrate-to-responses)。已保存的模型配置会继续生效。

**想用 GPT-6？** 如果你的网关能将 Chat Completions 的工具调用转换为 [Responses API](https://developers.openai.com/api/docs/guides/deployment-checklist) 请求，可以用 `gpt-6.1-terra` 起草、`gpt-6.3-astra` 审核。服务地址和模型 ID 以网关提供的为准。

1. **连接两个模型。** 打开 **模型配置**，分别为小模型和大模型填写兼容 Chat Completions 的服务地址、模型 ID 和所需凭据。点击 **保存配置**，再到两个模型的设置页分别点击 **测试连接**。填好 token 单价后即可查看预估费用。
2. **交代任务。** 在 **新对话** 中点击 **绑定项目**，选择可信的文件夹。发送第一条消息前，选择 **均衡**、**质量优先** 或 **成本优先**。可以打开 **任务模板** 插入草稿，也可以直接输入需求。
3. **核对改动。** 在会话列表中选择 **待确认**，打开对话查看文件差异或测试命令，逐项选择 **允许此操作** 或 **拒绝**。在 **产出** 中对照变更请求、写入记录和测试结果。测试通过后如果又改了文件，需要重新测试。
4. **回看结果。** 打开 **运行轨迹 → 查看完整记录 → 回放步骤**，查看各步的模型调用。回放不会重复执行操作。在 **产出 → 评价与导出** 中可以评价结果或下载会话摘要。

可以先提出一个能用测试验证的请求。

> 修复 CSV 解析器。保留 `a,,c` 中间的空字段，也要保留 `a,b,` 末尾的空字段。用 pytest 分别验证。

绑定项目后，**自动验收** 默认开启。使用 **自动选择** 时，独立验收 Agent 会在改动前设计 Python 用例。修复缺陷时采用 **前后对照**，每项缺陷都要先复现。其他编码任务采用 **独立验收**，在修改后运行独立用例。也可以选择 **标准验收**，仅使用项目测试。

每次最多验收八项。逐次确认文件修改和测试运行后，在 **产出 → 验收** 查看交付报告，核对各项依据和最多两轮修复的结果。[查看验收规则](docs/specharness.md#自动验收) · [查看 CSV 修复前后的测试结果](assets/zh-CN/specharness-acceptance.png) · [查看离线模拟对照](docs/delivery-ablation.md)

工作台在本机运行。调用模型时，服务商可能收到提示词、文件内容和工具结果。测试连接和实际对话都可能产生费用。批准运行测试后，工作台会在本机执行项目代码。[配置模型与授权](docs/specharness.md#开始对话)

<a name="routing"></a>

## 🧭 每一步如何选择模型

主 Agent 管理上下文、执行工具并维护任务状态。**SpecHarness Router** 分两级选模。**任务级路由**为新请求选择起步模型，**逐步路由**从第一步起就生效。即使由小模型起步，第一步的草稿也可能交给大模型审核。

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

**首步选模。** 默认情况下，SpecHarness 会根据新请求判断任务类型、复杂度并预估步数。如果系统已将这一步标为高风险，Router 会跳过分类，直接交给大模型处理。

打开 **模型配置 → 调度策略 → 任务路由**，可以选择 **本地规则**（默认）、**小模型分类（LLM）** 或 **关闭**。本地规则支持中英文，无需额外调用模型。选择小模型分类后，每次评估会多发一次请求，可能产生额外费用。分类失败时自动改用本地规则。[如何查看首步判断](docs/specharness.md#选择首步模型)

**逐步选模。** 三种设置都保留逐步路由。主 Agent 将工具结果写入上下文，Router 据此为下一步选模，无需重新分类。例如，“重构整个项目的分布式调度架构”可以由大模型起步。工具找到相关文件后，下一步就可以交给小模型读取。

子 Agent 在独立的上下文中做只读调查，跳过任务分类，每一步都复用同一个 Router。主 Agent 将子 Agent 返回的调查结论和证据写入上下文，再进入下一步。

| 路径 | 处理方式 |
| --- | --- |
| **小模型直出** | 小模型处理查找文件等常规步骤，网关校验工具参数。 |
| **大模型审核** | 小模型先起草。大模型检查选中的片段，可以原样通过、局部修正或接手整步。 |
| **大模型接手** | 大模型可以直接处理复杂任务的第一步，也可以在遇到高风险操作、工具连续失败或证据不足时接手。 |

**均衡** 沿用已保存的调度策略。**质量优先** 会把草稿中的全部片段送审。**成本优先** 会省去部分可选审核。三种偏好对操作授权的要求相同。[调度总览截图](assets/zh-CN/specharness-routing.png) · [路由偏好详解](docs/chat-policy.md)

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

**仅小模型** 的通过数并列第一，每通过一题的费用最低。**自适应** 比 **子 Agent 固定选模** 少通过 1 次，每通过一题的费用高 7.4%。预估费用包括失败试次的开销。在 **同题胜负** 中选择 **仅固定选模成功**，即可查看只有固定选模通过的两对记录。

![自适应与子 Agent 固定选模按题号和轮次配对，共 24 对](assets/zh-CN/specharness-measured.png)

### 代码通过隐藏测试了吗？

另一组实测用 OpenCode 处理了 8 类共 40 道合成 Python 编程题。仅小模型和自适应各通过 **37/40**，仅大模型通过 **39/40**。同一道题要求拒绝 `None` 输入，三组都漏掉了这项检查。下一轮可以对比两种做法的效果，分别要求智能体为非法输入编写测试，或让模型多做一轮审核。

[首步路由消融实验](docs/routing-ablation.md)另选 9 道多文件题和 3 道常规对照题，固定逐步路由，对比 `off`、`local`、`llm`。可先用离线脚本验证流程，再决定是否运行付费实测。

[研究设计与结果](benchmarks/specharness_live/recorded/2026-12-15/README.zh-CN.md) · [逐题变化](benchmarks/specharness_live/recorded/2026-12-15/comparison.md) · [分题型编码结果](benchmarks/specharness_live/recorded/2026-12-15/coding/task-types.md) · [未通过的检查](benchmarks/specharness_live/recorded/2026-12-15/coding/failed-checks.json)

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
