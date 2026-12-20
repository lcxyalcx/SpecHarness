# 按需复验与配对评测

[English](adaptive-study.md) · [使用指南](specharness.md) · [离线报告](../benchmarks/specharness_live/recorded/adaptive-v1/report.md)

## 工作台怎样决定是否补测

新建对话并绑定可信的 Python 项目，保留 **自动验收 → 自动选择**。新对话默认启用 **按需复验**。首次发送前可选择均衡、成本优先或质量优先。需要固定策略时，展开 **按需复验 → 高级策略** 选择 F 到 M。标准验收仅使用项目测试，沿用 F。

修复缺陷时，独立验收 Agent 先尝试复现问题。修改后，独立用例、指定测试和项目测试都通过，工作台才会决定是否补测。打开 **产出 → 验收** 查看本轮决策、触发原因和测试历史。

| 按顺序匹配的条件 | 成本优先 | 均衡 | 质量优先 |
| --- | --- | --- | --- |
| 风险高或证据不足 | 查覆盖 | 查覆盖 | 查覆盖 |
| 多个验收项、复合条件或项目测试存在跳过项 | 补反例 | 查覆盖 | 查覆盖 |
| 已复现的简单缺陷，验证依据充分 | 沿用结果 | 补反例 | 查覆盖 |
| 其他局部改动，验证依据充分 | 沿用结果 | 沿用结果 | 查覆盖 |

- **沿用结果** 在当前代码通过原有检查后结束。
- **补反例** 由大模型在独立上下文中设计 1 到 3 个新样例。请核对预期值，再单独批准脚本。
- **查覆盖** 先让大模型把需求行为与用例逐项对应，再针对每个缺口补测。没有缺口时复验风险最高的一项。预期不明确、缺口超过三项或验证依据无效时暂停交付。

[本地决策规则](../src/specharness/adaptive.py)会检查原始需求、验收清单和执行结果。迁移、跨模块需求、敏感操作、多个 Python 源文件变化、已经重试修复、补充过复现样例、清单回退到本地提取，或任一验收项少于两个不同输入，都会触发覆盖检查。文本规则可能误判，模型也可能漏掉需求分支。运行前请核对测试断言。

三档都支持停滞识别、独立诊断和重新规划。首次通过原有检查时确定复验深度。如果新增反例失败，修复后必须复跑原有检查和同一批反例。全程共用两次修复机会。文件修改、新脚本和恢复检查点分别授权。额外模型调用可能产生费用。

启动工作台后，可以在可信项目目录中通过终端提交任务。

```sh
specharness run --project . --checks auto --recovery adaptive --policy balanced "修复 CSV 解析器，保留末尾逗号后的空字段。"
```

使用 HTTP 时，新建对话传入 `policy`，取值为 `balanced`、`cost` 或 `quality`。发消息时传入 `acceptance: true`、`acceptance_mode: "auto"` 和 `recovery_policy: "adaptive"`。验收事件的 `adaptive` 对象记录偏好 `preference`、深度 `level` 和原因 `reasons`。初始验收尚未通过时，深度为 `pending`。命令行和 HTTP 未指定修复策略时沿用 F。原有的 `--checks adaptive` 仍控制修改前能否追加一轮复现样例。

## 四组怎样比较

[评测脚本](../benchmarks/specharness_live/run_adaptive_study.py)沿用本仓库的 50 道 Python 缺陷修复题，其中 29 题保留历史起点，21 题重建缺失行为。每题只包含隔离的源码片段和必要依赖。[任务来源与外部判题](engineering-study.md)

| 组别 | 交付验收 | 模型选择 |
| --- | --- | --- |
| `F` | 原有验收与最多两轮修复 | 工作台路由 |
| `L` | 智能恢复、需求覆盖和定向反例 | 工作台路由 |
| `adaptive` | 均衡偏好下的按需复验 | 工作台路由 |
| `strong` | 均衡偏好下的按需复验 | 全程大模型，包括规划和验收 |

