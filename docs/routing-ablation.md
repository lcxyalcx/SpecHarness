# 首步路由消融实验

在相同的逐步路由下，复杂任务由大模型起步，能否提高通过率？小模型分类带来的收益能否覆盖额外调用的成本和耗时？[实验脚本](../benchmarks/specharness_live/run_routing_ablation.py)按题号和轮次配对，记录每一次模型调用及隐藏测试结果。

| 组别 | 主 Agent 每轮首步 | 后续步骤 |
| --- | --- | --- |
| `off` | 跳过分类，保留原有审核和升级规则 | 按工具回执逐步选模 |
| `local` | 使用工作台内置的中英文规则 | 同上 |
| `llm` | 小模型做结构化分类，分类内容无效时回退本地规则 | 同上 |

**先比较成功率，再看每成功一题的费用和平均耗时。** 重点看 `local − off` 的首步规则收益、`llm − local` 的分类增量和 `llm − off` 的总变化。三组都可能审核草稿或在中途切换模型。报告将首个带工具的任务请求中实际执行的模型与分类器的建议分开统计。

## 任务与验收

[9 道新题](../benchmarks/specharness_live/complex_tasks.py)各有 3 个 Python 文件，要求跨模块修改。[3 道常规题](../benchmarks/specharness_live/task_types.py)沿用原有题面和测试，用来观察简单任务的额外开销。原 40 题的实验流程仍可[单独运行](coding-study.md)。

| 类型 | 题目 | 主要验收点 |
| --- | --- | --- |
| 重构 | `catalog-aliases`、`slot-conflicts`、`nested-prices` | 别名环、区间边界、嵌套组合与原接口 |
| 迁移 | `event-envelope`、`settings-v2`、`quota-units` | 兼容旧数据、缺省与显式重置、无损单位转换 |
| 设计 | `dependency-batches`、`stock-journal`、`retry-queue` | 拓扑分批、库存事务回滚与去重、重试顺序 |
| 常规对照 | `clamp-ends`、`running-balance`、`page-window` | 数值边界、途中出现负值、分页 |

每个试次使用全新临时项目。OpenCode 只接收题面与起始文件，可读取、检索和编辑。退出后，独立 Python 进程执行项目目录外的隐藏测试。正常结束、执行至少一个测试且全部通过、无跳过才算成功。超时、调用或步数耗尽、测试失败均计失败。整批预算中止、缺乏有效计费回执或运行器异常会保留中止信息，缺少结项结果的试次不计为答错。

## 离线演练

在仓库根目录运行。需要 Git、Python 3.11 和 OpenCode 2.3.2。可用 `uv sync --locked --python 3.11` 安装项目开发依赖，缺少 OpenCode 时可用 `npm install --global @opencode/cli@2.3.2`。每次指定尚不存在的输出目录。

```sh
uv run --offline --locked python benchmarks/specharness_live/run_routing_ablation.py outputs/ablation-demo --scripted --workers 3
```

此命令无需密钥。OpenCode 通过本机网关执行真实文件读写，模型回复由[脚本](../benchmarks/specharness_live/scripted_routing.py)提供。脚本逐文件写入参考实现，模拟审核接受改动，按题型为复杂题和常规题返回预定分类。用量按序列化字符长度模拟。报告中的金额用于核对计费，耗时反映本机运行和测试开销。

2026 年 12 月 19 日在 Windows 上[演练一轮](../benchmarks/specharness_live/recorded/2026-12-19/routing-scripted/report.md)，三组各通过 12/12，共通过 117 项隐藏检查，核对了 291 条模拟调用回执。三组分别有 0、6、9 道题由大模型起步。`local` 在 `nested-prices`、`settings-v2`、`retry-queue` 上选择了小模型。这三题可用于检查分类分歧。脚本预先给定了答案与分类，不能据此推断真实模型的分类准确率、编码能力或经济性。

以下测试从[随仓库附带的实验记录](../benchmarks/specharness_live/recorded/2026-12-19/routing-scripted)复算两份报告，无需安装 OpenCode。

