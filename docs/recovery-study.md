# 从停滞到交付：F、G、H、I 配对评测

新对话默认使用[按需复验](adaptive-study.zh-CN.md)。绑定可信的 Python 项目，开启自动验收并选择自动、独立验收或前后对照，再展开 **按需复验** 切换策略。标准验收只使用项目测试，支持 F。终端和 HTTP 使用同一套实现。

```sh
uv run --locked specharness run --project . --checks auto --recovery I "Fix CSV parsing so trailing empty cells and quoted commas are preserved."
```

在工作台服务已运行且模型已配置时，上面的项目命令可能产生费用。通过 `POST /api/chats/{id}/messages` 提交时，设置 `"acceptance": true`、`"acceptance_mode": "auto"`、`"recovery_policy": "I"`。历史会话、未指定策略和新建对话仍用 F。检查点只在本轮内有效。

## 一轮修复如何决定下一步

| 组 | 新增行为 | 不变的边界 |
| --- | --- | --- |
| F | 多场景验收、缺陷复现、必要时补一次反例，按失败原因选择模型 | 最多两轮修复 |
| G | 对比修复前后的文件和逐项回执。没有改动时跳过重复测试。没有进展时停止并交还用户 | 缺少验证证据不能算交付 |
| H | 停滞且还有修复机会时，向大模型发起一次独立诊断，让编码 Agent 根据建议换一种做法 | 诊断没有写入、测试和授权工具 |
| I | 遇到明确回归时尝试恢复较优版本。停滞时基于独立诊断再调用一次大模型制定替代方案 | 恢复需单独批准，写入后仍须重新验收 |

进展由宿主比较独立测试、项目测试和点名测试的结果。新增通过项且没有丢失已通过行为表示改善。旧失败仍在、还破坏了原有行为表示回归。变化有得有失时按停滞处理，避免自动替用户选择取舍。单纯文件变动不代表修好。正在推进的 `parcel-breaks` 在四组都用到了第二轮修复。

诊断请求只包含原始需求、有限的变更摘要、失败样例与项目测试输出。诊断使用独立上下文，不带对话历史、项目记忆或隐藏判题。重规划另收到诊断建议。代码差异和测试输出可能发送给你配置的模型。恢复后单独标注撤销版本的失败和待复测状态。无效回复、预算耗尽、用户中止都不能作为完成依据。

**恢复范围。** I 只对本轮内置编辑工具可核实的单个已有 Python 源文件提供恢复。保留修复前后内容的总量上限为 256,000 字节。宿主检查文件摘要、修改来源和路径，在审批前后核对快照。恢复不使用测试授权。新增、删除、涉及多个文件、来自外部编辑器或 OpenCode 的未跟踪改动，以及无法确认来源的变更会保留现场。没有执行 Git 重置。最后一次修复即使恢复成功也不宣告任务完成。

## 离线结果

两套评测各轮换起始策略，按题号与轮次配对。每个试次在全新临时目录里运行内置编码 Agent、独立验收、真实文件操作和 unittest。会话结束后才在项目外生成隐藏测试，使用单独的解释器判定。两套数据分开统计。

**模型和审批由脚本模拟。** 四组共享相同的初始文件、候选修复、验证数据、逐项授权方式和调用上限。脚本按当前文件、失败信息、诊断建议或替代计划选择预设候选，不接收组名或隐藏测试。诊断和计划可以指向预先准备好的修复。因此下表验证的是工作流，无法估计真实模型找到这些解法的概率，也无法分离 I 中恢复与重新规划各自的贡献。

### 12 个跨模块合成项目

[运行记录](../benchmarks/specharness_live/recorded/recovery-study-v1/runs.jsonl) · [完整报告](../benchmarks/specharness_live/recorded/recovery-study-v1/report.md) · [题目与独立判题向量](../benchmarks/specharness_live/recovery_cases.py)

| 组 | 隐藏通过数 / 有效交付数（各 12 题） | 虚假完成 / 声明 | 无变更修复 / 全部修复 | 总模拟美元 | 每有效交付模拟美元 | 平均 / P95 秒 | 介入次数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| F | 5 / 5 | 1/6 | 10/17 | 0.213808 | 0.042762 | 2.415 / 2.920 | 99 |
| G | 4 / 4 | 1/5 | 4/10 | 0.152714 | 0.038179 | 1.726 / 2.977 | 76 |
| H | 7 / 7 | 1/8 | 5/17 | 0.251760 | 0.035966 | 2.219 / 3.805 | 94 |
| I | 10 / 10 | 1/11 | 5/17 | 0.273244 | 0.027324 | 2.155 / 3.239 | 97 |

- G 在 `parking-pass` 过早停止，少交付一题。与 F 相比，H 在 `ticket-bucket`、`release-track` 多交付两题。
- I 在 `invoice-credit`、`region-rules` 两次获准恢复，并在 `image-chunks` 协调两个模块的修复。相对 F，总模拟费用增加 27.8%，每次有效交付的模拟费用降低 36.1%。
- `path-root` 仍未解决。四组均误判 `voucher-tiers`。误报比例的变化来自声明数量变化，每组仍有一次误报。

