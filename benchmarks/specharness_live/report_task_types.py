"""Summarize complete, matched coding trials separately for each task type."""

import argparse
import json
import math
from pathlib import Path
from statistics import mean

from report import ARMS, rows
from task_types import CASES, TYPES

ARM_NAMES = {"weak_only": "小模型", "adaptive": "协同", "strong_only": "大模型"}
COMPARISONS = (
    ("adaptive", "weak_only"),
    ("adaptive", "strong_only"),
    ("weak_only", "strong_only"),
)


def _names(values):
    return (
        isinstance(values, list)
        and all(isinstance(value, str) and value.strip() for value in values)
        and len(set(values)) == len(values)
    )


def _validate_plan(plan):
    if not isinstance(plan, dict) or plan.get("suite", "task-types") != "task-types":
        raise ValueError("Plan must describe the task-types suite")
    cases, arms = plan.get("cases"), plan.get("arms")
    types, labels = plan.get("task_types"), plan.get("type_labels")
    if not _names(arms) or set(arms) != set(ARMS):
        raise ValueError("Plan must list each of the three study arms exactly once")
    if not _names(cases) or not cases or set(cases) - CASES.keys():
        raise ValueError("Plan must list distinct coding task IDs from the study suite")
    if not isinstance(types, dict) or types != {case: CASES[case]["task_type"] for case in cases}:
        raise ValueError("Plan task types disagree with the selected coding tasks")
    if (
        not isinstance(labels, dict)
        or set(labels) != set(TYPES)
        or not _names(list(labels.values()))
    ):
        raise ValueError("Plan must label all eight task types once")
    if type(plan.get("synthetic", False)) is not bool:
        raise ValueError("Plan synthetic marker must be a Boolean")
    planned = len(cases) * len(arms)
    if "expected_trials" in plan and (
        type(plan["expected_trials"]) is not int or plan["expected_trials"] != planned
    ):
        raise ValueError("Plan expected trial count disagrees with the selected tasks and arms")
    return {(case, arm) for case in cases for arm in arms}


def _count(value):
    return type(value) is int and value >= 0


def _validate_outcome(row, synthetic):
    success = row.get("success")
    if type(success) is not bool:
        raise ValueError("Trial success must be a Boolean")
    if "synthetic" in row and row["synthetic"] is not synthetic:
        raise ValueError("Trial synthetic marker disagrees with the plan")
    tested, passed = row.get("tests_run"), row.get("tests_passed")
    if not (synthetic and tested is None and passed is None):
        if not (_count(tested) and _count(passed) and passed <= tested):
            raise ValueError("Invalid hidden test counts")
        if success and not (tested and passed == tested):
            raise ValueError("Successful trial requires all hidden tests to pass")
    hidden = (row.get("hidden_run"), row.get("hidden_passed"))
    if any(value is not None for value in hidden) and (
        not all(_count(value) for value in hidden) or hidden != (tested, passed)
    ):
        raise ValueError("Hidden test counts disagree with the total for this suite")
    reason = row.get("stop_reason")
    if reason is not None and (reason == "completed") != success:
        raise ValueError("Trial success disagrees with its stop reason")
    if not success and tested and passed == tested and reason is None:
        raise ValueError("Trial with all tests passing needs a failure reason")


def _index_runs(plan, expected, runs):
    index = {}
    for row in runs:
        case, arm = row.get("case"), row.get("arm")
        if not isinstance(case, str) or not isinstance(arm, str) or (case, arm) not in expected:
            raise ValueError("Trial task or arm is outside the plan")
        key = (case, arm)
        if key in index:
            raise ValueError(f"Duplicate trial: {key}")
        if row.get("task_type", plan["task_types"][case]) != plan["task_types"][case]:
            raise ValueError(f"Trial task type disagrees with the plan: {key}")
        try:
            _validate_outcome(row, plan.get("synthetic", False))
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from exc
        index[key] = row
    if missing := expected - index.keys():
        raise ValueError(f"Missing trials: {sorted(missing)}")
    if "completed_trials" in plan and (
        type(plan["completed_trials"]) is not int or plan["completed_trials"] != len(index)
    ):
        raise ValueError("Plan completed trial count disagrees with the recorded trials")
    if "complete_cases" in plan:
        complete = plan["complete_cases"]
        if not _names(complete) or set(complete) != set(plan["cases"]):
            raise ValueError("Plan complete cases disagree with the recorded trials")
    return index


