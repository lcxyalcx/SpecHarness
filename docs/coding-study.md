# OpenCode 编码题三组对照

`run_coding_study.py` 使用仓库里 `task_types.CASES` 的 40 道合成 Python 编码题，覆盖修复、实现、契约调整、非法输入、拆分入口、跨模块对齐、兼容扩展和失败回滚。每道题都交给仅小模型、自适应和仅大模型三组。每个试次从新的临时目录开始，OpenCode 退出后用独立的隐藏测试验收。通过要求 OpenCode 正常完成，测试实际执行、全部通过且没有跳过。这个实验衡量编码工作流，子 Agent 选模请看[只读委派对照](delegation-study.md)。

## 离线验证

在仓库根目录运行。默认使用替代进程和模拟 HTTP 客户端，无需模型密钥。

```sh
uv run --offline --locked python -m pytest -q tests/specharness/test_study_budget.py tests/specharness/test_coding_study.py
```

安装 Git 与 OpenCode 2.3.2 后，以下 PowerShell 命令可实测本机网关、文件编辑与隐藏测试。脚本注入模拟模型，只在本机回环地址通信。脚本提供了修复代码，不能据此评估模型能力。

```powershell
$env:SPECHARNESS_OPENCODE_SMOKE = "1"
uv run --offline --locked python -m pytest -q tests/specharness/test_coding_study.py -k local_cli
Remove-Item Env:SPECHARNESS_OPENCODE_SMOKE
```

## 付费运行

以下示例会调用 OpenAI，并运行模型生成的 Python 代码。请在适合运行生成代码的隔离环境中执行。需要可用的 Git、OpenCode 2.3.2、项目开发依赖，以及交互终端隐藏输入的密钥或当前进程提供的 `OPENAI_API_KEY`。命令读取后从自己的进程环境移除该变量。仅主进程持有真实的 HTTP 授权，OpenCode 使用临时配置和本机网关。隐藏测试使用独立的 Python 进程。临时目录和环境白名单无法提供操作系统沙箱级隔离。

```sh
uv run --locked python benchmarks/specharness_live/run_coding_study.py outputs/coding-study --live --budget-usd 20
```

输出目录必须尚未创建。默认计划执行 120 个试次。追加 `--cases clamp-ends` 可只跑一道题的三组。每题按轮换顺序提交三个试次，`--workers` 可设 1 至 3，默认 3。每组均限制 24 个网关步骤、24 次模型调用、每次最多生成 1024 个 token，OpenCode 单次运行超时 270 秒。复核与辅助调用共用单试次上限。保留工具定义、工具选择、并行工具设置以及非空停止序列，由网关负责将非流式模型回复转换为本地流式输出。

预算以美元为单位，每次启动单独计算，允许范围为大于 0 且不超过 30。程序与只读评测共用[预留和重试规则](delegation-study.md#核对重试与费用)。每次向服务商发请求前按完整窗口和最大输出做预留。多个在途调用同时占用预算。尚有余额也可能因预留不足而提前停止。已知估算支出和未结算预留分别在 `estimate_usd` 与 `unresolved_upper_usd` 中列出。重试后的未结算请求需要另查账单。每次重启都要为此前运行的支出和未结算预留留足余量。

## 查看进度与结果

- `plan.json` 每批更新。查看 `completed_trials`、`complete_cases`、`stop_reason`，核对模型快照、生成上限和预算。
- `runs.jsonl` 逐条写入已结项试次，包括测试计数、步骤、调用、耗时和费用。单题调用耗尽属于失败。全局预算中止、模型服务异常和无法启动的试次不计入失败。
- `ledger.jsonl` 逐条记录请求和回执。一个逻辑调用可有多个 HTTP 请求。未发送任何请求时可没有此文件。

仅当所选题目三组都已结项，才可用原有命令生成各类题目的成功数和按普通输入价格估算的成本。

```sh
uv run --offline --locked python benchmarks/specharness_live/report_task_types.py outputs/coding-study
```

若程序中止，先核对 `complete_cases`，只比较三组齐全的题目。可用 `--cases` 加未完成题目列表和新的输出目录重新执行，避免将上次缺失的试次当作失败。报告文件不保存模型回复、请求正文、API 密钥、本地项目路径或进程日志。
