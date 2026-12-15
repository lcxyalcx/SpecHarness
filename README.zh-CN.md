# SpecHarness

**简体中文** · [English](README.md)

SpecHarness 是一个在本机运行的对话与编码工作台。接上你常用的大小模型，就能在浏览器里提问、查项目、改代码。工作台按步骤选模型，运行记录会告诉你每一步用了哪个模型、为什么升级，以及估算费用。

[📦 下载 v0.3.1][release] · [🐍 Python wheel][wheel] · [📖 使用指南](docs/specharness.md)

**版本选择**　下载链接指向已发布的 v0.3.1。要体验首页逐步回放、会话产出、任务模板和浏览器配对评测，请[从当前源码启动](#从源码启动)。本次源码更新还调整了工具失败后的路由和项目测试复检。

![SpecHarness 对话首页的逐步回放，当前步骤为大模型审核](assets/specharness-replay.png)

*离线演示第 2 步，共 7 步。大模型审核并修复了一个代码片段。* [查看调度总览截图](assets/specharness-routing.png)

当前源码默认使用英文。点击导航栏中的 **中文** 可切换界面语言。

## 🚀 开始使用

| 系统 | 下载 | 启动 |
| --- | --- | --- |
| Windows x64 | [Windows ZIP][windows] | 完整解压，双击 `SpecHarness.exe`。 |
| macOS | [Apple 芯片（arm64）][mac-arm64] · [Intel（x64）][mac-x64] | 解压后在终端进入该目录，运行 `./SpecHarness`。 |
| Linux | [x64][linux-x64] · [ARM64][linux-arm64] | 解压后在终端进入该目录，运行 `./SpecHarness`。 |

工作台默认在浏览器打开 [127.0.0.1:18765](http://127.0.0.1:18765/)。也可以手动访问该地址。从终端启动时按 `Ctrl+C` 停止。

Linux 便携包在 Ubuntu 22.04 上构建。其他发行版也可以使用下面的 Python 安装方式。

**Python 3.10+**　三个系统也可以用 [wheel][wheel] 安装。在虚拟环境中切换到下载目录，再运行以下命令。

```console
python -m pip install ./specharness-0.3.1-py3-none-any.whl
specharness
```

[Python 源码包][sdist] · [源码 ZIP][source] · [SHA-256 清单][checksums]

### 第一次打开

1. 在 **模型配置** 里填好两套兼容 Chat Completions 的端点地址、模型 ID 和所需密钥。保存后可以用 **测试连接** 检查连接。
2. 到 **对话** 里发一条消息。想让助手看代码，先点 **绑定项目**，再在对话里确认文件修改或测试请求。
3. 到 **运行记录** 看每一步的模型、审核结果、token 用量和估算费用。

想先看看怎么调度？打开 **调度总览**，切到 **离线演示**，点 **运行离线演示**。

![SpecHarness 对话首页，可绑定项目、选择模板和调度偏好](assets/specharness-workbench.png)

已有客户端也可以把请求发到本机 `POST /v1/chat/completions`，模型名填 `specharness`。 [使用与接入指南](docs/specharness.md)

## 当前源码中的工作流程

1. 在新对话点 **离线演示**，暂停或逐步查看三条调度路径。已有对话点 **运行轨迹 → 查看完整记录 → 回放步骤**，只回看记录，不会重跑工具。[回放与筛选](docs/specharness.md#查看调度总览)
2. 在输入框下方点 **任务模板**，或单独输入 `/templates` 后按 Enter。选择「审查变更」等模板，插入草稿，补充文件位置和验收条件再发送。个人模板保存在当前浏览器站点。[管理与导出模板](docs/templates.md)
3. 多个会话可以同时运行。按 **待确认** 找到需要授权的操作，核对差异后允许或拒绝。点 **产出** 可按轮次查看代码、工具结果和写入摘要。授权和实际写入分别记录。[跟进会话与回看产出](docs/workbench.md)
4. 内置测试失败、零用例或全部跳过时，工作台会要求复检。逐一核对各运行器的结果，后续写入会使之前的复检结果失效。复检未完成时，终端 `--headless` 返回 1。[按步路由与恢复](docs/routing.md)
5. 新建对话时，在输入框下方选择 **质量优先**、**均衡** 或 **成本优先**。首次发送后，会话保留所选偏好。打开 **产出** 可查看允许、拒绝和停止的次数及确认等待时长。[会话路由偏好与人工介入](docs/chat-policy.md)
6. 对话结束后，打开 **产出 → 评价与导出**，记录已解决、部分解决或未解决，按需选一个主要原因。可在本机下载会话摘要（JSON），查看评价、路由偏好、介入统计、步数和估算费用。[会话评价](docs/chat-policy.md#评价与导出)

## 🧭 模型怎么配合

- **小模型直出**　读文件、有明确位置的小改动、有证据支持的简短回答，通常由小模型完成。网关会校验工具参数和输出格式。
- **大模型审核**　小模型先起草，大模型检查有疑点的部分，可以接受、局部修复，也可以接手整步。这是 Draft-Verifier 的工作方式。
- **大模型接手**　关键步骤、连续工具失败，或子任务缺少可用证据时，直接请大模型处理。下一步根据新的结果重新选模型。

独立的只读调查可以交给子 Agent。它会把实际读取的证据和结论一起带回来，供父 Agent 核对。关键子任务从大模型开始，后续仍按步调度。默认的选择性审核使用严格 JSON Schema，配置页可以测试大模型端点是否支持。 [调度规则与回执格式](docs/specharness.md#路由与局部修复)

## 🧪 跑一轮评测

用脚本化模型跑一轮，看看直出、审核、修复、接手和失败恢复各怎么走。

```console
specharness lab --json
```

当前源码支持把上面的命令输出保存为 JSON 报告。在 **调度总览 → 配对评测** 点 **导入 JSON**，或直接点 **运行离线评测**。五道脚本题各跑三种策略，费用来自模拟用量。切换自适应和仅小模型两组，分别与仅大模型比较，查看逐题结果、有效配对数和去掉最慢一对后的变化。[浏览器评测](docs/evaluation.md)

[查看离线配对评测截图](assets/specharness-evaluation.png)。图中使用脚本数据，本机耗时不能用于判断真实模型的速度。

已有同题运行记录时，保持工作台运行，按[配对清单格式](docs/paired-evaluation.md)填写每题的会话 ID。以下命令从工作台读取已有结果，生成可导入的报告。

```console
specharness compare manifest.json --json > report.json
```

想用自己的模型跑同题对照，先保存模型端点和 token 单价。实测会发出 API 请求并计费，鉴权端点使用环境变量提供密钥。

```console
specharness lab --live --rounds 1 --json
```

Lab 的目标是任务成功率达到 **86%**，平均端到端耗时降低 **27%**，每成功任务 API 费用降低 **75.1%**。两项降幅都与同题仅大模型组比较，费用包含失败试次的调用。实测命令加上 `--require-lab-targets` 即可按完整的配对数据核对这些目标。 [评测口径与历史结果](docs/specharness.md#specagent-lab)

**历史结果的适用范围**　冻结的五道编码题各跑三轮，协同组成功 7/15，仅大模型组成功 8/15。平均耗时降幅约 36.8%，去掉最慢的一对后仅约 1.6%。每成功任务 API 费用降幅按一位小数显示为 75.1%。这组数据受单个慢样本影响较大，无法说明当前源码在其他任务上能达到上述目标。[历史评测方法](benchmarks/specharness_live/README.md)

### 四组只读委派研究

在 **调度总览 → 配对评测 → 查看实测结果** 打开历史记录，无需配置 API。2026 年 12 月 15 日的六步版实测覆盖 12 道合成任务、2 轮、4 组。子 Agent 固定选模通过 22/24，按步路由通过 20/24。点击 **同题胜负** 即可检查差异题。[实测结果与复测设计](benchmarks/specharness_live/recorded/2026-12-15/README.zh-CN.md) · [如何复盘](docs/evaluation.md#复盘一组模型实测)

独立研究在同一批合成只读任务上比较 **子 Agent 固定选模**、**自适应**、**仅大模型** 和 **仅小模型**。固定组在每次委派内使用同一个模型，主 Agent 仍逐步调度。真实运行会调用 OpenAI 并产生 API 费用，需要显式指定预算。[题库、验收和运行命令](docs/delegation-study.md)

用保存的试次记录在本机生成报告，到 **调度总览 → 配对评测 → 导入 JSON** 打开。报告在浏览器本地解析，可查看每项指标的配对覆盖、任务类型和路由分布，并按逐题诊断筛选。[生成与阅读四组报告](docs/study-report.md)

切换到 **允许收尾**，查看相同调用上限下的第二批记录。四组汇总通过数从 79/96 变为 90/96，按步路由仍比固定选模少通过 1 次。两批使用相同题库，模型回复可能变化，结果只用于定位问题。[逐题变化](benchmarks/specharness_live/recorded/2026-12-15/comparison.md) · [工作台实测截图](assets/specharness-measured.png)

### 八类编码任务

使用 OpenCode 和真实模型处理 40 道合成 Python 题，每题分别由仅小模型、按步路由和仅大模型处理。五类任务三组均通过全部隐藏测试，跨模块对齐任务则分别通过 3/5、4/5 和 4/5。三组在同一道题上都漏过了空值处理要求。[查看 120 次编码实测](benchmarks/specharness_live/recorded/2026-12-15/coding/task-types.md) · [失败检查与分析](benchmarks/specharness_live/recorded/2026-12-15/README.zh-CN.md) · [复跑说明](docs/coding-study.md)

## 从源码启动

使用当前仓库的代码。在 `pyproject.toml` 所在目录执行以下命令。下载区的源码 ZIP 固定在 v0.3.1。

```console
uv sync --locked --python 3.11.16
uv run --locked specharness
```

在另一个终端验证锁定依赖下的测试和离线 Lab。需要可选依赖的测试可能跳过。未激活虚拟环境时，其他 `specharness` 命令也可以加上 `uv run --locked` 前缀。

```console
uv run --offline --locked pytest -q
uv run --offline --locked specharness lab --json
```

在 Windows x64 上构建发行包。

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1
```

在 macOS 或 Linux 上为当前系统和 CPU 架构构建便携包。

```bash
bash packaging/unix/build.sh
```

默认产物目录为 `outputs/product/`。

## 来源与许可

SpecHarness 基于 SpecAgent 的模型协同研究与开源实现。 [原项目、论文与基准](README.SpecAgent.md) · [MIT 许可证](LICENSE) · [第三方声明](NOTICE)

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
