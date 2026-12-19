# 交付前独立反例复验与 30 个工程任务

原有用例通过后，工作台可以再问一次「什么输入能暴露一个看似正确的补丁？」。例如每满 25 元发一张券，只有 24 和 25 的检查无法区分按整倍数发券和最多发一张券。复验用 50 元订单检查是否发了两张，再以同一条断言验证修复。

![独立反例复验示例，50 元订单首次只发一张券，修复后发两张](../assets/zh-CN/specharness-challenge.png)

## 在工作台中使用

绑定可信的 Python 项目，启用自动验收，选择自动、独立验收或前后对照。展开 **失败恢复 · F** 选择策略。旧对话和未指定策略的调用默认使用 F，G 和 H 仍可用。

| 策略 | 智能失败恢复 | 交付前反例复验 |
| --- | --- | --- |
| F | 无，保留原有两轮修复 | 无 |
| I | 停滞检测、独立诊断、重新规划、经批准恢复检查点 | 无 |
| J | 同 F | 有 |
| K | 同 I | 有 |

工作台服务已经运行时，可在终端执行 `specharness run --project . --checks auto --recovery K "Fix cumulative voucher counts for each full 25 units."`。也可通过 `POST /api/chats/{id}/messages` 发送 `"acceptance": true`、`"acceptance_mode": "auto"`、`"recovery_policy": "K"`。日常项目命令使用配置的模型，可能产生费用。

1. 原有验收用例、指定测试和项目测试全部通过才触发复验。原有测试未通过时继续按原策略处理，未执行的复验不计为通过。
2. J 和 K 对这次任务请求一次独立大模型调用。独立上下文只提供任务、验收条件和既有独立测试源码。复验 Agent 没有工具、编码历史、当前补丁、项目记忆或外部判题数据。模型必须为每个预期值说明理由。模型推断仍可能出错，请在授权时检查断言。
3. 宿主限定 1 至 3 个新输入，使用原有项目 API、字面量参数和直接相等断言。输入与原验收样例去重。复杂的状态交互和需要外部服务的任务可能无法构造符合限制的反例。无法明确预期时显示待确认问题。脚本无效、拒绝授权、运行异常、跳过、回执缺失或代码已变化都不能宣告完成。
4. 新脚本单独请求授权。授权原验收脚本不会授权反例。运行后仅明确失败的断言进入修复。编码 Agent 获得失败输入、预期和回执。修复后先复跑原测试，再复跑冻结的反例，两个环节共用两次修复机会。交付报告保留原先失败和本轮复测的依据。I/K 的[检查点恢复限制](recovery-study.md)不变。

## 结果与解读

[完整配对报告](../benchmarks/specharness_live/recorded/engineering-v1/report.md) · [逐试次记录](../benchmarks/specharness_live/recorded/engineering-v1/runs.jsonl) · [试次安排与任务指纹](../benchmarks/specharness_live/recorded/engineering-v1/plan.json) · [机器可读报告](../benchmarks/specharness_live/recorded/engineering-v1/report.json)

每题每组执行一次。30 题共 120 个完整试次，外部判题使用 84 个与验收、反例和项目测试分离的样例。交付要求同时声明完成和通过该题全部外部检查。四组均没有外部通过但未声明完成的试次。

| 组 | 外部通过并交付 | 虚假完成 / 完成声明 | 模拟总美元 | 每次交付模拟美元 | 平均 / P95 秒 | 模拟审批次数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F | 14/30 | 14/28 | 0.482629 | 0.034473 | 1.691 / 2.668 | 146 |
| I | 16/30 | 14/30 | 0.523809 | 0.032738 | 1.629 / 2.434 | 144 |
| J | 22/30 | 6/28 | 0.603838 | 0.027447 | 2.521 / 4.266 | 206 |
| K | 24/30 | 6/30 | 0.648980 | 0.027041 | 2.561 / 5.654 | 206 |

- J 相比 F、K 相比 I 各多交付 8 题。`wb-read-pages` 的第一次修改只处理非零偏移。复验补了首段还有后续分页的情况，外部检查另测从零开始的分页和空的后续标记。
- I 相比 F、K 相比 J 各多交付 2 题，分别是 `wb-test-verdict` 和 `tools-cache-provenance`。本组没有发生检查点恢复，无法评估恢复检查点的单独收益。
- 四组共同漏掉 6 题，分别为 `wb-runner-selector`、`wb-task-telemetry`、`wb-disconnect`、`tools-schema-links`、`tools-context-view`、`tools-cli-finish`。例如带文件路径的 pytest 选择器通过了复验，但没有路径的参数化测试名仍有遗漏。
- K 比 F 每次有效交付的模拟成本低 21.6%，总模拟费用高 34.5%，多 60 次模拟审批。耗时包含工作台内的确认等待，单独记录外部判题时间。P95 采用最近秩。小样本及本机负载均会影响计时。

