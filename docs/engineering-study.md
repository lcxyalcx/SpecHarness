# 需求覆盖、自适应反例复验与 50 个工程任务

原有用例通过后，工作台还会检查每条需求有没有对应的测试。例如 `wb-runner-selector` 要求识别带路径的 pytest 选择器和不带路径的参数化测试。只用 `test_files.py::test_path[utf8]` 无法证明后者也生效。L 和 M 可以针对缺少的分支补测 `test_decode[latin]`，并在交付报告中保留修复前后的依据。

![工作台交付报告按行为列出验收依据、验证缺口与定向复验结果](../assets/zh-CN/specharness-coverage.png)

## 在工作台中使用

绑定可信的 Python 项目，启用自动验收，选择自动、独立验收或前后对照。新对话默认使用[按需复验](adaptive-study.zh-CN.md)。展开该选项可以手动选择 F 到 M。未指定策略的 CLI 和 API 调用沿用 F。

| 策略 | 智能失败恢复 | 交付前反例复验 |
| --- | --- | --- |
| F | 无，保留原有两轮修复 | 无 |
| I | 停滞检测、独立诊断、重新规划、经批准恢复检查点 | 无 |
| J | 同 F | 有 |
| K | 同 I | 有 |
| L | 同 I | 分析需求覆盖并定向补测 |
| M | 同 I | 满足低风险条件时复用现有证据，否则同 L |

工作台服务已经运行时，可在终端执行 `specharness run --project . --checks auto --recovery M "Fix cumulative voucher counts for each full 25 units."`。也可通过 `POST /api/chats/{id}/messages` 发送 `"acceptance": true`、`"acceptance_mode": "auto"`、`"recovery_policy": "M"`。日常项目命令使用配置的模型，可能产生费用。

1. 原有验收用例、指定测试和项目测试全部通过才触发复验。原有测试未通过时继续按原策略处理，未执行的复验不计为通过。
2. J 和 K 对这次任务请求一次独立大模型调用。独立上下文只提供任务、验收条件和既有独立测试源码。复验 Agent 没有工具、编码历史、当前补丁、项目记忆或外部判题数据。模型必须为每个预期值说明理由。模型推断仍可能出错，请在授权时检查断言。
3. 宿主限定 1 至 3 个新输入，使用原有项目 API、字面量参数和直接相等断言。输入与原验收样例去重。复杂的状态交互和需要外部服务的任务可能无法构造符合限制的反例。无法明确预期时显示待确认问题。脚本无效、拒绝授权、运行异常、跳过、回执缺失或代码已变化都不能宣告完成。
4. 新脚本单独请求授权。授权原验收脚本不会授权反例。运行后仅明确失败的断言进入修复。编码 Agent 获得失败输入、预期和回执。修复后先复跑原测试，再复跑冻结的反例，两个环节共用两次修复机会。交付报告保留原先失败和本轮复测的依据。I/K 的[检查点恢复限制](recovery-study.md)不变。

### L 和 M 如何决定补测范围

两组都先请求一次独立覆盖分析。模型根据原始任务、验收条件和已有独立测试将需求拆成至多 24 项可验证行为，标注风险和用例序号。宿主校验归属、序号、重复项和完整性。缺少用例的行为标为缺口。模型对需求的理解可能出错，覆盖率只描述这张行为表。

- 有缺口时，按行为逐项补测。超过三项缺口、预期不明确或模型无法设计有效反例时暂停交付，报告保留待确认信息。
- 没有缺口时，L 仍复验风险最高的一项。M 仅在每项均为低风险、每个验收条件至少有两个用例和两个不同输入、所有依据当前有效且没有经历修复时复用证据。复用省去一次反例设计及脚本执行。覆盖分析本身仍产生一次调用。
- 每个定向反例必须绑定对应行为。行为表和反例在本轮冻结，修复后以当前版本的实际执行回执为准。复用和补测都沿用原有的审批范围及两次修复上限。

## F、K、L、M 配对实验与策略校准

[50 题报告](../benchmarks/specharness_live/recorded/engineering-v2/report.md) · [逐试次记录](../benchmarks/specharness_live/recorded/engineering-v2/runs.jsonl) · [任务指纹与分组](../benchmarks/specharness_live/recorded/engineering-v2/plan.json) · [机器可读报告](../benchmarks/specharness_live/recorded/engineering-v2/report.json)

50 题取自 50 个不同的仓库函数或方法。29 题保留历史起点，21 题从真实实现重建缺失行为。原 30 题用于选择候选策略，新 20 题单独检查迁移表现。每题每组运行一次共 200 个离线试次，使用 148 个外部判题输入。四组使用相同初始项目、编辑候选、原验收样例、修复上限和外部判题。F 是基础对照，K 是完整恢复和固定复验基线。K→L 同时改变覆盖规划和补测内容，L→M 隔离低风险复用的效果。

