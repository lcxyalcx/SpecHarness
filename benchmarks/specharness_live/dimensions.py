"""Score one frozen three-round study on separate outcome, cost, route, and recovery axes.

Reads the local trial artifacts only. It does not call a model.
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from report import ARMS, LABELS, rows
from report_v3 import cash, checked, fmt_ratio, pairs, read_round

RECOVERY = "workspace postcheck recovery"
ROUTES = ("weak", "review", "strong")


def complete(run, passed):
    return int(run > 0 and passed == run)


def tool_action(step):
    return any(seg.get("kind") == "tool_call" for seg in step.get("segments") or [])


def take(counters, key):
    return counters.get(key, 0)


def profile(row, counters):
    """One trial. Outcome flags come from the audited counters; routes come from the trace."""
    steps = row["detail"]["steps"]
    recovery = [step for step in steps if step.get("reason") == RECOVERY]
    acted = [step for step in recovery if tool_action(step)]
    closed = [step for step in recovery if step.get("status") == "failed" and not tool_action(step)]
    elapsed = row.get("elapsed_s")
    checked(type(elapsed) in (int, float) and elapsed >= 0, row["session_id"] + " missing elapsed")
    hidden_run, hidden_passed = take(counters, "hidden_run"), take(counters, "hidden_passed")
    regression_run = take(counters, "regression_run")
    regression_passed = take(counters, "regression_passed")
    public = take(counters, "public_terminal_pass")
    success = take(counters, "success")
    routes = Counter(step.get("route") for step in steps)
    checked(sum(routes.values()) == len(steps), row["session_id"] + " route count")
    return {
        "success": success,
        "public": public,
        "hidden_full": complete(hidden_run, hidden_passed),
        "regression_full": complete(regression_run, regression_passed),
        "public_only": int(public and not success),
        "hidden_run": hidden_run,
        "hidden_passed": hidden_passed,
        "regression_run": regression_run,
        "regression_passed": regression_passed,
        "elapsed_s": elapsed,
        "steps": len(steps),
        "routes": {route: routes[route] for route in ROUTES},
        "recovery_steps": len(recovery),
        "recovery_entered": int(bool(recovery)),
        "recovery_acted": int(bool(acted)),
        "recovery_closed": int(bool(closed)),
        "recovery_closed_without_action": int(bool(recovery) and bool(closed) and not acted),
        "recovered_success": int(bool(recovery) and success),
        "cost_units": take(counters, "cost_units"),
        "execution_units": take(counters, "execution_cost_units"),
        "review_units": take(counters, "review_cost_units"),
        "local_units": take(counters, "local_cost_units"),
        "review_calls": take(counters, "review_calls"),
        "review_invalid": take(counters, "review_invalid"),
        "reviewed_segments": take(counters, "reviewed_segments"),
        "accepted_segments": take(counters, "accepted_segments"),
        "local_calls": take(counters, "local_calls"),
        "local_applied": take(counters, "local_result_applied"),
        "local_invalid": take(counters, "local_result_invalid"),
        "local_unfixed": take(counters, "local_result_checks_failed"),
        "first_edit_pass": take(counters, "first_edit_pass"),
        "tasks_with_edit": take(counters, "tasks_with_edit"),
        "patches": take(counters, "patches"),
        "initial_pass": take(counters, "initial_pass"),
        "recovered_patch": take(counters, "recovered_patch"),
    }


def load(root):
    frozen = json.loads(
        (root / "public-validation" / "public-checks-sha256.json").read_text(encoding="utf-8")
    )
    seen_ids, sessions, trials = set(), set(), []
    plans = []
    for number in (1, 2, 3):
        folder = root / f"round-{number}"
        plan, audited = read_round(folder, frozen, seen_ids, sessions)
        checked(plan["round"] == number and tuple(plan["arms"]) == ARMS, "Unexpected round design")
        if plans:
            checked(plans[0]["cases"] == plan["cases"], "Cross-round case drift")
        plans.append(plan)
        runs = {(row["case"], row["arm"]): row for row in rows(folder / "runs.jsonl")}
        checked(len(runs) == len(audited), f"Run index mismatch: {folder}")
        for trial in audited:
            row = runs[trial["case"], trial["arm"]]
            checked(row["session_id"] == trial["session_id"], trial["session_id"])
            trial["profile"] = profile(row, trial["counters"])
            trials.append(trial)
    return plans[0]["cases"], trials


def _sum(trials, key):
    return sum(trial["profile"][key] for trial in trials)


def _dollars(units):
    return units / 10_000_000


def _median(values):
    return median(values) if values else None


def arm_report(trials):
    n = len(trials)
    success = _sum(trials, "success")
    units = _sum(trials, "cost_units")
    routes = {route: sum(t["profile"]["routes"][route] for t in trials) for route in ROUTES}
    steps = _sum(trials, "steps")
    entered = _sum(trials, "recovery_entered")
    return {
        "runs": n,
        "success": success,
        "public": _sum(trials, "public"),
        "hidden_full": _sum(trials, "hidden_full"),
        "regression_full": _sum(trials, "regression_full"),
        "public_only": _sum(trials, "public_only"),
        "hidden_passed": _sum(trials, "hidden_passed"),
        "hidden_run": _sum(trials, "hidden_run"),
        "regression_passed": _sum(trials, "regression_passed"),
        "regression_run": _sum(trials, "regression_run"),
        "usd": _dollars(units),
        "step_usd": _dollars(units) / steps if steps else None,
        "usd_per_success": _dollars(units) / success if success else None,
        "execution_usd": _dollars(_sum(trials, "execution_units")),
        "review_usd": _dollars(_sum(trials, "review_units")),
        "local_usd": _dollars(_sum(trials, "local_units")),
        "steps": steps,
        "routes": routes,
        "recovery_entered": entered,
        "recovery_acted": _sum(trials, "recovery_acted"),
        "recovery_closed_without_action": _sum(trials, "recovery_closed_without_action"),
        "recovered_success": _sum(trials, "recovered_success"),
        "recovery_steps": _sum(trials, "recovery_steps"),
        "review_calls": _sum(trials, "review_calls"),
        "review_invalid": _sum(trials, "review_invalid"),
        "reviewed_segments": _sum(trials, "reviewed_segments"),
        "accepted_segments": _sum(trials, "accepted_segments"),
        "local_calls": _sum(trials, "local_calls"),
        "local_applied": _sum(trials, "local_applied"),
        "local_invalid": _sum(trials, "local_invalid"),
        "local_unfixed": _sum(trials, "local_unfixed"),
        "first_edit_pass": _sum(trials, "first_edit_pass"),
        "tasks_with_edit": _sum(trials, "tasks_with_edit"),
        "patches": _sum(trials, "patches"),
        "initial_pass": _sum(trials, "initial_pass"),
        "recovered_patch": _sum(trials, "recovered_patch"),
        "elapsed_median_s": _median([t["profile"]["elapsed_s"] for t in trials]),
        "elapsed_success_median_s": _median(
            [t["profile"]["elapsed_s"] for t in trials if t["profile"]["success"]]
        ),
    }


def exceptions(trials):
    listed = []
    for trial in trials:
        view = trial["profile"]
        if view["public_only"] or view["recovery_closed_without_action"]:
            listed.append(
                {
                    "round": trial["round"],
                    "case": trial["case"],
                    "arm": trial["arm"],
                    "public_only": view["public_only"],
                    "recovery_closed_without_action": view["recovery_closed_without_action"],
                    "hidden_passed": view["hidden_passed"],
                    "hidden_run": view["hidden_run"],
                }
            )
    return sorted(listed, key=lambda item: (item["case"], item["arm"], item["round"]))


def stability(cases, trials):
    table = []
    for case in cases:
        row = {"case": case}
        for arm in ARMS:
            matched = [t for t in trials if t["case"] == case and t["arm"] == arm]
            checked(len(matched) == 3, case + " " + arm)
            row[arm] = sum(t["profile"]["success"] for t in matched)
        table.append(row)
    return table


def seconds(value):
    return "—" if value is None else f"{value:.2f}"


def markdown(data):
    lines = [
        "# 五题三轮的分维度评测",
        "",
        "同一批冻结试次沿八个维度分别计分，主成功仍是 CLI 正常结束、终局公开检查、"
        "隐藏测试和相关回归全部通过。其余维度只解释差距，不替代主成功。"
        "数字来自已有轨迹和回执，本次没有新的模型调用。",
        "",
        "## 终局与分层验收",
        "",
        "| 路线 | 主成功 | 公开终局 | 隐藏整组 | 回归整组 | 只过公开 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        m = data["arms"][arm]
        n = m["runs"]
        lines.append(
            "| "
            + " | ".join(
                [
                    LABELS[arm],
                    fmt_ratio(m["success"], n),
                    fmt_ratio(m["public"], n),
                    fmt_ratio(m["hidden_full"], n),
                    fmt_ratio(m["regression_full"], n),
                    fmt_ratio(m["public_only"], n),
                ]
            )
            + " |"
        )
    lines += [
        "",
        "隐藏用例通过比例按实际跑到的用例计，未跑起来的试次不进入分母。",
        "",
        "| 路线 | 隐藏用例 | 回归用例 |",
        "|---|---:|---:|",
    ]
    for arm in ARMS:
        m = data["arms"][arm]
        lines.append(
            f"| {LABELS[arm]} | {fmt_ratio(m['hidden_passed'], m['hidden_run'])} "
            f"| {fmt_ratio(m['regression_passed'], m['regression_run'])} |"
        )
    lines += [
        "",
        "## 费用",
        "",
        "| 路线 | 总费用 | 步均 | 每条主成功 | 执行 | 审核 | 局修 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        m = data["arms"][arm]
        lines.append(
            f"| {LABELS[arm]} | {cash(m['usd'])} | {cash(m['step_usd'])} "
            f"| {cash(m['usd_per_success'])} | {cash(m['execution_usd'])} "
            f"| {cash(m['review_usd'])} | {cash(m['local_usd'])} |"
        )
    lines += [
        "",
        "## 调度与失败恢复",
        "",
        "| 路线 | 小模型步 | 审核步 | 大模型步 | 进入恢复的试次 | 恢复中做过工具 | "
        "恢复中直接收尾 | 恢复后主成功 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        m = data["arms"][arm]
        n = m["runs"]
        lines.append(
            f"| {LABELS[arm]} | {m['routes']['weak']} | {m['routes']['review']} "
            f"| {m['routes']['strong']} | {fmt_ratio(m['recovery_entered'], n)} "
            f"| {m['recovery_acted']} | {m['recovery_closed_without_action']} "
            f"| {fmt_ratio(m['recovered_success'], m['recovery_entered'])} |"
        )
    lines += [
        "",
        "进入恢复指至少一个网关步的理由是 workspace postcheck recovery。"
        "直接收尾指这些步里出现过失败状态、且该步没有工具调用，并且该试次在恢复中没有别的工具步。",
        "",
        "## 审核、局修与稳定性",
        "",
        "| 路线 | 审核调用 / 无效 | 接受 / 有效受审段 | 局修调用 / 写回 | 首个编辑即过公开 |",
        "|---|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        m = data["arms"][arm]
        lines.append(
            f"| {LABELS[arm]} | {m['review_calls']}/{m['review_invalid']} "
            f"| {fmt_ratio(m['accepted_segments'], m['reviewed_segments'])} "
            f"| {m['local_calls']}/{m['local_applied']} "
            f"| {fmt_ratio(m['first_edit_pass'], m['tasks_with_edit'])} |"
        )
    lines += [
        "",
        "| 题目 | 小模型 | 协同 | 强模型 |",
        "|---|---:|---:|---:|",
    ]
    for row in data["stability"]:
        cells = " | ".join(f"{row[arm]}/3" for arm in ARMS)
        lines.append(f"| {row['case']} | {cells} |")
    lines += [
        "",
        "## 同轮同题配对与耗时",
        "",
        "| 对比（左组主成功） | 胜 | 负 | 双通过 | 双失败 |",
        "|---|---:|---:|---:|---:|",
    ]
    for pair in data["pairs"]:
        lines.append(
            f"| {LABELS[pair['left']]} 对 {LABELS[pair['right']]} "
            f"| {pair.get('win', 0)} | {pair.get('loss', 0)} "
            f"| {pair.get('both_pass', 0)} | {pair.get('both_fail', 0)} |"
        )
    lines += [
        "",
        "| 路线 | 全部试次耗时中位数（秒） | 主成功试次耗时中位数（秒） |",
        "|---|---:|---:|",
    ]
    for arm in ARMS:
        m = data["arms"][arm]
        lines.append(
            f"| {LABELS[arm]} | {seconds(m['elapsed_median_s'])} | "
            f"{seconds(m['elapsed_success_median_s'])} |"
        )
    if data["exceptions"]:
        lines += [
            "",
            "## 需要单独看的试次",
            "",
            "| 轮次 | 题目 | 路线 | 只过公开 | 恢复后未做工具即收尾 | 隐藏通过 / 运行 |",
            "|---:|---|---|---:|---:|---:|",
        ]
        for item in data["exceptions"]:
            lines.append(
                f"| {item['round']} | {item['case']} | {LABELS[item['arm']]} "
                f"| {item['public_only']} | {item['recovery_closed_without_action']} "
                f"| {item['hidden_passed']}/{item['hidden_run']} |"
            )
    lines.append("")
    return "\n".join(lines)


def build(root):
    cases, trials = load(root)
    data = {
        "source": str(root),
        "cases": cases,
        "arms": {arm: arm_report([t for t in trials if t["arm"] == arm]) for arm in ARMS},
        "stability": stability(cases, trials),
        "pairs": pairs(trials),
        "exceptions": exceptions(trials),
        "trials": len(trials),
    }
    return data


def main(root):
    data = build(root)
    (root / "dimensions.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (root / "dimensions.md").write_text(markdown(data), encoding="utf-8")
    adaptive = data["arms"]["adaptive"]["success"]
    strong = data["arms"]["strong_only"]["success"]
    print(f"Scored {data['trials']} trials. Adaptive {adaptive}, strong {strong}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    main(parser.parse_args().root.resolve())
