# SpecHarness 配对评测

## 需求覆盖与自适应反例复验

`run_engineering_study.py` 默认在 50 个工程任务上比较 F、K、L、M。原 30 题用于校准，新增 20 题单独检查候选策略。脚本默认离线运行。加 `--legacy` 可重放原 30 题的 F、I、J、K。`audit_engineering_cases.py` 核对缺陷复现、原始用例、固定反例、定向反例和外部判题输入，使用 `--git` 可验证本地提交历史。

[任务来源与实测命令](../../docs/engineering-study.md) · [50 题配对报告](recorded/engineering-v2/report.md) · [30 题历史对照](recorded/engineering-v1/report.md)

## 失败恢复与历史缺陷回放

[设计、离线复现和可选实测命令](../../docs/recovery-study.md)介绍 F、G、H、I 四组的试次配对、隐藏判题和预算限制。`run_recovery_study.py` 运行 [12 个跨模块合成任务](recorded/recovery-study-v1/report.md)，`run_repo_recovery.py` 运行 [2 个仓库历史缺陷](recorded/recovery-repo-v1/report.md)。归档均使用脚本模拟模型回复与审批，两套结果分开统计。

## 多场景验收和任务授权

在仓库根目录运行以下命令。第一条以脚本模拟模型，在临时 Python 项目上运行 C/D/E/F 四种策略，第二条复跑归档的 F 组并比较权限确认次数。请指定尚未创建的输出位置。

```sh
uv run --offline --locked python benchmarks/specharness_live/run_coverage_study.py outputs/coverage-demo
uv run --offline --locked python benchmarks/specharness_live/compare_task_grants.py outputs/coverage-demo/grants.json
```

[实验协议和可选付费实测](../../docs/coverage-study.md) · [完整配对结果](recorded/coverage-study-v1/report.md) · [本轮授权对照](recorded/task-grants-v1.json)

## 复现 OpenCode 三组对照实验

每套题都由 OpenCode 分别使用仅小模型、自适应协同、仅大模型运行，同一题在三组中使用相同起始文件和验收条件。以下为 Windows PowerShell 命令，从含 `pyproject.toml` 的 SpecAgent 仓库根目录执行。

## 准备环境和仓库快照

需要 Git、uv、npm 和 OpenCode 2.3.2。实验使用 Python 3.11.16。已有对应版本的 OpenCode 可跳过安装。

```powershell
uv sync --locked --python 3.11.16
npm install --global '@opencode/cli@2.3.2'
opencode.cmd --version
$bench = 'benchmarks/specharness_live'
uv run --locked python "$bench/repo_cases.py" --prepare --validate
```

最后一条命令下载 Click、packaging 以及校验过 SHA-256 的测试依赖 `pretend`。脚本核对每道题的参考修复提交及其父提交，记录归档哈希，并在两份源码上运行指定测试。预期结果是原版本通过回归测试、触发缺陷用例，参考修复通过两组测试。快照清单和结果位于 `outputs/repo-fixtures-public-v1/archives.json` 和 `validation.json`。此步骤不调用模型。

## 运行真实 API 实验

**以下每条 `run_study.py` 命令都会调用 OpenAI 并产生费用。** 运行器优先读取 `OPENAI_API_KEY`，未设置时在终端隐藏输入；OpenCode 子进程仅连接本地网关。需有权使用 `gpt-4.1-mini-2025-04-14` 和 `gpt-4.1-2025-04-14`。每次运行使用一个尚不存在的输出目录。

```powershell
$easy = 'outputs/repro-selective-original'
$repos = 'outputs/repro-selective-repositories'
uv run --locked python "$bench/run_study.py" $easy  --suite original     --review-mode selective
uv run --locked python "$bench/run_study.py" $repos --suite repositories --review-mode selective
```

| 题集 | 题目 | 每题每组的 OpenCode 时限 / 网关步数上限 |
|---|---|---|
| `original` | `bucket-boundary`、`atomic-stock`、`event-index`、`free-windows`、`escaped-labels` | 270 秒 / 24 步 |
| `repositories` | `click-3058`、`click-3079`、`packaging-1257`、`packaging-1171`、`click-2956` | 480 秒 / 42 步 |