**离线设计的局限。** 四组使用相同的预设候选修改、验收和外部判题。脚本不接收策略组名，按失败回执尝试参考修复。候选与参考版本的逐行差异在一行以内时直接修复，更大改动需要独立诊断提示。每题预设一个反例。候选错误和输入经过有意挑选，以覆盖漏检、恢复、继续失败和一次通过的路径。结果只能说明流程按设计运作，无法估计实际缺陷分布或模型能力。不同于上轮 12 个合成项目，本轮使用仓库源码片段，两个实验的成功率不宜直接纵向比较。

## 复现和实测

在仓库根目录安装锁定依赖。前两条命令只需本地文件。报告可以从已生成的记录重建。输出目录必须是新路径。

```sh
uv run --offline --locked python benchmarks/specharness_live/audit_engineering_cases.py
uv run --offline --locked python benchmarks/specharness_live/run_engineering_study.py outputs/engineering-demo
uv run --offline --locked python benchmarks/specharness_live/report_recovery_study.py outputs/engineering-demo
```

若本地已有完整提交对象，可以在第一条命令后加 `--git`，逐一核对 30 个参考函数和 18 个历史起点。深度检查还依赖早期分支中的 `d71b149` 与 `5360c57` 等提交，脚本不会自动下载。常规离线验证不需要这些对象。

**可选付费实测。** 本轮只验证了本地 HTTP 模拟服务。请在交互式终端和可信隔离环境中运行。示例使用 POSIX Shell，`SPECHARNESS_CONFIG` 指向带模型、价格和凭据环境变量名的工作台配置文件。`uv --offline` 仅限制依赖安装，显式 `--live` 会将提示、项目代码、回执和测试发给服务商。

```sh
uv run --offline --locked python benchmarks/specharness_live/run_engineering_study.py outputs/live-pilot --live --config "$SPECHARNESS_CONFIG" --budget-usd 3 --cases wb-read-pages tools-cache-provenance --arms F I J K --rounds 1
```

- 指定 `--cases` 选择任务，`--arms` 至少两组，`--rounds` 允许 1 至 5 轮。要选择全部 30 题，可将示例的两个题名替换为 `$(uv run --offline --locked python benchmarks/specharness_live/run_engineering_study.py --list-cases)`。预算耗尽时批次会提前停止。
- 每轮按任务轮换组别起始顺序。每个试次使用全新的临时项目、内置编码工具和相同的路由及审批设置。实测不向模型提供参考解、预设补丁或外部判题向量。只可改动 `core/target.py`。每次编辑、恢复、测试和最终外部判题都须逐次输入 `yes`。代码会在本机运行，临时目录和工具白名单不能替代沙箱。
- 单次运行总预算范围为大于 0 至 30 美元。每试次最多 40 次模型调用，每次最多 4096 输出 token。沿用[预算预留和结算协议](recovery-study.md)。实际费用取决于服务商计费规则，建议同时配置服务商限额。
- 拒绝授权、预算不足、调用无法结算或判题中断时，保留已完成记录和账本。报告对同一题同一轮配齐所选策略后才计入比较，未配齐部分的已结算成本仍计入总费用。外部判题使用单独解释器。项目普通打印与判题回执隔离，候选导入失败计入测试错误。判题进程故障标记 `judge_failed`。
- 离线成本使用紧凑 JSON 字节数除以 4 向上取整估算 token。每百万输入/输出的模拟美元单价为小模型 0.4 / 1.6 和大模型 2 / 8。审批统计来自工作台的编辑、测试和恢复事件。外部判题确认单独进行。

## 30 个工程任务的来源

[工作台任务](../benchmarks/specharness_live/engineering_workbench.py) · [SpecAgent 与评测工具任务](../benchmarks/specharness_live/engineering_tools.py) · [源码快照](../benchmarks/specharness_live/engineering_fixtures/)

固定源自本仓库的 30 个不同函数或方法。18 题保留历史版本，12 题在真实实现上有意移除部分行为。每题只将相关代码、必要依赖和测试适配层放入隔离项目。外部资源用固定替身，完整工作区不进入模型上下文。适配器统一使用字符串输入和输出。每题有一个冒烟测试、两个原验收样例、一个复验输入和至少两个外部样例。共 204 个不同用途的样例。下表指向每题的固定源码。