def _measure(value):
    if type(value) in (float, int):
        try:
            if value >= 0 and math.isfinite(value):
                return value
        except OverflowError:
            pass
    return None


def _standard_cost(row, synthetic):
    detail = row.get("detail")
    if not isinstance(detail, dict):
        return None
    if synthetic:
        return _measure(detail.get("known_cost_usd"))
    if detail.get("unpriced_steps") or (
        detail.get("steps") == [] and detail.get("known_cost_usd") == 0
    ):
        return None
    steps = detail.get("steps")
    if isinstance(steps, list) and any(
        not isinstance(step, dict) or ("cost_usd" in step and _measure(step["cost_usd"]) is None)
        for step in steps
    ):
        return None
    if "cost_usd" in detail:
        return _measure(detail["cost_usd"])
    # Earlier task-type logs reported only the known amount.
    return _measure(detail.get("known_cost_usd"))


def _cost_summary(prices):
    known = [price for price in prices if price is not None]
    subtotal = math.fsum(known) if known else None
    return {
        "total_usd": subtotal if len(known) == len(prices) else None,
        "known_usd": subtotal,
        "priced_trials": len(known),
        "trials": len(prices),
    }


def _arm_summary(runs, synthetic):
    standard = [_standard_cost(row, synthetic) for row in runs]
    after_cache = [
        None if synthetic else _measure(row.get("provider_estimate_usd")) for row in runs
    ]
    standard_cost = _cost_summary(standard)
    return {
        "runs": len(runs),
        "success": sum(row["success"] for row in runs),
        "usd": standard_cost["total_usd"],
        "standard_cost": standard_cost,
        "after_cache_cost": _cost_summary(after_cache),
    }


def _timing(matches, key, factor):
    times = [
        (case, _measure(left.get(key)), _measure(right.get(key))) for case, left, right in matches
    ]
    timed = [
        (case, left * factor, right * factor)
        for case, left, right in times
        if left is not None and right is not None
    ]
    return {
        "pairs": len(timed),
        "case_ids": [case for case, _, _ in timed],
        "mean_left_s": mean(left for _, left, _ in timed) if timed else None,
        "mean_right_s": mean(right for _, _, right in timed) if timed else None,
        "mean_delta_s": mean(left - right for _, left, right in timed) if timed else None,
        "left_faster": sum(left < right for _, left, right in timed),
        "right_faster": sum(right < left for _, left, right in timed),
        "tie": sum(left == right for _, left, right in timed),
    }


def _compare(cases, runs, arm, baseline):
    outcome = {
        (True, False): "left_only",
        (False, True): "right_only",
        (True, True): "both_passed",
        (False, False): "both_failed",
    }
    matches = [(case, runs[case, arm], runs[case, baseline]) for case in cases]
    case_ids = {name: [] for name in outcome.values()}
    for case, left, right in matches:
        case_ids[outcome[left["success"], right["success"]]].append(case)
    return {
        "left": arm,
        "right": baseline,
        "pairs": len(matches),
        "outcomes": {name: len(cases) for name, cases in case_ids.items()},
        "outcome_case_ids": case_ids,
        "opencode_wall": _timing(matches, "wall_elapsed_ms", 0.001),
        "trial_elapsed": _timing(matches, "elapsed_s", 1),
    }