**先验证判题本身。** [来源审计](../benchmarks/specharness_live/audit_engineering_cases.py)逐题运行起始版本和参考实现。起始版本要通过冒烟测试、复现第一条验收失败，并且至少违反一条隐藏断言。初审中有四题的原始实现通过了原有全部隐藏检查，因此为 `tools-cache-provenance`、`transfer-progress`、`transfer-outcome` 和 `transfer-receipt` 各增加一个独立触发输入。最终四组使用同一套加强后的判题。原 30 题含 85 个隐藏输入，新 20 题含 63 个。参考实现必须通过全部 401 个样例，包括原始验收、反例和隐藏输入。历史归档仍按原规则重建。

**离线结果只验证流程。** 实际执行文件修改、测试、回执核验和外部判题。模型回复、行为划分、风险、反例、用量与审批由脚本模拟。[原任务行为表](../benchmarks/specharness_live/engineering_obligations.py)和[新增任务行为表](../benchmarks/specharness_live/engineering_transfer.py)按源码身份固定，外部判题输入不进入生成流程。开发者了解原任务的历史漏检，新增任务也由项目维护者设计。两批均无法替代独立采样的真实用户任务。实测通过相同工作台入口在线生成计划、代码及反例。

**判定口径。** 成功要求外部样例全部通过，有效交付还要求工作台声明完成。虚假完成率以全部完成声明为分母。每次有效交付成本计入失败试次。工作台耗时包含审批等待，外部判题单独计时。P95 使用最近秩。审批按每次工作台的编辑、恢复、测试操作计数，单独列出反例触发任务数、缺口通过数、复用次数和复用后的误报数。分母为零时以 N/A 标记。

**如何读校准结论。** [校准代码](../benchmarks/specharness_live/engineering_calibration.py)只在原任务上比较 K、L、M。候选须至少有效交付一次，逐题保留 K 的每次有效交付，外部通过数不下降，误报数和外部通过却未交付的次数均不增加。合格策略依次按有效交付更多、误报更少、单位成本更低、审批更少、触发复验的试次更少排序，平局按组名处理。本机负载容易影响 P95，报告展示该指标但不用于打破平局。候选选定后再检查新 20 题，禁止根据新题结果重选。

离线运行标记为 `offline_rehearsal`，小规模或未完成的实测只能提供初步观察。完整 50 题四组实测中，若无升级候选则为 `no_upgrade`，候选未通过迁移检查则为 `transfer_regression`。只有候选同时通过两批质量检查时才提示人工审阅 `review_candidate`。校准不修改默认策略。试次数、模型、任务分布和人工等待时间都会影响比较，单轮结果无法提供统计保证。

### 本轮离线发现

原 30 题中，K 有效交付 24 题，L 和 M 均交付 30 题。两组的校准排序指标完全相同，按组名选出 L。新 20 题中，L 和 M 均保留 K 的全部 13 次有效交付，并多交付 5 题。M 在 `transfer-currency` 和 `transfer-executable` 复用已有证据，两题均通过外部检查。样本中仅两次复用，无法据此判断真实场景下的漏检风险。

两组各映射出 188 项行为，88 个已识别的缺口全部补测通过，仍各有两次虚假完成。这两个例子说明了行为拆解的局限。

| 任务 | 已验证的行为 | 仍然遗漏的行为 |
| --- | --- | --- |
| `transfer-accounting` | 普通调用、异常及独立调用的处理 | 会话收到停止信号时，仍应先进入计费跟踪上下文再退出 |
| `transfer-route` | 长设计任务与部分不应升级的任务 | 中等复杂度且预计至少六步的迁移任务应直接使用大模型 |

按每次有效交付计，M 的模拟费用比 K 低约 1.3%，总模拟费用却增加约 28.1%，审批从 342 次增至 384 次。M 相比 L 只少两次调用和两次审批。本次为单轮本机计时，部分试次与其他离线检查并行，延迟差异不用于判断真实模型速度。这轮未运行付费模型，当时的工作台沿用 F。

## 历史对照：F、I、J、K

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

**离线设计的局限。** 四组使用相同的预设候选修改、验收和外部判题。脚本不接收策略组名，按失败回执尝试参考修复。候选与参考版本的逐行差异在一行以内时直接修复，更大改动需要独立诊断提示。历史实验每题预设一个反例。候选错误和输入经过有意挑选，以覆盖漏检、恢复、继续失败和一次通过的路径。结果只能说明流程按设计运作，无法估计实际缺陷分布或模型能力。不同于上轮 12 个合成项目，本轮使用仓库源码片段，两个实验的成功率不宜直接纵向比较。

## 复现和实测

在仓库根目录安装锁定依赖。前两条命令只需本地文件。报告可以从已生成的记录重建。输出目录必须是新路径。