### 2 个历史缺陷回放

[历史回放报告](../benchmarks/specharness_live/recorded/recovery-repo-v1/report.md) · [原始记录](../benchmarks/specharness_live/recorded/recovery-repo-v1/runs.jsonl) · [适配器与隐藏判题](../benchmarks/specharness_live/run_repo_recovery.py)

源自 [PR #9](https://github.com/lcxyalcx/SpecHarness/pull/9)。[固定快照](../benchmarks/specharness_live/recovery_fixtures/)保留 [a91f0b7](https://github.com/lcxyalcx/SpecHarness/tree/a91f0b72f8549e612fb3ed6daaac7f4c80457d5e/src/specharness) 的修复路由、pytest 授权范围和所需的目录扫描函数。为独立运行，扫描模块合并了跳过目录常量和链接判断。脚本候选包括 [4bfdd4a](https://github.com/lcxyalcx/SpecHarness/tree/4bfdd4aedc4537cb4763ed2efbefc9f49b138d25/src/specharness) 中已验证的修复。每题只装载相关模块和调用适配器，完整仓库不进入评测项目。

| 题目 | 外部检查 | 结果 |
| --- | ---: | --- |
| `same-requirement` | 6 | 同一验收项混合多个失败、跳过、回归和错误。F/G 通过 3 项，H/I 获得特定诊断建议后采用参考修复，通过 6 项 |
| `inherited-discovery` | 5 | 上级 pytest 配置影响本轮授权，unittest 保持原有授权范围。四组均通过 5 项 |

### 计量规则

隐藏成功要求外部检查全部通过。有效交付还要求工作台声明完成。虚假完成率以完成声明为分母。无变更修复按编码步骤前后受跟踪的文件快照计数，F 未运行停滞检测。介入包含工作台内的编辑、测试和恢复确认，外部隐藏判题单独计时。耗时从提交任务到会话空闲且记账完成，P95 采用最近秩。小样本中 P95 接近单次最长用时。

脚本输入、输出分别按紧凑 JSON 的 UTF-8 字节数除以 4 向上取整。每百万 token 模拟单价为小模型 0.4 / 1.6 美元和大模型 2 / 8 美元。总费用包含失败试次。每次有效交付成本等于总费用除以有效交付数。每题只跑一轮，计时随机器与并发负载变化。

## 复现与自选实测

先从仓库根目录安装锁定依赖。以下两条命令不请求模型服务。输出目录须是新路径，使用 `--cases`、`--arms` 和 `--rounds` 可选题、选至少两组及 1 至 5 轮。

```sh
uv run --offline --locked python benchmarks/specharness_live/run_recovery_study.py outputs/recovery-demo
uv run --offline --locked python benchmarks/specharness_live/run_repo_recovery.py outputs/repo-replay
uv run --offline --locked python benchmarks/specharness_live/report_recovery_study.py outputs/recovery-demo
uv run --offline --locked python benchmarks/specharness_live/report_recovery_study.py outputs/repo-replay
```

**以下为可选付费入口。** 配置 `SPECHARNESS_CONFIG` 指向可信工作台 config.json，提供模型对应的密钥环境变量和正数输入、输出单价。`uv --offline` 只限制依赖安装。显式 `--live` 会将任务、代码和回执发给服务商。每条命令单独设置总预算，范围大于 0 且最高 30 美元。以下示例使用 POSIX Shell。

```sh
uv run --offline --locked python benchmarks/specharness_live/run_recovery_study.py outputs/live-pipelines --live --config "$SPECHARNESS_CONFIG" --budget-usd 3 --cases ticket-bucket invoice-credit --arms F G H I
uv run --offline --locked python benchmarks/specharness_live/run_repo_recovery.py outputs/live-history --live --config "$SPECHARNESS_CONFIG" --budget-usd 3 --cases same-requirement inherited-discovery --arms F G H I
```

- 合成题可自动批准受限操作。仅两个指定业务模块的单个返回表达式可改。验证脚本只允许对固定入口进行有限字面量检查。限制可能拦截正确的复杂实现，报告列出被拦截动作。
- 历史题使用交互式终端，每次写入、恢复、测试及外部判题须单独输入 `yes`。拒绝即停止。确认前请审查完整差异。项目代码会在本机运行，请在隔离且可信的环境中测试。临时目录和工具白名单不提供通用沙箱。
- 判题时，项目的普通打印输出与判题结果分开。候选代码导入失败计入测试错误。实测中如果判题进程超时、异常退出或未返回有效结果，批次会以 `judge_failed` 停止。报告保留已配对结果和全部已结算费用，缺少判题结果的试次不计入成功率。
- 每试次最多 40 次模型调用，真实请求每次最多输出 4096 token。派发前按序列化输入字节数的两倍加 2048 和最大输出量预留，按回执用量和配置价格结算。服务商计费可能有差异，硬性上限需在服务端设置。预算不足、超出调用上限、无法结算或拒绝操作都会中止后续执行。保留已结算费用与未决预留，未配齐的题目轮次不进入策略对照。
