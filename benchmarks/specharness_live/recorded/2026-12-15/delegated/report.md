# SpecHarness 同题配对评测

delegated-readonly-v2 · 已记录试次（openai_chat_completions） · 12 道题 × 2 轮 · 收录 96/96 个试次。

模型 weak gpt-4.1-mini-2025-04-14，strong gpt-4.1-2025-04-14。

同题同轮且两组均有可用结项记录才计入成功率；费用和耗时分别要求配对完整。费用按标准单价估算，未计缓存折扣。每成功一题费用含已完整计价的失败试次开销。重复轮次共享题目，小样本差异用于诊断，不能推断一般性能。

## 配对指标

| 策略（左 / 右） | 成功率差（百分点） | 每成功一题费用（USD） | 平均耗时降幅 | 对数（结果 / 费用 / 耗时） |
| --- | ---: | ---: | ---: | --- |
| 自适应路由 / 子 Agent 固定选模 | -8.3 | 0.00947744 / 0.00754078 | +1.1% | 24 / 24 / 24（共 24） |
| 仅大模型 / 子 Agent 固定选模 | -20.8 | 0.0121905 / 0.00754078 | +44.8% | 24 / 24 / 24（共 24） |
| 仅小模型 / 子 Agent 固定选模 | -8.3 | 0.00222698 / 0.00754078 | +12.0% | 24 / 24 / 24（共 24） |
| 自适应路由 / 仅大模型 | +12.5 | 0.00947744 / 0.0121905 | -79.2% | 24 / 24 / 24（共 24） |
| 仅小模型 / 仅大模型 | +12.5 | 0.00222698 / 0.0121905 | -59.5% | 24 / 24 / 24（共 24） |

## 按任务类型对照

自适应路由 / 子 Agent 固定选模。

| 任务类型 | 成功率差（百分点） | 每成功一题费用（USD） | 平均耗时降幅 | 对数（结果 / 费用 / 耗时） |
| --- | ---: | ---: | ---: | --- |
| lookup | +0.0 | 0.0057215 / 0.0059397 | +19.3% | 4 / 4 / 4（共 4） |
| aggregation | +0.0 | 0.0058524 / 0.0056051 | -6.2% | 4 / 4 / 4（共 4） |
| policy | -25.0 | 0.00904453 / 0.008655 | +10.0% | 4 / 4 / 4（共 4） |
| state | -25.0 | 0.0149622 / 0.00825307 | +3.9% | 4 / 4 / 4（共 4） |
| dependencies | +0.0 | 0.0128316 / 0.0102333 | -8.7% | 4 / 4 / 4（共 4） |
| selection | +0.0 | 0.0119251 / 0.0074097 | -9.0% | 4 / 4 / 4（共 4） |

## 步骤路由

| 策略 | 执行者 | 请求路由 | 实际路由 | 步骤 |
| --- | --- | --- | --- | ---: |
| 自适应路由 | delegate | auto | review | 9 |
| 自适应路由 | delegate | auto | strong | 2 |
| 自适应路由 | delegate | auto | weak | 99 |
| 自适应路由 | parent | auto | review | 45 |
| 自适应路由 | parent | auto | strong | 3 |
| 子 Agent 固定选模 | delegate | strong | strong | 11 |
| 子 Agent 固定选模 | delegate | weak | weak | 103 |
| 子 Agent 固定选模 | parent | auto | review | 45 |
| 子 Agent 固定选模 | parent | auto | strong | 3 |
| 仅大模型 | delegate | strong | strong | 114 |
| 仅大模型 | parent | strong | strong | 48 |
| 仅小模型 | delegate | weak | weak | 111 |
| 仅小模型 | parent | weak | weak | 49 |

## 逐题诊断

| 任务 | 类型 | 子 Agent 固定选模 | 自适应路由 | 仅大模型 | 仅小模型 |
| --- | --- | --- | --- | --- | --- |
| catalog-lookup-r1 | lookup | 成功 | 成功 | 成功 | 成功 |
| catalog-lookup-r2 | lookup | 成功 | 成功 | 成功 | 成功 |
| inventory-sum-r1 | aggregation | 成功 | 成功 | 成功 | 成功 |
| inventory-sum-r2 | aggregation | 成功 | 成功 | 成功 | 答案不匹配 |
| release-precedence-r1 | policy | 成功 | 成功 | 成功 | 成功 |
| release-precedence-r2 | policy | 成功 | 成功 | 成功 | 成功 |
| translation-key-r1 | lookup | 成功 | 成功 | 成功 | 成功 |
| translation-key-r2 | lookup | 成功 | 成功 | 成功 | 成功 |
| pack-adjustment-r1 | aggregation | 成功 | 成功 | 成功 | 成功 |
| pack-adjustment-r2 | aggregation | 成功 | 成功 | 成功 | 成功 |
| window-boundary-r1 | policy | 成功 | 成功 | 委派证据不完整 | 成功 |
| window-boundary-r2 | policy | 成功 | 委派证据不完整 | 成功 | 成功 |
| event-replay-r1 | state | 成功 | 委派证据不完整 | 成功 | 成功 |
| event-replay-r2 | state | 委派证据不完整 | 委派证据不完整 | 成功 | 委派证据不完整 |
| toggle-trace-r1 | state | 成功 | 成功 | 答案不匹配 | 答案不匹配 |
| toggle-trace-r2 | state | 成功 | 成功 | 答案不匹配 | 成功 |
| build-dependencies-r1 | dependencies | 委派证据不完整 | 成功 | 委派证据不完整 | 成功 |
| build-dependencies-r2 | dependencies | 成功 | 答案不匹配 | 委派证据不完整 | 成功 |
| rename-chain-r1 | dependencies | 成功 | 成功 | 成功 | 成功 |
| rename-chain-r2 | dependencies | 成功 | 成功 | 成功 | 成功 |
| stable-rank-r1 | selection | 成功 | 成功 | 委派证据不完整 | 委派证据不完整 |
| stable-rank-r2 | selection | 成功 | 成功 | 委派证据不完整 | 成功 |
| compatible-pair-r1 | selection | 成功 | 成功 | 成功 | 成功 |
| compatible-pair-r2 | selection | 成功 | 成功 | 成功 | 成功 |