```sh
uv run --offline --locked pytest -q tests/specharness/test_routing_ablation_report.py -k recorded_rehearsal
```

## 付费实测

实测会向 OpenAI 发送合成项目内容并执行模型生成的代码。请使用适合执行生成代码的隔离环境。临时目录和受限工具仍与本机共享操作系统。程序读取进程中的 `OPENAI_API_KEY`，或在交互终端隐藏输入密钥。子进程使用隔离的配置，本机网关负责模型调用。

以下命令为 12 题 × 3 策略 × 3 轮，共 108 个试次。10 美元是示例预算上限。先试一道题时可以追加 `--cases catalog-aliases` 并把轮数改为 1。

```sh
uv run --offline --locked python benchmarks/specharness_live/run_routing_ablation.py outputs/ablation-live --live --budget-usd 10 --rounds 3 --workers 1
```

`uv --offline` 只限依赖解析，`--live` 仍会联网计费。轮数可选 1 至 5，默认 1。每道题随轮次轮换组别的提交顺序，串行跑三轮时每组各占一次首位、中位和末位。并发可选 1 至 3，默认 1。对比时延优先串行，避免同题三组争用本机资源。

- 两个模型沿用历史编码实验的 `gpt-4.1-mini-2025-04-14` 和 `gpt-4.1-2025-04-14`。温度为 0，选择性审核关闭随机抽查，保留无效输出接管。每次生成最多 1024 token，分类最多 192 token。
- 每试次最多 24 个网关步骤、24 次逻辑模型调用，分类、审核、重试审核和辅助请求共用上限。OpenCode 超时 270 秒，隐藏测试超时 30 秒。
- 单次运行预算大于 0 且不超过 30 美元。每次请求按最大上下文和输出预留，余额不足可能提前停止。[预留和重试规则](delegation-study.md#核对重试与费用)适用于分类请求。收到可计费但格式错误的分类会回退并计费。服务端拒绝或重试后仍缺有效回执会中止整批。另查未结算预留与实际账单。

## 复算与解读

以下命令只读取已有记录并重建报告。把路径换成实测目录可复算实测。

```sh
uv run --offline --locked python benchmarks/specharness_live/report_routing_ablation.py outputs/ablation-demo
```

| 文件 | 用途 |
| --- | --- |
| `plan.json` | 数据来源、实验 ID、题目和代码哈希、组别顺序、模型与单价、预算和完成情况 |
| `runs.jsonl` | 逐试次测试计数、首步分类与实际执行、步骤、用量、费用和耗时 |
| `ledger.jsonl` | 逐请求记录、缓存命中与未结算预留。尚未发出请求时可能不存在 |
| `report.md`、`report.json` | 总表、分题型结果、同题胜负、分类与回退开销、逐题首步及缺失情况 |

只将同题同轮三组均有结项结果的记录纳入比较，逐组用相同分母。先看 `Complex` 汇总的 9 道复杂题，再看 `Control` 的 3 道常规题。`All` 合并两类，反映本题库的任务比例。报告校验实验来源、试次身份、调用明细与账本。遇到中止时，先看完整配对数，再用新目录复跑缺失题的三组。

- **成功率**为通过次数除以纳入的试次数。两两对照列出仅左组通过、仅右组通过、都通过和都失败。成功率差用百分点表示。
- **每成功一题费用**为该组全部纳入试次的费用除以通过数，包含失败和分类开销。标准价按普通输入单价估算，另报缓存折后价。分类回退费用已计入总价。零通过时该比值为 `N/A`。
- **端到端耗时**用 `elapsed_s`，包含准备项目、运行 OpenCode 和隐藏测试，报告所有纳入试次的均值与中位数。`wall_elapsed_ms` 另存 OpenCode 执行时间。

三轮重复共享同一批题。即使跑满 108 个试次，仍只有 12 个不同任务。应结合逐题分歧和常规题开销分析，另用新题检验是否值得改变默认路由。