```sh
uv run --offline --locked python benchmarks/specharness_live/audit_engineering_cases.py
uv run --offline --locked python benchmarks/specharness_live/run_engineering_study.py outputs/engineering-demo
uv run --offline --locked python benchmarks/specharness_live/report_recovery_study.py outputs/engineering-demo
```

默认执行 F、K、L、M。第二条命令加 `--legacy` 可重放原 30 题的 F、I、J、K。报告重建按清单版本区分两套实验。若本地已有完整提交对象，可以在第一条命令后加 `--git`，逐一核对 50 个参考函数和 29 个历史起点。深度检查还依赖早期分支中的 `d71b149` 与 `5360c57` 等提交，脚本不会自动下载。常规离线验证不需要这些对象。

**可选付费实测。** 本轮只验证了本地 HTTP 模拟服务。请在交互式终端和可信隔离环境中运行。示例使用 POSIX Shell，`SPECHARNESS_CONFIG` 指向带模型、价格和凭据环境变量名的工作台配置文件。`uv --offline` 仅限制依赖安装，显式 `--live` 会将提示、项目代码、回执和测试发给服务商。

```sh
study=benchmarks/specharness_live/run_engineering_study.py
uv run --offline --locked python "$study" outputs/live-pilot --live \
  --config "$SPECHARNESS_CONFIG" --budget-usd 3 --arms F K L M --rounds 1 \
  --cases wb-runner-selector wb-read-pages wb-test-verdict tools-cache-provenance \
    tools-schema-links tools-paired-cost transfer-schedule transfer-accounting \
    transfer-queue transfer-selectors transfer-usage transfer-files
```

Windows PowerShell 可以使用同一配置和任务列表。以下命令同样会调用付费模型。

```powershell
$study = "benchmarks/specharness_live/run_engineering_study.py"
$pilot = @(
    "wb-runner-selector", "wb-read-pages", "wb-test-verdict", "tools-cache-provenance",
    "tools-schema-links", "tools-paired-cost", "transfer-schedule", "transfer-accounting",
    "transfer-queue", "transfer-selectors", "transfer-usage", "transfer-files"
)
uv run --locked python $study outputs/live-pilot --live --config "$env:SPECHARNESS_CONFIG" --budget-usd 3 --arms F K L M --rounds 1 --cases @pilot
```

- 示例按原任务和新增任务各六题进行配对试跑。指定 `--cases` 选择任务，`--arms` 至少两组，`--rounds` 允许 1 至 5 轮。全量实测时改用新的输出路径，并将 `--cases` 后的十二个题名替换为 `$(uv run --offline --locked python "$study" --list-cases)`。PowerShell 可改用 `$pilot = @(uv run --locked python $study --list-cases)`。预算耗尽时批次会提前停止。试跑记录不会混入全量报告。
- 每轮按任务轮换组别起始顺序。每个试次使用全新的临时项目、内置编码工具和相同的路由及审批设置。实测不向模型提供参考解、预设补丁或外部判题向量。只可改动 `core/target.py`。每次编辑、恢复、测试和最终外部判题都须逐次输入 `yes`。代码会在本机运行，临时目录和工具白名单不能替代沙箱。
- 单次运行总预算范围为大于 0 至 30 美元。每试次最多 40 次模型调用，每次最多 4096 输出 token。沿用[预算预留和结算协议](recovery-study.md)。实际费用取决于服务商计费规则，建议同时配置服务商限额。
- 拒绝授权、预算不足、调用无法结算或判题中断时，保留已完成记录和账本。报告对同一题同一轮配齐所选策略后才计入比较，未配齐部分的已结算成本仍计入总费用。外部判题使用单独解释器。项目普通打印与判题回执隔离，候选导入失败计入测试错误。判题进程故障标记 `judge_failed`。
- 离线成本使用紧凑 JSON 字节数除以 4 向上取整估算 token。每百万输入/输出的模拟美元单价为小模型 0.4 / 1.6 和大模型 2 / 8。审批统计来自工作台的编辑、测试和恢复事件。外部判题确认单独进行。

## 新增 20 个工程任务的来源

[固定任务定义和适配器](../benchmarks/specharness_live/engineering_transfer.py) · [固定源码片段](../benchmarks/specharness_live/engineering_fixtures/transfer/)