def summarize(root):
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8-sig"))
    expected = _validate_plan(plan)
    runs = _index_runs(plan, expected, rows(root / "runs.jsonl"))
    synthetic = plan.get("synthetic", False)
    by_type = {}
    for task_type in plan["type_labels"]:
        cases = [case for case in plan["cases"] if plan["task_types"][case] == task_type]
        by_type[task_type] = {
            "cases": cases,
            "arms": {
                arm: _arm_summary([runs[case, arm] for case in cases], synthetic) for arm in ARMS
            },
            "paired": {
                f"{arm}_vs_{baseline}": _compare(cases, runs, arm, baseline)
                for arm, baseline in COMPARISONS
            },
        }
    return {
        "labels": plan["type_labels"],
        "by_type": by_type,
        "trials": len(runs),
        "synthetic": synthetic,
        "seed": plan.get("seed"),
    }


def _cost_cell(cost):
    coverage = f"{cost['priced_trials']}/{cost['trials']}"
    if cost["total_usd"] is not None:
        return f"${cost['total_usd']:.6f}（{coverage}）"
    if cost["known_usd"] is not None:
        return f"—（已知 ${cost['known_usd']:.6f}，{coverage}）"
    return f"—（{coverage}）"


def _elapsed(clock, size):
    if not clock["pairs"]:
        return "—"
    return (
        f"{clock['mean_left_s']:.2f} / {clock['mean_right_s']:.2f} 秒（{clock['pairs']}/{size} 对）"
    )


def _label(value):
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "&#124;")
        .replace("\n", " ")
        .replace("\r", " ")
    )


def markdown(data):
    lines = ["# 按任务类型的对照", ""]
    if data["synthetic"]:
        seed = data["seed"]
        seed_note = f"（种子 {seed}）" if _count(seed) else ""
        lines += [f"通过与费用来自模拟抽样{seed_note}，仅用于检查评测流程。", ""]
    else:
        lines += ["试次通过要求正常结束且隐藏测试全部通过。", ""]
    lines += [
        "每种任务内，三组做同一批题。费用含失败试次。费用单元格括号内给出计价覆盖，"
        "仅有部分价格时显示已完整计价试次的小计。",
        "",
    ]
    for task_type, label in data["labels"].items():
        block = data["by_type"][task_type]
        lines += [
            f"## {_label(label)}",
            "",
            "| 策略 | 通过 / 试次 | "
            + ("模拟费用 |" if data["synthetic"] else "标准价估算 | 缓存后估算 |"),
            "| --- | ---: | ---: |" + ("" if data["synthetic"] else " ---: |"),
        ]
        for arm, values in block["arms"].items():
            lines.append(
                f"| {ARM_NAMES[arm]} | {values['success']}/{values['runs']} | "
                + _cost_cell(values["standard_cost"])
                + (" |" if data["synthetic"] else f" | {_cost_cell(values['after_cache_cost'])} |")
            )
        if not data["synthetic"]:
            lines += [
                "",
                "标准价按未缓存输入及输出单价估算。缓存后估算按收到的缓存用量和单价计算。",
            ]
        lines += [
            "",
            "| 对照（左 / 右） | 仅左通过 | 仅右通过 | 均通过 | 均失败 | "
            "OpenCode 平均耗时（左 / 右） | 全试次平均耗时（左 / 右） |",
            "| --- | ---: | ---: | ---: | ---: | --- | --- |",
        ]
        for pair in block["paired"].values():
            o = pair["outcomes"]
            lines.append(
                f"| {ARM_NAMES[pair['left']]} / {ARM_NAMES[pair['right']]} | "
                f"{o['left_only']} | {o['right_only']} | {o['both_passed']} | {o['both_failed']} | "
                f"{_elapsed(pair['opencode_wall'], pair['pairs'])} | "
                f"{_elapsed(pair['trial_elapsed'], pair['pairs'])} |"
            )
        lines.append("")
    return "\n".join(lines)


def main(root):
    data = summarize(root)
    (root / "task-types.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    (root / "task-types.md").write_text(markdown(data), encoding="utf-8")
    counts = {
        task_type: block["arms"]["adaptive"]["success"]
        for task_type, block in data["by_type"].items()
    }
    print(f"Scored {data['trials']} trials. Adaptive by type: {counts}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        main(args.root.resolve())
    except (OSError, ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
