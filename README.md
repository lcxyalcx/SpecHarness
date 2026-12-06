# SpecHarness

SpecHarness 是在本机浏览器中使用的对话与编码工作台。连接自己的大小模型 API 后，可以继续已有对话、绑定本机项目，或让兼容客户端使用同一个调度网关。工作台记录每一步的模型、审核决定、token 用量和估算费用。

[下载 Windows x64](https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.0/SpecHarness-Windows-x64.zip) · [Python 安装](#python-310) · [首次使用](#首次使用)

![SpecHarness 对话工作台的示例项目会话，展示子 Agent 回执、测试授权和执行结果](assets/specharness-workbench.png)

## 下载与安装

打开 **v0.3.0** 的 **Assets**，按系统选择安装包。 [GitHub Release](https://github.com/lcxyalcx/SpecHarness/releases/tag/v0.3.0)

### Windows x64

1. 下载 [SpecHarness-Windows-x64.zip](https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.0/SpecHarness-Windows-x64.zip)，将完整压缩包解压到本机目录。
2. 双击解压后的 `SpecHarness.exe`。工作台会在默认浏览器打开。也可访问 [本机工作台](http://127.0.0.1:18765/)。

### Python 3.10+

下载 [Python wheel](https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.0/specharness-0.3.0-py3-none-any.whl)。在已激活的 Python 虚拟环境中切换到文件所在目录，执行以下命令。

```console
python -m pip install ./specharness-0.3.0-py3-none-any.whl
specharness
```

发行页还提供源码和校验文件。 [Python 源码包](https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.0/specharness-0.3.0.tar.gz) · [GitHub 源码 ZIP](https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.0/SpecHarness-0.3.0-GitHub-source.zip) · [SHA-256 校验清单](https://github.com/lcxyalcx/SpecHarness/releases/download/v0.3.0/SHA256SUMS.txt)

## 首次使用

1. 打开 **模型配置**，为小模型和大模型分别填写兼容 Chat Completions 的服务地址、模型 ID 和所需的 API 密钥。保存后，可点击 **测试已保存的端点** 检查连接。
2. 回到 **对话**，输入一条消息。处理本机项目时，先选择 **绑定项目**，再在对话中确认需要授权的文件操作或测试。
3. 打开 **运行记录** 查看每步用了哪个模型、为何触发审核或接手，以及用量和费用。想先试用界面，可在 **调度总览** 切到 **离线演示** 并运行示例，该操作使用本地模拟数据。

兼容客户端可调用 `POST /v1/chat/completions`，模型名填 `specharness`。 [使用与接入指南](docs/specharness.md)

![SpecHarness 调度总览中的三种模型路径、草稿接受率和步均费用](assets/specharness-routing.png)

上图使用离线演示数据。

## 按步骤调度与 Draft-Verifier

| 步骤 | 模型选择 |
|---|---|
| 低风险且易核验的读操作、小改动和有证据支持的短结论 | 小模型生成结果，由网关校验工具参数和输出契约。 |
| 有疑点的动作、委派请求或依赖子 Agent 结论的步骤 | 小模型先起草，大模型核对目标片段与证据，决定接受、局部修复或接手。 |
| 关键步骤、连续工具失败或缺乏可用证据的子任务回执 | 大模型直接处理。下一步根据新的工具结果重新评估。 |

内置运行时支持把独立的只读调查交给子 Agent。委派包含目标、验收条件和复杂度，关键调查的首步直接使用大模型。子 Agent 回传实际工具证据和结论，父任务在依赖调查结果时触发审核。模型配置默认启用选择性审核，大模型端点可在配置页测试严格 JSON Schema 支持。[路由规则与回执格式](docs/specharness.md#路由与局部修复)

## SpecAgent Lab

使用脚本化模型运行离线三组对照，检查是否走过小模型直通、审核接受、参数修复、大模型接手以及失败恢复等路径。费用按模拟 token 用量估算，耗时为本机执行时间。

```console
specharness lab --json
```

保存端点与 token 单价后，可在同题上比较仅小模型、自适应调度和仅大模型。实测会调用配置的 API 并产生费用。若使用鉴权端点，请在从终端运行的进程中提供配置引用的环境变量密钥。

```console
specharness lab --live --rounds 1 --json
specharness compare manifest.json --require-lab-targets
```

`lab --live` 与 `compare` 都支持 `--require-lab-targets`。项目目标为至少 **86% 任务成功率**、**27% 平均端到端耗时降幅**和 **75.1% 每成功任务 API 费用降幅**。两个降幅都以同题仅大模型组为基线，成本纳入失败试次。目标判定要求完整的真实模型配对，历史试验结果与离线回归可在使用指南中查阅。[评测口径](docs/specharness.md#specagent-lab)

## 从源码运行与构建

解压 GitHub 源码归档或检出 `v0.3.0` 后，在包含 `pyproject.toml` 的目录运行下列命令。uv 会使用 `uv.lock` 中锁定的依赖。

```console
uv sync --locked --python 3.11.16
uv run --locked specharness
uv run --locked pytest -q tests/specharness
uv run --locked specharness lab --json
```

在 Windows x64 上安装 uv 后，可构建 EXE、Windows ZIP、wheel、Python 源码包和 GitHub 源码归档，并生成 `SHA256SUMS.txt`。默认输出目录为 `outputs/product/SpecHarness-0.3.0/`。使用 `-OutputRoot` 可以选择新的构建目录。

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1
```

## 来源与许可

SpecHarness 基于 SpecAgent 的模型协同研究与开源实现。原项目的论文、基准和署名保存在上游说明中。[原项目说明](README.SpecAgent.md) · [MIT 许可证](LICENSE) · [第三方声明](NOTICE)