| 任务 | 目标符号 | 起点 | 参考版本 |
| --- | --- | --- | --- |
| `transfer-schedule` | `schedule` | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/report_recovery_study.py) | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/benchmarks/specharness_live/report_recovery_study.py) |
| `transfer-metrics` | `_metrics` | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/benchmarks/specharness_live/report_recovery_study.py) | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/benchmarks/specharness_live/report_recovery_study.py) |
| `transfer-consult` | `consult` | [2c08d0a](https://github.com/lcxyalcx/SpecHarness/blob/2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954/src/specharness/diagnosis.py) | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/diagnosis.py) |
| `transfer-queue` | `Chats.list` | [ae6a1ab](https://github.com/lcxyalcx/SpecHarness/blob/ae6a1ab17e73f65b06aaac13edfbd1bdf3add323/src/specharness/chats.py) | [4bfdd4a](https://github.com/lcxyalcx/SpecHarness/blob/4bfdd4aedc4537cb4763ed2efbefc9f49b138d25/src/specharness/chats.py) |
| `transfer-title` | `select` | [9a477ec](https://github.com/lcxyalcx/SpecHarness/blob/9a477ec456658ff2690c8b2845b8f295f036c45e/src/specharness/selective.py) | [00b49d9](https://github.com/lcxyalcx/SpecHarness/blob/00b49d956946efdf4611e44ccd4073b382482c0a/src/specharness/selective.py) |
| `transfer-currency` | `_usd` | [7f20b7a](https://github.com/lcxyalcx/SpecHarness/blob/7f20b7a6d335a85ecd27042233009f9273a66161/src/specharness/compare.py) | [af7ea3a](https://github.com/lcxyalcx/SpecHarness/blob/af7ea3a2cf6befcf7d4c4aa235d23902f14ac3fb/src/specharness/compare.py) |
| `transfer-accounting` | `model_step` | [7f20b7a](https://github.com/lcxyalcx/SpecHarness/blob/7f20b7a6d335a85ecd27042233009f9273a66161/src/specharness/native_chat.py) | [af7ea3a](https://github.com/lcxyalcx/SpecHarness/blob/af7ea3a2cf6befcf7d4c4aa235d23902f14ac3fb/src/specharness/native_chat.py) |
| `transfer-browse` | `browse` | [13484e9](https://github.com/lcxyalcx/SpecHarness/blob/13484e96a6777b1bf452ad196a3bcc4899e339b9/src/specharness/folders.py) | [869d6bc](https://github.com/lcxyalcx/SpecHarness/blob/869d6bc905630252f7d01f13ff64368642640ac2/src/specharness/folders.py) |
| `transfer-executable` | `executable` | [13484e9](https://github.com/lcxyalcx/SpecHarness/blob/13484e96a6777b1bf452ad196a3bcc4899e339b9/src/specharness/opencode.py) | [869d6bc](https://github.com/lcxyalcx/SpecHarness/blob/869d6bc905630252f7d01f13ff64368642640ac2/src/specharness/opencode.py) |
| `transfer-recovery` | `recovery_decision` | [a91f0b7](https://github.com/lcxyalcx/SpecHarness/blob/a91f0b72f8549e612fb3ed6daaac7f4c80457d5e/src/specharness/recovery.py) | [1f5c962](https://github.com/lcxyalcx/SpecHarness/blob/1f5c9620dbe103c67c32fdf326d785707144306f/src/specharness/recovery.py) |
| `transfer-feedback` | `Chats.feedback_report` | [658e9b3](https://github.com/lcxyalcx/SpecHarness/blob/658e9b32a8a9a24e6e4e8269c6d75458ece822ed/src/specharness/chats.py) | [c47fd61](https://github.com/lcxyalcx/SpecHarness/blob/c47fd612e54b56fcea9e80b36a92aff58b12974c/src/specharness/chats.py) |
| `transfer-route` | `_assessment` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/task_routing.py) |
| `transfer-selectors` | `_matches` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/acceptance.py) |
| `transfer-progress` | `compare` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/repair_progress.py) |
| `transfer-usage` | `_usage` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/engine.py) |
| `transfer-hunk` | `_unified_hunk` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/segments.py) |
| `transfer-outcome` | `_test_outcome` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/native_chat.py) |
| `transfer-receipt` | `read_cases` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/test_receipts.py) |
| `transfer-pairs` | `_paired_outcomes` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/compare.py) |
| `transfer-files` | `_is_test` | 重建 | [8f2bf48](https://github.com/lcxyalcx/SpecHarness/blob/8f2bf48b8819dea856fd164e87ddaeffb3220700/src/specharness/delivery.py) |

## 原 30 个工程任务的来源

[工作台任务](../benchmarks/specharness_live/engineering_workbench.py) · [SpecAgent 与评测工具任务](../benchmarks/specharness_live/engineering_tools.py) · [源码快照](../benchmarks/specharness_live/engineering_fixtures/)

固定源自本仓库的 30 个不同函数或方法。18 题保留历史版本，12 题在真实实现上有意移除部分行为。每题只将相关代码、必要依赖和测试适配层放入隔离项目。外部资源用固定替身，完整工作区不进入模型上下文。适配器统一使用字符串输入和输出。每题有一个冒烟测试、两个原验收样例、一个复验输入和至少两个外部样例。历史实验共 204 个不同用途的样例。下表指向每题的固定源码。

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
