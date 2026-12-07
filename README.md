# SpecHarness

**简体中文** · [English](README.en.md)

SpecHarness 是一个在本机运行的对话与编码工作台。接上你常用的大小模型，就能在浏览器里提问、查项目、改代码。工作台按步骤选模型，运行记录会告诉你每一步用了哪个模型、为什么升级，以及估算费用。

[📦 下载 v0.3.1][release] · [🐍 Python wheel][wheel] · [📖 使用指南](docs/specharness.md)

![SpecHarness 调度总览，展示小模型直出、大模型审核和大模型接手三条路线](assets/specharness-routing.png)

*调度总览 · 四周模拟使用记录，热力图显示最近七天。*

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

1. 在 **模型配置** 里填好两套兼容 Chat Completions 的端点地址、模型 ID 和所需密钥。保存后可以用 **测试已保存的端点** 检查连接。
2. 到 **对话** 里发一条消息。想让助手看代码，先点 **绑定项目**，再在对话里确认文件修改或测试请求。
3. 到 **运行记录** 看每一步的模型、审核结果、token 用量和估算费用。

想先看看怎么调度？打开 **调度总览**，切到 **离线演示**，点 **运行离线演示**。

![SpecHarness 项目对话，展示子 Agent 的调查回执、测试授权和运行结果](assets/specharness-workbench.png)

已有客户端也可以把请求发到本机 `POST /v1/chat/completions`，模型名填 `specharness`。 [使用与接入指南](docs/specharness.md)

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

想用自己的模型跑同题对照，先保存模型端点和 token 单价。实测会发出 API 请求并计费，鉴权端点使用环境变量提供密钥。

```console
specharness lab --live --rounds 1 --json
```

Lab 的目标是任务成功率达到 **86%**，平均端到端耗时降低 **27%**，每成功任务 API 费用降低 **75.1%**。两项降幅都与同题仅大模型组比较，费用包含失败试次的调用。实测命令加上 `--require-lab-targets` 即可按完整的配对数据核对这些目标。 [评测口径与历史结果](docs/specharness.md#specagent-lab)

## 🛠️ 从源码启动

克隆仓库或解压源码 ZIP，在 `pyproject.toml` 所在目录运行。

```console
uv sync --locked --python 3.11.16
uv run --locked specharness
uv run --locked pytest -q tests/specharness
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
