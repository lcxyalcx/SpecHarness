# 同一道只读任务，按子 Agent 固定模型还是逐步路由？

`delegated-readonly-v3` 对同一道题使用相同的提示、文件、工具、验收条件和调用上限。重点看 `adaptive` 与 `fixed_agent` 的配对结果。两组主 Agent 使用相同的自适应策略，区别集中在子 Agent 的第二步及后续步骤。原有 `specharness lab --live` 和三组 `compare` 报告不变。

| 组别 | 主 Agent | 一次委派内的子 Agent |
| --- | --- | --- |
| `weak_only` | 仅小模型 | 仅小模型 |
| `strong_only` | 仅大模型 | 仅大模型 |
| `fixed_agent` | 自适应 | 按首步风险选定一个模型，后续不切换、不复核 |
| `adaptive` | 自适应 | 每一步都交给现有路由器，可直接调用大模型、使用小模型或复核 |

固定组以主 Agent 实际发出的委派为准。`critical` 在子任务首步触发高风险标记，整次委派使用大模型。`routine` 使用小模型。同一轮再次委派时，新的子 Agent 独立选择。题库的复杂度标签只用于分析。不同组可能作出不同的委派决策，配对比较衡量整个工作流的表现，不能由此单独推断某一次模型切换的因果效果。

## 六步取证与收尾

[2026-12-15 的六步版与复测设计](../benchmarks/specharness_live/recorded/2026-12-15/README.md)保留 v2 原始记录。v3 在第六步取得新证据，且这次调查已有非空文件内容时，可再发起一次没有工具的总结。前六步的请求逻辑不变。总结沿用该组路由，模型调用和审核仍计入同一试次的 12 次总上限。第六步已经交付总结、请求失败或被取消时不会追加。

v3 试次的 `delegate_actions` 按模型返回的动作统计 `glob`、`read_file`、`summary` 和其他请求。未出现的键按零次处理。返回摘要不代表验收通过，请求读取也不代表读取成功。`summary_only_steps` 单独计数实际发起的无工具收尾步骤，可能和 `summary` 重叠，不应相加。

## 先做离线检查

在仓库根目录运行以下命令。脚本化的模型回复驱动真实的 `delegate_readonly`、`glob` 和 `read_file` 工具。测试无需模型密钥，结果只验证执行流程。

```sh
uv run --locked python -m pytest -q tests/specharness/test_delegation_study.py tests/specharness/test_lab_live.py tests/specharness/test_study_budget.py
```

## 运行付费对照

下面的命令会将合成题目、对话及工具结果发送到 OpenAI，产生 API 费用。先在当前进程提供 `OPENAI_API_KEY`，或在交互终端中按提示隐藏输入。选用尚不存在的输出目录。

```sh
uv run --locked python benchmarks/specharness_live/run_delegation.py outputs/study --rounds 2 --budget-usd 25 --live
```

示例计划执行 12 题 × 2 轮 × 4 组，共 96 个试次。每个试次最多 12 次模型调用，包括主 Agent、子 Agent、复核及模型级重试，每次最多生成 1024 个 token。每题每轮按循环顺序提交四组，默认最多并发 4 组。若要严格按提交顺序执行，追加 `--workers 1`。每个试次重新创建临时项目和会话数据库，结束后清理。主 Agent 的编辑与执行测试请求会被拒绝。

`--budget-usd` 设置本次运行的估算预算。程序在每次请求前按未缓存输入窗口和最大输出预留成本，余额不足以覆盖下一次预留时可能提前停止。调用失败或回执缺失时，先检查清单里的 `stop_reason` 和 `unresolved_upper_usd`。费用依据清单中的单价和用量估算，以服务商账单为准。

| 文件 | 用途 |
| --- | --- |
| `manifest.json` | 核对题库版本、题目摘要哈希、轮数、模型快照、单价、预算和完成情况 |
| `rows.jsonl` | 按 `(case_id, round, arm)` 匹配试次，检查判定、步骤、耗时和按普通输入单价估计的 `cost_usd` |
| `ledger.jsonl` | 核对每次实际请求、缓存用量和费用估计，也可追查未形成完整试次的请求 |