| 任务 | 场景 | 目标符号 | 起点 | 参考版本 |
| --- | --- | --- | --- | --- |
| `wb-read-pages` | 分页读取完整性 | `_read_text` | [bdce576](https://github.com/lcxyalcx/SpecHarness/blob/bdce576d06c58bf53018c8d0cd97d2a7efd4c68f/src/specharness/selective.py) | [19276c9](https://github.com/lcxyalcx/SpecHarness/blob/19276c93c354ec7f974b39a20ee24f4e8456d403/src/specharness/selective.py) |
| `wb-test-verdict` | 测试摘要与失败回执冲突 | `_confirmed` | [19276c9](https://github.com/lcxyalcx/SpecHarness/blob/19276c93c354ec7f974b39a20ee24f4e8456d403/src/specharness/selective.py) | [22b11d1](https://github.com/lcxyalcx/SpecHarness/blob/22b11d12461639cf1ff3676687d90d706e46b8f9/src/specharness/selective.py) |
| `wb-delegate-proof` | 委派工具执行证据 | `_valid_delegation_receipt` | [bdce576](https://github.com/lcxyalcx/SpecHarness/blob/bdce576d06c58bf53018c8d0cd97d2a7efd4c68f/src/specharness/selective.py) | [19276c9](https://github.com/lcxyalcx/SpecHarness/blob/19276c93c354ec7f974b39a20ee24f4e8456d403/src/specharness/selective.py) |
| `wb-cohort-roles` | 评测策略与调用角色匹配 | `_policy_matches` | [2216ea6](https://github.com/lcxyalcx/SpecHarness/blob/2216ea6681471c300e9fa062f142c9a1950ff5e4/src/specharness/study_report.py) | [7b2dfbb](https://github.com/lcxyalcx/SpecHarness/blob/7b2dfbbdfa54c638884628a4a6f89b47be1ebc69/src/specharness/study_report.py) |
| `wb-delivery-mode` | 验收模式选择 | `resolve_mode` | [ae6a1ab](https://github.com/lcxyalcx/SpecHarness/blob/ae6a1ab17e73f65b06aaac13edfbd1bdf3add323/src/specharness/delivery.py) | [4bfdd4a](https://github.com/lcxyalcx/SpecHarness/blob/4bfdd4aedc4537cb4763ed2efbefc9f49b138d25/src/specharness/delivery.py) |
| `wb-case-errors` | 清单校验与错误提示 | `parse_cases` | [bdce576](https://github.com/lcxyalcx/SpecHarness/blob/bdce576d06c58bf53018c8d0cd97d2a7efd4c68f/src/specharness/compare.py) | [f4cb355](https://github.com/lcxyalcx/SpecHarness/blob/f4cb355572064d80cc7521b05ccba8197e39179c/src/specharness/compare.py) |
| `wb-runner-selector` | 测试运行器识别 | `_runner` | [671045b](https://github.com/lcxyalcx/SpecHarness/blob/671045b7bdcded5713b9d18541d31d0f8754f276/src/specharness/acceptance.py) | [ae6a1ab](https://github.com/lcxyalcx/SpecHarness/blob/ae6a1ab17e73f65b06aaac13edfbd1bdf3add323/src/specharness/acceptance.py) |
| `wb-failure-evidence` | 修复诊断中的失败证据 | `_diagnostics` | [ae6a1ab](https://github.com/lcxyalcx/SpecHarness/blob/ae6a1ab17e73f65b06aaac13edfbd1bdf3add323/src/specharness/acceptance.py) | [4bfdd4a](https://github.com/lcxyalcx/SpecHarness/blob/4bfdd4aedc4537cb4763ed2efbefc9f49b138d25/src/specharness/acceptance.py) |
| `wb-task-telemetry` | 会话计费与干预统计 | `_telemetry` | [2b59f17](https://github.com/lcxyalcx/SpecHarness/blob/2b59f173ef68be576a03eae7393cc1e030c76639/src/specharness/store.py) | [8a7c285](https://github.com/lcxyalcx/SpecHarness/blob/8a7c2856ff880a221cbb4852fdc9a14fb39a46c4/src/specharness/store.py) |
| `wb-suite-regressions` | 回归测试消失或跳过 | `_check` | [d71b149](https://github.com/lcxyalcx/SpecHarness/blob/d71b149edd424850d2faf00440d9f3448b0a2ee9/src/specharness/acceptance.py) | [671045b](https://github.com/lcxyalcx/SpecHarness/blob/671045b7bdcded5713b9d18541d31d0f8754f276/src/specharness/acceptance.py) |
| `wb-run-only` | 仅运行测试的请求识别 | `eligible` | [d71b149](https://github.com/lcxyalcx/SpecHarness/blob/d71b149edd424850d2faf00440d9f3448b0a2ee9/src/specharness/acceptance_plan.py) | [671045b](https://github.com/lcxyalcx/SpecHarness/blob/671045b7bdcded5713b9d18541d31d0f8754f276/src/specharness/acceptance_plan.py) |
| `wb-disconnect` | 客户端中途断开连接 | `Handler.handle_request` | [5360c57](https://github.com/lcxyalcx/SpecHarness/blob/5360c5759b7df651f633cc2a5f6359f9790b1d30/src/specharness/app.py) | [4bfdd4a](https://github.com/lcxyalcx/SpecHarness/blob/4bfdd4aedc4537cb4763ed2efbefc9f49b138d25/src/specharness/app.py) |
| `wb-resolve-errors` | 项目路径解析错误 | `within` | [bdce576](https://github.com/lcxyalcx/SpecHarness/blob/bdce576d06c58bf53018c8d0cd97d2a7efd4c68f/src/specharness/native_chat.py) | [869d6bc](https://github.com/lcxyalcx/SpecHarness/blob/869d6bc905630252f7d01f13ff64368642640ac2/src/specharness/native_chat.py) |
| `wb-selector-binding` | 验收条件与指定测试绑定 | `extract` | [d71b149](https://github.com/lcxyalcx/SpecHarness/blob/d71b149edd424850d2faf00440d9f3448b0a2ee9/src/specharness/acceptance_plan.py) | [671045b](https://github.com/lcxyalcx/SpecHarness/blob/671045b7bdcded5713b9d18541d31d0f8754f276/src/specharness/acceptance_plan.py) |
| `wb-demo-drafts` | 演示模型的起草与复核 | `DemoModels.complete` | [5360c57](https://github.com/lcxyalcx/SpecHarness/blob/5360c5759b7df651f633cc2a5f6359f9790b1d30/src/specharness/demo.py) | [4bfdd4a](https://github.com/lcxyalcx/SpecHarness/blob/4bfdd4aedc4537cb4763ed2efbefc9f49b138d25/src/specharness/demo.py) |
| `tools-radix-sessions` | 会话缓存计量 | `cached_input_tokens` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/protocol/prefix_reuse.py) |
| `tools-retry-billing` | 重试请求计费 | `transport_attempt_count` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/protocol/accounting.py) |
| `tools-schema-links` | 嵌套模型约束中的外部引用 | `_has_external_reference` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/protocol/evidence.py) |
| `tools-verdict-framing` | 验收结论解析 | `_coerce_verdict_object` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/protocol/verifier.py) |
| `tools-filtered-response` | 过滤工具调用 | `_filter_tool_calls` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/runtime/gateway.py) |
| `tools-cache-provenance` | 缓存来源追踪 | `apply_sglang_cache_report` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/protocol/cache_report.py) |
| `tools-session-source` | 会话身份提取 | `request_session_identity` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/server.py) |
| `tools-context-view` | 上下文中工具结果的显示 | `render_step` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/protocol/context.py) |
| `tools-moe-prefill` | 专家模型预填充用量边界 | `unique_routed_expert_bounds` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specagent/protocol/hbm.py) |
| `tools-usage-pricing` | 标准成本核算 | `_standard_cost` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/report_task_types.py) |
| `tools-delegation-index` | 委派比较记录索引 | `_load` | [209c119](https://github.com/lcxyalcx/SpecHarness/blob/209c1195c78d98b32e15d5b24a9b956d874c38c0/benchmarks/specharness_live/compare_delegation.py) | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/compare_delegation.py) |
| `tools-hash-literals` | 受限语法中的井号字面量 | `check_subject` | [4bfdd4a](https://github.com/lcxyalcx/SpecHarness/blob/4bfdd4aedc4537cb4763ed2efbefc9f49b138d25/benchmarks/specharness_live/coverage_live.py) | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/coverage_live.py) |
| `tools-study-progress` | 多轮试次进度 | `CodingStudy.record_progress` | [658e9b3](https://github.com/lcxyalcx/SpecHarness/blob/658e9b32a8a9a24e6e4e8269c6d75458ece822ed/benchmarks/specharness_live/run_coding_study.py) | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/run_coding_study.py) |
| `tools-cli-finish` | 命令行结束原因 | `_finish_reason` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/opencode_trial.py) |
| `tools-paired-cost` | 配对成本统计 | `pairs` | 重建 | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/report_v3.py) |