每批 15 次试验，最多并行 3 次。三组均使用温度 0、默认服务层级、单次模型输出最多 4,096 token。辅助请求也计入网关步数，一次审核步会调用两个模型。每批三组共享 10 美元的估算费用停止阈值；已发出的并行请求可能让总额超过阈值。选择性审核关闭随机抽查。

OpenCode 在独立工作区内可读取、搜索和编辑文件，不能调用 shell、联网工具或子代理。CLI 结束后，评测器运行外置验收。原五题使用隐藏 unittest；仓库题用修复提交中的指定隐藏用例和父提交中的相关回归测试，覆盖范围见 `repo_cases.py`。整体通过要求 CLI 正常完成且规定测试全部通过。

## 离线生成报告

有原五题旧策略的历史目录时直接复用。如需重新生成旧策略基线，再运行下列第一条 Python 命令，**会单独产生模型费用**。

```powershell
$old = 'outputs/repro-broad-original'
uv run --locked python "$bench/run_study.py" $old --suite original --review-mode broad
```

只有两批新结果时，可分别生成各自报告。三批齐全时，把 `$old` 指向旧策略批次（已有记录为 `outputs/openai-paired-20261202-1831`），再运行最后一条命令生成总对照。

```powershell
uv run --locked python "$bench/report.py" $easy
uv run --locked python "$bench/report.py" $repos
uv run --locked python "$bench/compare_selective.py" $old $easy $repos outputs/repro-comparison
```

各批次的 `plan.json` 保存运行参数，`ledger.jsonl` 保存逐调用收据、模型和 token 用量，`runs.jsonl` 保存逐题结果。`report.py` 写入 `report.md`、`metrics.json`；总对照写入 `comparison.md`、`comparison.json`。费用按收据区分未缓存输入、缓存输入和输出计价。**条件接受率**是取得有效审核裁决的步骤中，原样接受的段数除以受审段数。无效裁决的调用及费用另计，分母为零时显示缺值。任务通过率单独按已判定的运行计算。

`run_study.py` 和 `validated_study.py` 可追加 `--fallback-on-invalid` 来评测产品默认启用的大模型接手。计划文件会记录这一设置。新试次额外保存 `wall_elapsed_ms`，覆盖 OpenCode 提交到退出的时间，包含运行内的工具验证与恢复。外部验收用于判定成功，单独在运行结束后执行。

只做一轮自适应与大模型配对时，运行 `uv run --locked python benchmarks/specharness_live/validated_study.py outputs/paired-live --rounds 1 --fallback-on-invalid --arms adaptive strong_only`。此命令对固定五题执行十次真实模型试次。

## 参数级审核和空搜索升级的复测

沿用上文的环境和固定模型。选题用两个单模型各一次，选定后在全新目录正式运行三组。`run_study.py` 调用真实 API 并计费，准备快照、选题和离线汇总在本地运行。

```powershell
$study = 'outputs/repro-params-v2'
New-Item -ItemType Directory -Path $study
uv run --locked python "$bench/repo_cases.py" --prepare --validate
uv run --locked python "$bench/repo_middle.py" --prepare --validate
uv run --locked python "$bench/run_study.py" "$study/regression-easy" --suite original --review-mode selective --phase regression
uv run --locked python "$bench/run_study.py" "$study/regression-hard" --suite repositories --review-mode selective --phase regression
uv run --locked python "$bench/run_study.py" "$study/screen-a" --suite middle --review-mode selective --phase screening --arms weak_only strong_only
uv run --locked python "$bench/select_middle.py" "$study/screen-a" --output "$study/selection.json"
$selected = (Get-Content -Raw "$study/selection.json" | ConvertFrom-Json).formal_cases
if ($selected.Count -gt 0) {
    uv run --locked python "$bench/run_study.py" "$study/formal" --suite middle --review-mode selective --phase formal --cases @selected
}
```