对照 adaptive 和 L 可以观察复验深度的影响。对照 adaptive 和 strong 可以观察同一验收规则下路由策略的影响。模型生成的结果会影响后续决策。F 组的失败恢复策略也与其他三组不同。

安装锁定依赖后，在仓库根目录执行。每次评测使用新目录。第一条命令在本机完成 200 个离线试次。第二条命令根据计划和试次记录重新生成报告。

```sh
uv run --offline --locked python benchmarks/specharness_live/run_adaptive_study.py outputs/adaptive-demo
uv run --offline --locked python benchmarks/specharness_live/report_recovery_study.py outputs/adaptive-demo
```

同题同轮的各组从独立初始项目开始，轮换起始组，使用相同的外部判题。有效交付要求工作台声明完成并通过全部隐藏测试。虚假完成率以全部完成声明为分母。每次有效交付成本计入失败试次。P95 耗时包含授权等待，外部判题单独计时。只比较同题同轮中所有组都完成的记录，总账保留被中止试次的费用。

[本轮归档](../benchmarks/specharness_live/recorded/adaptive-v1/report.md)实际执行了文件修改和测试。模型回复、审批、用量和价格由脚本模拟。50 道题全部是缺陷修复题。这些数据用于检查流程，真实模型交付质量、账单、用户等待时间和跨项目表现仍需实测。

在 **调度总览 → 配对评测 → 导入 JSON** 选择[归档报告](../benchmarks/specharness_live/recorded/adaptive-v1/report.json)或自己的 `report.json`。展开 **验收深度与模型调用** 查看各档复验次数和大模型调用占比。工作台在本机读取文件，导入结果标为未核验。

![离线报告中的四组配对结果和复验深度](../assets/zh-CN/specharness-adaptive-study.png)

### 离线结果

按需复验、L 和全程大模型有效交付了相同的 48 题。按需复验有 46 题逐项检查覆盖，4 题直接补反例。相比 L，模型调用由 538 次降到 534 次，模拟确认均为 386 次。题目全是缺陷修复，均衡模式每题都追加了反例。[工作流测试](../tests/specharness/test_coverage.py)另行验证了局部改动沿用原有验收结果的路径。

三组漏掉了相同的两题。`transfer-accounting` 遗漏了已收到停止信号时的计费跟踪，`transfer-route` 遗漏了中等复杂度且预计至少六步的迁移任务。两题都通过了脚本列出的全部行为检查，外部判题才发现遗漏。本轮同时执行了其他回归测试，本机耗时也受并发负载影响。

## 可选的付费试跑

请使用可信的隔离环境。实测会把提示词、源码和工具回执发送给服务商，并在本机执行模型生成的 Python 代码。将 `SPECHARNESS_CONFIG` 环境变量设为工作台配置文件路径。两组模型都需要配置模型 ID、每百万 token 的正数输入和输出单价，以及相应的密钥环境变量名。在仓库外设置密钥。远程服务需要 HTTPS。

```powershell
uv run --locked python benchmarks/specharness_live/run_adaptive_study.py outputs/adaptive-live --live --config "$env:SPECHARNESS_CONFIG" --budget-usd 3 --cases wb-runner-selector transfer-currency --arms F L adaptive strong --rounds 1
```

示例计划执行 8 个试次。至少选择两组，可选 1 到 5 轮。用 `--list-cases` 查看题号。实测要求显式指定题目、配置和预算，在交互式终端逐次确认编辑、恢复、测试和外部判题。只能修改 `core/target.py`。处理不受信任的代码请使用操作系统级隔离。

预算覆盖整次运行，最高 30 美元。每个试次最多调用模型 40 次，每次最多输出 4,096 个 token。预留按配置单价和用量估计计算，实际扣费上限请在服务商侧设置。拒绝授权、余额不足或缺失用量时会停止运行。重新试跑前请核对 `plan.json`、`runs.jsonl`、`ledger.jsonl` 和 `report.json`。`uv --offline` 仅控制依赖获取。离线演练请省略 `--live` 和所有服务商参数。
