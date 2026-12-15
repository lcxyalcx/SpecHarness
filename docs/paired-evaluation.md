# SpecHarness 同题配对评测

在同一题、同一轮用相同验收标准分别运行自适应和仅大模型策略。将每组的任务结果标为 `success` 或 `failed`，同时记录宿主测得的端到端耗时。每轮使用新的 session。将结果整理成清单，例如下方的 `manifest.json`。`weak_only` 可选，重复轮次使用独立的 `id`。同一个 session 只能出现一次。

```json
{
  "cases": [
    {"id": "lookup-r1", "adaptive": "lookup-auto-1", "strong_only": "lookup-strong-1"},
    {"id": "lookup-r2", "adaptive": "lookup-auto-2", "strong_only": "lookup-strong-2"}
  ]
}
```

```powershell
specharness compare manifest.json
specharness compare manifest.json --json
specharness lab --json
```

`compare` 从已启动工作台读取 session，可用 `--base-url` 指定地址。`lab` 使用本机脚本模型生成演示数据。报告的 `scope: "demo"` 标识演示，脚本模型的 `source` 为 `scripted_local_fixtures`。演示费用来自模拟用量，端到端耗时来自本机执行。真实项目目标要求 `scope: "live"` 的完整配对。

两个比较组的结果分别位于 `paired_vs_strong.weak_only` 和 `paired_vs_strong.adaptive`。

- **任务结果**。`outcome_counts` 给出仅本组成功、仅大模型成功、双方成功、双方失败的数量，`outcome_case_ids` 列出对应清单 ID。只有双方策略可核验且都有终局结果时，试次才进入 `success_pairs`。`success_rate_delta` 使用这一子集，等于「仅本组成功数减仅大模型成功数」除以配对数。`success_rate_preserved` 在完整清单上判断差值是否大于等于零，结果不齐时为 `null`。这是本批任务的描述性判断。重复轮次共享同一道题，报告中的配对数表示试次数。
- **端到端耗时**。两端都记录正数耗时的终局配对进入 `elapsed_pairs`，包含失败试次。均值降幅为 `1 - 本组均值 / 大模型均值`。报告也给出各组耗时中位数及逐对降幅 `1 - 本组耗时 / 大模型耗时` 的中位数。`elapsed_both_success` 单列双方都完成任务的计时配对。
- **慢样本敏感性**。`elapsed_sensitivity` 显示移除最慢配对后的均值降幅，以及每次移除一对后所得的最小和最大降幅。以一对中耗时较长的一端排序，并列时按清单 `id` 字典顺序选取。少于两对计时样本时为 `null`。区间反映对个别配对的敏感度。
- **费用和计价覆盖**。`pricing_coverage` 汇总终局配对里的完整计价任务数和已计价步骤数，并列出失败任务的覆盖。`cost_pairs` 仅纳入双方所有步骤均有价格的对。`failure_cost` 显示该子集中各组失败任务数、API 总费用、每次失败平均费用及其占本组总费用比例。每成功任务费用仍为该组配对试次总费用除以成功数，分子包含失败试次费用。费用零值计为已知。缺价、零分母、无对应样本的指标显示 `null` 或 `—`。若有完整计价配对且本组全部成功，本组失败任务总费为零。

`--require-improvement` 要求自适应组在完整配对上保持成功率、降低每成功任务费用并缩短平均耗时。`--require-lab-targets` 采用真实项目门槛，分别为 86%、27% 和 75.1%。耗时中位数、慢样本敏感性和失败费用用于解释结果，命令的验收仍使用原指标。