若只需复跑已锁定的五题，可直接将 `$selected` 设为 `@('click-3152','packaging-1246','packaging-1316','click-3068','packaging-1332')`。自行重新校准可能选到不同任务。校准成绩和正式成绩分别统计。

汇总器接受包含 `studies` 数组的 JSON 清单。每项提供 `label`、`phase`、相对清单的 `directory`。历史、预筛、回归和正式组分别用 `historical`、`screening`、`regression`、`formal`。运行 `python benchmarks/specharness_live/report_v2.py manifest.json` 会写出逐题成绩、无效审核次数、费用和强模型接手原因。

v2.1 复用 v2 已锁定的原题、仓库题、正式题及两组单模型记录。以下三条命令仅重跑 15 次协同组，调用真实 API 并产生费用。沿用前文的五个正式题 ID 和原预算。

```powershell
uv run --locked python "$bench/run_study.py" "$study/v21-easy" --suite original --review-mode selective --phase regression --arms adaptive
uv run --locked python "$bench/run_study.py" "$study/v21-hard" --suite repositories --review-mode selective --phase regression --arms adaptive
uv run --locked python "$bench/run_study.py" "$study/v21-formal" --suite middle --review-mode selective --phase formal --arms adaptive --cases @selected
```

清单中给以上三项设置 `"cohort": "v2.1"`，并分别用 `controls_from` 指向相对清单的 `regression-easy`、`regression-hard` 和 `formal` 目录。汇总器核对逐题列表与实验组后复用原单模型结果；v2.1 费用仅计入本轮新调用。

## 三轮补丁验证实验

先按上文固定 OpenCode 2.3.2、两款模型和中等难度仓库快照。从仓库根目录运行以下命令。准备和汇总均在本地完成；`validated_study.py` 会实际发起模型请求，运行 45 个新的 OpenCode 会话。

```powershell
$bench = 'benchmarks/specharness_live'
$output = 'outputs/repro-validated-v3'
uv run --locked python "$bench/repo_cases.py" --prepare
uv run --locked python "$bench/repo_middle.py" --prepare --validate
uv run --locked python "$bench/visible_checks.py" --validate "$output/public-validation"
uv run --locked python "$bench/validated_study.py" $output --rounds 3
uv run --locked python "$bench/report_v3.py" $output
```

每题的可见验收副本位于试次仓库内的 `tests/test_specharness_visible.py`。宿主在独立目录执行相同字节的权威副本，隐藏验收和上游回归只在任务结束后运行。三个策略共享语法、导入和公开行为检查。单模型组使用本组模型修复，协同组把局部修复交给强模型。每个补丁最多两次，每题最多四次。输出目录的每个 `round-N` 含原始步骤、API 回执、补丁检查记录、修复输入输出，以及应用前后的代码副本。`report-v3.md` 和 `report-v3.json` 按轮、题目和路线报告费用与成功率。

## 按任务类型对照

八种编码任务分开计分：修复错误实现、按规格从零实现、把旧契约改成新契约、拒绝非法输入、拆出指定的新入口、让两个模块遵守同一规则、保留旧行为并补上新情况、失败时不能留下半成品。每种五道题，三组各跑一遍，隐藏测试在任务结束后判定。这条命令会调用 OpenAI 并产生费用，运行前要设置 `OPENAI_API_KEY`。

```powershell
$types = 'outputs/task-types'
uv run --locked python "$bench/run_task_types.py" $types
uv run --locked python "$bench/report_task_types.py" $types
```

汇总写入 `task-types.md`。各类型的通过率不要加总。对话工具、生活服务、MCP 和长业务流程分别使用 `benchmarks/tau2`、`vitabench`、`mcp_atlas`、`automationbench`，不并进这一批编码题。没有模型密钥时，可以用 `code/generate_synthetic_task_types.py` 生成模拟试次，再交给上面的汇总命令。模拟结果必须单独存放，不能写成实测。
