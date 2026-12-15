"""Offline, matched v2/v3 comparison for the frozen 2026-12-15 delegation study."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean

from specharness.study_report import ARM_NAMES, ARMS, DIAGNOSES, build_report

REFERENCE = Path(__file__).parent / "recorded/2026-12-15/delegated"
DESIGN = (
    "scope",
    "source",
    "rounds",
    "cases",
    "arms",
    "models",
    "price_per_million",
    "workers",
    "max_completion_tokens",
    "max_calls_per_trial",
    "temperature",
    "review_mode",
    "sample_rate",
    "fallback_on_invalid",
)


def _manifest(folder):
    return json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig"))


def _summaries(row):
    actions = row.get("delegate_actions")
    if not isinstance(actions, dict) or any(type(n) is not int or n < 0 for n in actions.values()):
        raise ValueError("v3 缺少有效的子任务动作计数。")
    children = [s for s in row["steps"] if s["worker"] == "delegate"]
    lengths = Counter(s["delegate_id"] for s in children)
    closing = actions.get("summary_only_steps", 0)
    if (
        set(actions) - {"read_file", "glob", "summary", "other", "summary_only_steps"}
        or max(lengths.values(), default=0) > 7
        or actions.get("read_file", 0) < closing
        or closing != sum(n == 7 for n in lengths.values())
        or sum(actions.values()) - closing != sum(s["status"] == "completed" for s in children)
    ):
        raise ValueError("无工具收尾或动作计数与子任务步骤不符。")
    return closing


def _load(folder, version, design):
    plan = _manifest(folder)
    if not isinstance(plan, dict) or plan.get("suite") != f"delegated-readonly-{version}":
        raise ValueError(f"预期 {version} 的只读委派记录。")
    for key in DESIGN:
        if plan.get(key) != design[key]:
            raise ValueError(f"{version} 的 {key} 与复测设计不符。")
    with (folder / "rows.jsonl").open(encoding="utf-8-sig") as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    report = build_report(plan, rows)
    if (
        plan.get("stop_reason") is not None
        or plan.get("completed_trials") != report["study"]["expected_trials"]
        or len(rows) != plan["completed_trials"]
        or any("round" not in r for r in rows)
        or (version == "v2" and any("delegate_actions" in r for r in rows))
    ):
        raise ValueError(f"{version} 未完整记录所有题目、轮次和策略。")
    index = {}
    for match in report["cases"]:
        for arm, trial in match["arms"].items():
            if (
                "issue" in trial
                or not trial["pricing_complete"]
                or trial["elapsed_ms"] is None
                or not 1 <= trial["provider_attempts"] <= plan["max_calls_per_trial"]
                or (trial["verdict"] == "call_limit" and trial["provider_attempts"] != 12)
            ):
                raise ValueError(f"{version} 有不可用试次：{match['id']} / {arm}")
            index[match["fixture_id"], match["round"], arm] = trial
    if sum(r["provider_attempts"] for r in rows) != plan.get("attempts") or not math.isclose(
        math.fsum(r["cost_usd"] for r in rows), plan.get("standard_usd", -1)
    ):
        raise ValueError(f"{version} 的调用次数或标准费用与清单不符。")
    for row in rows:
        index[row["case_id"], row["round"], row["arm"]]["closing"] = (
            _summaries(row) if version == "v3" else 0
        )
    return index, report["paired_vs_fixed"]["adaptive"]


def _metrics(rows):
    passed = sum(r["status"] == "success" for r in rows)
    costs = math.fsum(r["known_cost_usd"] for r in rows)
    return (
        f"{passed}/{len(rows)}",
        sum(r["verdict"] == "missing_delegate_evidence" for r in rows),
        sum(r["verdict"] == "call_limit" for r in rows),
        f"{costs / passed:.5f}" if passed else "—",
        f"{mean(r['elapsed_ms'] for r in rows) / 1000:.2f}",
    )


def compare(v2, v3):
    design = _manifest(REFERENCE)
    old, previous = _load(v2, "v2", design)
    new, current = _load(v3, "v3", design)
    lines = [
        "# 只读委派同题回归 · 六步版 v2 → 可收尾版 v3",
        "",
        "12 题 × 2 轮 × 4 组，每试次最多 12 次模型调用。费用按普通输入价估算，"
        "含失败试次。平均耗时覆盖全部试次。两批先后执行，路径和延迟可能变化，"
        "仅用于同题回归诊断。",
        "",
        "| 策略 | 通过 | 缺证据 | 调用耗尽 | 每成功一次（美元） | 平均秒数 |"
        " 败转胜 | 胜转败 | v3 收尾次数 | 收尾试次通过 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    changes = []
    for arm in ARMS:
        keys = [key for key in old if key[2] == arm]
        before, after = [old[k] for k in keys], [new[k] for k in keys]
        metrics = " | ".join(
            f"{a} → {b}" for a, b in zip(_metrics(before), _metrics(after), strict=True)
        )
        flips = Counter()
        for key in keys:
            a, b = old[key], new[key]
            if a["verdict"] != b["verdict"]:
                flips[a["status"], b["status"]] += 1
                changes.append(
                    f"| {key[0]} | {key[1]} | {ARM_NAMES[arm]} | {DIAGNOSES[a['diagnosis']]} "
                    f"→ {DIAGNOSES[b['diagnosis']]} | {b['closing']} |"
                )
        closed = [r for r in after if r["closing"]]
        successes = sum(r["status"] == "success" for r in closed)
        fraction = f"{successes}/{len(closed)}" if closed else "—"
        lines.append(
            f"| {ARM_NAMES[arm]} | {metrics} | {flips['failed', 'success']} | "
            f"{flips['success', 'failed']} | {sum(r['closing'] for r in closed)} | "
            f"{fraction} |"
        )
    lines.extend(["", "## 按步路由与固定选模", ""])
    for version, paired in (("v2", previous), ("v3", current)):
        counts = paired["outcome_counts"]
        reduction = paired["cost_per_success_reduction_rate"]
        diff = f"{-reduction:+.1%}" if reduction is not None else "—"
        lines.append(
            f"- {version} 两组都通过 {counts['both_success']} 对，仅按步路由通过 "
            f"{counts['arm_only_success']} 对，仅固定选模通过 "
            f"{counts['baseline_only_success']} 对，"
            f"均失败 {counts['both_failed']} 对。按步路由相对固定选模的单次成功费用变化为 {diff}。"
        )
    lines.extend(["", "## 判定发生变化的试次", ""])
    if changes:
        lines.extend(
            [
                "| 题号 | 轮次 | 策略 | v2 → v3 | v3 收尾次数 |",
                "| --- | ---: | --- | --- | ---: |",
                *changes,
            ]
        )
    else:
        lines.append("所有配对的判定相同。")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v2", type=Path)
    parser.add_argument("v3", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        text = compare(args.v2, args.v3)
        if args.output:
            if args.output.resolve() in {
                (folder / name).resolve()
                for folder in (args.v2, args.v3, REFERENCE)
                for name in ("manifest.json", "rows.jsonl", "ledger.jsonl")
            }:
                parser.error("输出路径不能覆盖原始记录。")
            args.output.write_text(text, encoding="utf-8")
        else:
            print(text, end="")
    except (OSError, ValueError, TypeError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