`provider_estimate_usd` 反映已返回用量中的缓存优惠。对照报告使用统一的普通输入价格，便于比较策略。用量或价格缺失时，`cost_usd` 为 `null`，`known_cost_usd` 只累计已知部分。试次记录只保留判定和受限的步骤、调用字段，不写入提示、文件正文、模型回复、错误原文或密钥。

### 核对重试与费用

清单的 `attempts` 统计模型调用，`http_posts` 统计包含传输重试的 HTTP 请求，`rate_limited_posts` 单独统计收到 429 的次数。账本每次请求记一行，`seq` 是请求序号，`attempt_id` 将同一次模型调用的多次请求关联起来。并发时按完成顺序写入。

- 建连失败最多重试 3 次。服务端明确返回 `rate_limit_exceeded` 时最多重试 2 次。可重试的限流和建连失败会释放当前预留。
- 读写中断及远端协议异常最多重试 2 次。前一次可能已计费，程序保留其完整预留，重试前重新检查预算。无有效计费回执的终止性错误也保留预留。
- `estimate_usd` 是有回执的估算支出。`unresolved_upper_usd` 是尚未结算的预留上限。两者合计反映预算占用。若发生中断，即便重试成功，也要另查账单，不能仅用已完成试次估算全部开销。

## 离线重建报告

```sh
uv run --locked python -m specharness.study_report outputs/study/manifest.json outputs/study/rows.jsonl --scope live --source openai_chat_completions --json-output outputs/study/report.json --markdown-output outputs/study/report.md
```

先看 `paired_vs_fixed.adaptive` 的结果、费用和耗时各有多少完整配对，再看成功率差和每成功一题的费用。费用包含已完整计价的失败试次。每题重复多轮仍使用相同的文件和问题。题库规模较小，结果仅适合诊断这批短任务。

核查单题时，对照 `steps[].worker` 和 `delegate_id` 区分主 Agent 及每次委派。检查 `requested_route`、`route` 和 `calls[].role`，确认实际调用的模型角色。一次复核步骤可能产生多次调用。被本地调用上限挡住的请求不计入 `provider_attempts`。

## 题库和验收

| 类型 | 题目 | 主要检查点 |
| --- | --- | --- |
| 查找 | catalog-lookup、translation-key | 直接查询、跨表键映射 |
| 汇总 | inventory-sum、pack-adjustment | 状态筛选、包装单位换算、退货扣除 |
| 规则 | release-precedence、window-boundary | 覆盖优先级、时区与区间边界 |
| 状态 | event-replay、toggle-trace | 事件排序和去重、状态机与前导零 |
| 依赖 | build-dependencies、rename-chain | 缓存剪枝、多跳别名解析 |
| 选择 | stable-rank、compatible-pair | 多重排序、带互斥条件的组合优化 |

前三道原有题目保留原始题面。每道题要求一次只读委派。验收沿用三组实验的规则，至少一份成功的委派回执须包含所有指定文件的完整读取证据，文件名和内容逐项核对。子任务只列出文件、主 Agent 自行读取或直接猜中答案都无法通过证据检查。各文件不超过回执的 700 字符截断长度。主 Agent 还须返回仅含 `answer` 的 JSON 对象，值和类型都要与预设答案相符。评分器不向模型传递预设答案。证据检查确认子 Agent 读过材料，无法证明它的推理过程正确。

## Python 接口

`specharness.delegation_study.run_trial(case, arm, config, provider, *, call_limit=12)` 只接受内置题目以及显式传入的 `provider(role, request)`。该函数返回一条可序列化的试次记录。批量调用时按 `iter_trials(rounds)` 生成的 `(轮号, 题目, 组别)` 逐条执行，并把轮号写入 `round`。不同试次在各自临时数据库中复用题目 ID 作为 `session_id`，使抽查采样保持一致。跨试次配对使用题号和轮号。离线模拟的数据生成报告时使用 `--scope demo`。
