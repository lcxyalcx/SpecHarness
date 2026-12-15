"""Compare matched coding tasks from previously recorded SpecHarness sessions."""

import argparse
import json
import math
import sys
from itertools import accumulate
from pathlib import Path
from statistics import median
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import urlopen

ARMS = ("weak_only", "adaptive", "strong_only")
ARM_NAMES = {"weak_only": "仅小模型", "adaptive": "自适应", "strong_only": "仅大模型"}
OUTCOMES = {"success", "failed"}
PAIR_OUTCOMES = {
    ("success", "failed"): "arm_only_success",
    ("failed", "success"): "strong_only_success",
    ("success", "success"): "both_success",
    ("failed", "failed"): "both_failed",
}
FORCED = {"explicit weak route", "explicit strong route", "explicit review route"}
LAB_TARGETS = {
    "task_success_rate": 0.86,
    "mean_elapsed_reduction_rate": 0.27,
    "cost_per_success_reduction_rate": 0.751,
}


def _identifier(value):
    return isinstance(value, str) and bool(value.strip()) and all(ord(c) >= 32 for c in value)


def parse_cases(manifest):
    """Validate case identities before making any network requests."""
    cases = manifest.get("cases") if isinstance(manifest, dict) else None
    if not isinstance(cases, list) or not cases:
        raise ValueError("清单需要非空的 cases 数组。")
    seen_cases, seen_sessions = set(), set()
    for case in cases:
        if not isinstance(case, dict) or not _identifier(case.get("id")):
            raise ValueError("每个 case 必须提供有效的 id。")
        if case["id"] in seen_cases:
            raise ValueError(f"重复 case ID：{case['id']}")
        seen_cases.add(case["id"])
        for arm in ARMS:
            sid = case.get(arm)
            if sid is None or sid == "":
                continue
            if not _identifier(sid):
                raise ValueError(f"{case['id']} 的 {arm} session ID 无效。")
            if sid in seen_sessions:
                raise ValueError(f"重复使用 session：{sid}")
            seen_sessions.add(sid)
    return cases


def get_session(base_url, scope, sid):
    url = f"{base_url.rstrip('/')}/api/sessions/{quote(sid, safe='')}?scope={scope}"
    try:
        with urlopen(url, timeout=20) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def _policy_issue(arm, steps):
    """Detect mislabeled baselines, including auto traces that happen to use just one tier."""
    role = {"weak_only": "weak", "strong_only": "strong"}.get(arm)
    if not steps:
        return "没有可核验策略的步骤。"
    for step in steps:
        if not isinstance(step, dict):
            return "步骤记录格式无效。"
        route, reason = step.get("route"), step.get("reason")
        index = step.get("index", "?")
        calls = step.get("calls", [])
        if not isinstance(calls, list) or not all(isinstance(call, dict) for call in calls):
            return f"步骤 {index} 的调用记录格式无效。"
        if (
            not calls
            or any(call.get("role") not in ("weak", "strong") for call in calls)
            or route not in ("weak", "strong", "review")
        ):
            return f"步骤 {index} 缺少完整的路由或调用记录。"
        if role and (route != role or any(c.get("role") != role for c in calls)):
            return f"步骤 {index} 的路由或调用包含非 {role} 模型。"
        requested = step.get("requested_route")
        if requested is not None:
            expected = role or "auto"
            if requested != expected:
                return f"步骤 {index} 记录的请求策略是 {requested}，本组要求 {expected}。"
            continue
        if step.get("status") == "failed" or not reason:
            return f"步骤 {index} 缺少可核验的请求策略和路由理由。"
        if role and reason != f"explicit {role} route":
            return f"步骤 {index} 未记录显式 {role} 基线。"
        if arm == "adaptive" and reason in FORCED:
            return f"步骤 {index} 显式强制路由，无法作为自适应组。"
    return None


def _cost(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def _ratio(a, b):
    return a / b if b else None


def _reduction(value, baseline):
    if value is None or not baseline:
        return None
    return (baseline - value) / baseline


def _measure(sid, arm, detail):
    if not sid or detail is None:
        return {
            "session_id": sid or None,
            "issue": "清单未填 session。" if not sid else "找不到 session。",
        }
    if not isinstance(detail, dict) or detail.get("id") != sid:
        raise ValueError(f"接口返回的 session ID 与 {sid} 不一致。")
    steps, status = detail.get("steps"), detail.get("status")
    if not isinstance(steps, list) or status not in OUTCOMES | {"open"}:
        raise ValueError(f"session {sid} 的步骤或结果格式无效。")
    issue = _policy_issue(arm, steps)
    if issue:
        return {"session_id": sid, "status": status, "issue": issue}
    costs = [step["cost_usd"] for step in steps if _cost(step.get("cost_usd"))]
    elapsed = detail.get("elapsed_ms")
    accepted = reviewed = unknown = 0
    for step in steps:
        if step.get("status") == "failed":
            continue
        n, k = step.get("reviewed_segments"), step.get("accepted_segments")
        if type(n) is int and type(k) is int and 0 <= k <= n:
            accepted += k
            reviewed += n
        else:
            unknown += 1
    return {
        "session_id": sid,
        "status": status,
        "steps": len(steps),
        "accepted_segments": accepted,
        "reviewed_segments": reviewed,
        "unknown_review_steps": unknown,
        "priced_steps": len(costs),
        "known_cost_usd": math.fsum(costs) if costs else None,
        "elapsed_ms": elapsed if _cost(elapsed) and elapsed > 0 else None,
    }


def _summary(rows):
    valid = [row for row in rows if "issue" not in row]
    closed = [row for row in valid if row["status"] in OUTCOMES]
    successes = sum(row["status"] == "success" for row in closed)
    steps = sum(row["steps"] for row in valid)
    priced = sum(row["priced_steps"] for row in valid)
    costs = math.fsum(row["known_cost_usd"] for row in valid if row["known_cost_usd"] is not None)
    reviewed = sum(row["reviewed_segments"] for row in valid)
    accepted = sum(row["accepted_segments"] for row in valid)
    unknown = sum(row["unknown_review_steps"] for row in valid)
    return {
        "manifest_tasks": len(rows),
        "valid_tasks": len(valid),
        "excluded_tasks": len(rows) - len(valid),
        "open_tasks": len(valid) - len(closed),
        "labeled_tasks": len(closed),
        "successful_tasks": successes,
        "task_success_rate": _ratio(successes, len(closed)),
        "accepted_segments": accepted if not unknown else None,
        "reviewed_segments": reviewed if not unknown else None,
        "unknown_review_steps": unknown,
        "acceptance_rate": _ratio(accepted, reviewed) if not unknown else None,
        "steps": steps,
        "priced_steps": priced,
        "unpriced_steps": steps - priced,
        "price_coverage": _ratio(priced, steps),
        "known_cost_usd": costs if priced else None,
        "avg_priced_step_cost_usd": _ratio(costs, priced),
    }


def _paired_outcomes(pairs, case_count):
    by_outcome = {outcome: [] for outcome in PAIR_OUTCOMES.values()}
    for case_id, row, strong in pairs:
        by_outcome[PAIR_OUTCOMES[row["status"], strong["status"]]].append(case_id)
    counts = {outcome: len(ids) for outcome, ids in by_outcome.items()}
    wins = counts["arm_only_success"]
    losses = counts["strong_only_success"]
    both = counts["both_success"]
    return {
        "success_case_ids": [case_id for case_id, _, _ in pairs],
        "success_pairs": len(pairs),
        "arm_success_rate": _ratio(wins + both, len(pairs)),
        "strong_success_rate": _ratio(losses + both, len(pairs)),
        "success_rate_delta": _ratio(wins - losses, len(pairs)),
        "success_rate_preserved": wins >= losses if len(pairs) == case_count else None,
        "outcome_counts": counts,
        "outcome_case_ids": by_outcome,
    }


def _pricing_coverage(rows):
    def coverage(entries):
        steps = sum(row["steps"] for row in entries)
        priced = sum(row["priced_steps"] for row in entries)
        complete = sum(row["steps"] == row["priced_steps"] for row in entries)
        return {
            "tasks": len(entries),
            "fully_priced_tasks": complete,
            "steps": steps,
            "priced_steps": priced,
            "price_coverage": _ratio(priced, steps),
        }

    return {
        **coverage(rows),
        "failed": coverage([row for row in rows if row["status"] == "failed"]),
    }


def _priced_arm(rows):
    failed = [row["known_cost_usd"] for row in rows if row["status"] == "failed"]
    total = math.fsum(row["known_cost_usd"] for row in rows)
    failed_total = math.fsum(failed)
    steps = sum(row["steps"] for row in rows)
    successes = len(rows) - len(failed)
    return {
        "total": total,
        "average_step": _ratio(total, steps),
        "successes": successes,
        "per_success": _ratio(total, successes),
        "failure_cost": {
            "failed_trials": len(failed),
            "total_usd": failed_total if rows else None,
            "mean_per_failed_trial_usd": _ratio(failed_total, len(failed)),
            "share_of_total_cost": _ratio(failed_total, total),
        },
    }


def _paired_cost(pairs):
    priced = [
        (case_id, row, strong)
        for case_id, row, strong in pairs
        if row["steps"] == row["priced_steps"] and strong["steps"] == strong["priced_steps"]
    ]
    arm = _priced_arm([row for _, row, _ in priced])
    strong = _priced_arm([row for _, _, row in priced])
    savings = strong["total"] - arm["total"]
    return {
        "cost_case_ids": [case_id for case_id, _, _ in priced],
        "cost_pairs": len(priced),
        "arm_cost_successes": arm["successes"],
        "strong_cost_successes": strong["successes"],
        "arm_cost_per_success_usd": arm["per_success"],
        "strong_cost_per_success_usd": strong["per_success"],
        "cost_per_success_reduction_rate": _reduction(arm["per_success"], strong["per_success"]),
        "arm_total_cost_usd": arm["total"] if priced else None,
        "strong_total_cost_usd": strong["total"] if priced else None,
        "cost_savings_usd": savings if priced else None,
        "cost_savings_rate": _ratio(savings, strong["total"]),
        "avg_step_cost_delta_usd": arm["average_step"] - strong["average_step"] if priced else None,
        "pricing_coverage": {
            "complete_pair_rate": _ratio(len(priced), len(pairs)),
            "arm": _pricing_coverage([row for _, row, _ in pairs]),
            "strong": _pricing_coverage([row for _, _, row in pairs]),
        },
        "failure_cost": {"arm": arm["failure_cost"], "strong": strong["failure_cost"]},
    }


def _elapsed_means(timed):
    arm = _ratio(math.fsum(value for _, value, _ in timed), len(timed))
    strong = _ratio(math.fsum(value for _, _, value in timed), len(timed))
    return {
        "elapsed_case_ids": [case_id for case_id, _, _ in timed],
        "elapsed_pairs": len(timed),
        "arm_mean_elapsed_ms": arm,
        "strong_mean_elapsed_ms": strong,
        "mean_elapsed_reduction_rate": _reduction(arm, strong),
        "speedup": _ratio(strong, arm),
    }


def _sums_without_each(values):
    # Add the sums on either side to preserve short times beside a dominant outlier.
    before = accumulate(values[:-1], initial=0)
    after = reversed(list(accumulate(reversed(values[1:]), initial=0)))
    return [left + right for left, right in zip(before, after, strict=True)]


def _elapsed_sensitivity(timed, times, baseline_times):
    if len(timed) < 2:
        return None
    # A tie on the longest member of a pair is resolved by the case ID.
    slowest = min(range(len(timed)), key=lambda i: (-max(timed[i][1:]), timed[i][0]))
    reductions = [
        _reduction(arm, strong)
        for arm, strong in zip(
            _sums_without_each(times), _sums_without_each(baseline_times), strict=True
        )
    ]
    return {
        "slowest_case_id": timed[slowest][0],
        "remaining_pairs": len(timed) - 1,
        "mean_elapsed_reduction_without_slowest_rate": reductions[slowest],
        "leave_one_out_min_reduction_rate": min(reductions),
        "leave_one_out_max_reduction_rate": max(reductions),
    }


def _paired_elapsed(pairs):
    timed = []
    both_success = []
    for case_id, row, strong in pairs:
        arm_time, strong_time = row["elapsed_ms"], strong["elapsed_ms"]
        if arm_time is not None and strong_time is not None:
            match = (case_id, arm_time, strong_time)
            timed.append(match)
            if row["status"] == strong["status"] == "success":
                both_success.append(match)
    times = [value for _, value, _ in timed]
    baseline_times = [value for _, _, value in timed]
    return {
        **_elapsed_means(timed),
        "arm_median_elapsed_ms": median(times) if timed else None,
        "strong_median_elapsed_ms": median(baseline_times) if timed else None,
        "median_paired_elapsed_reduction_rate": (
            median(_reduction(arm, strong) for _, arm, strong in timed) if timed else None
        ),
        "elapsed_both_success": _elapsed_means(both_success),
        "elapsed_sensitivity": _elapsed_sensitivity(timed, times, baseline_times),
    }


def _paired(cases, arm):
    pairs = []
    for case in cases:
        row, strong = case["arms"][arm], case["arms"]["strong_only"]
        if all("issue" not in entry and entry["status"] in OUTCOMES for entry in (row, strong)):
            pairs.append((case["id"], row, strong))
    return {
        **_paired_outcomes(pairs, len(cases)),
        **_paired_cost(pairs),
        **_paired_elapsed(pairs),
    }


def _lab_targets(adaptive, complete, scope):
    measured = {
        "task_success_rate": adaptive["arm_success_rate"],
        "mean_elapsed_reduction_rate": adaptive["mean_elapsed_reduction_rate"],
        "cost_per_success_reduction_rate": adaptive["cost_per_success_reduction_rate"],
    }
    checks = None
    status = "not_applicable" if scope != "live" else "incomplete"
    if scope == "live" and complete and all(value is not None for value in measured.values()):
        checks = {
            metric: measured[metric] >= target
            or math.isclose(measured[metric], target, rel_tol=1e-12)
            for metric, target in LAB_TARGETS.items()
        }
        status = "passed" if all(checks.values()) else "failed"
    return {
        "status": status,
        "target_source": "project_brief",
        "baseline": "strong_only",
        "targets": dict(LAB_TARGETS),
        "measured": measured,
        "checks": checks,
    }


def compare(manifest, fetch, scope="live"):
    """fetch(session_id) returns a detail object, or None for an unrecorded session."""
    cases = []
    for case in parse_cases(manifest):
        arms = {}
        for arm in ARMS:
            sid = case.get(arm)
            arms[arm] = _measure(sid, arm, fetch(sid) if sid else None)
        cases.append({"id": case["id"], "arms": arms})
    paired = {arm: _paired(cases, arm) for arm in ("weak_only", "adaptive")}
    adaptive = paired["adaptive"]
    arm_cost = adaptive["arm_cost_per_success_usd"]
    strong_cost = adaptive["strong_cost_per_success_usd"]
    complete = all(
        adaptive[key] == len(cases) for key in ("success_pairs", "cost_pairs", "elapsed_pairs")
    )
    goal_status, checks = "incomplete", None
    if complete and arm_cost is not None and strong_cost is not None:
        checks = {
            "success_rate_preserved": adaptive["success_rate_preserved"],
            "lower_cost_per_success": arm_cost < strong_cost,
            "faster_end_to_end": adaptive["speedup"] > 1,
        }
        goal_status = "passed" if all(checks.values()) else "failed"
    return {
        "scope": scope,
        "case_count": len(cases),
        "cases": cases,
        "groups": {arm: _summary([case["arms"][arm] for case in cases]) for arm in ARMS},
        "paired_vs_strong": paired,
        "adaptive_goal": {"status": goal_status, "checks": checks},
        "lab_targets": _lab_targets(adaptive, complete, scope),
    }


def _pct(value):
    return "—" if value is None else f"{value:.2%}"


def _usd(value):
    return "—" if value is None else f"${value:.6g}"


def _ms(value):
    return "—" if value is None else f"{value:.2f} ms"


def _render_paired(arm, p):
    delta = p["success_rate_delta"]
    points = "—" if delta is None else f"{delta * 100:+.2f} 个百分点"
    preserved = {True: "持平或提高", False: "下降", None: "待补齐结果"}[p["success_rate_preserved"]]
    speedup = "—" if p["speedup"] is None else f"{p['speedup']:.2f}×"
    counts = p["outcome_counts"]
    pricing = p["pricing_coverage"]
    failure = p["failure_cost"]
    succeeded = p["elapsed_both_success"]
    lines = [
        f"  {ARM_NAMES[arm]}　成功率差 {points}（{p['success_pairs']} 对已标任务），"
        f"全清单成功率 {preserved}",
        f"    仅本组成功 {counts['arm_only_success']}，"
        f"仅大模型成功 {counts['strong_only_success']}，"
        f"双方成功 {counts['both_success']}，双方失败 {counts['both_failed']}",
        f"    总费用节省 {_usd(p['cost_savings_usd'])} / {_pct(p['cost_savings_rate'])}，"
        f"步均费用差 {_usd(p['avg_step_cost_delta_usd'])}",
        f"    完整计价 {p['cost_pairs']}/{p['success_pairs']} 对已标任务，计价步骤 "
        f"{pricing['arm']['priced_steps']}/{pricing['arm']['steps']} / "
        f"{pricing['strong']['priced_steps']}/{pricing['strong']['steps']}（本组 / 仅大模型）",
        f"    每成功任务 API 费用 {_usd(p['arm_cost_per_success_usd'])} / "
        f"{_usd(p['strong_cost_per_success_usd'])}（本组 / 仅大模型），"
        f"降幅 {_pct(p['cost_per_success_reduction_rate'])}",
        f"    失败任务 API 总费 {_usd(failure['arm']['total_usd'])} / "
        f"{_usd(failure['strong']['total_usd'])}（本组 / 仅大模型），"
        f"完整计价配对中的失败任务 "
        f"{failure['arm']['failed_trials']}/{pricing['arm']['failed']['tasks']} / "
        f"{failure['strong']['failed_trials']}/{pricing['strong']['failed']['tasks']}",
        f"    平均端到端耗时 {_ms(p['arm_mean_elapsed_ms'])} / "
        f"{_ms(p['strong_mean_elapsed_ms'])}（本组 / 仅大模型），"
        f"降幅 {_pct(p['mean_elapsed_reduction_rate'])}，"
        f"加速比 {speedup}（{p['elapsed_pairs']} 对已计时任务）",
        f"    端到端耗时中位数 {_ms(p['arm_median_elapsed_ms'])} / "
        f"{_ms(p['strong_median_elapsed_ms'])}（本组 / 仅大模型），"
        f"逐对耗时降幅中位数 {_pct(p['median_paired_elapsed_reduction_rate'])}",
        f"    双方成功任务平均耗时降幅 {_pct(succeeded['mean_elapsed_reduction_rate'])}"
        f"（{succeeded['elapsed_pairs']}/{counts['both_success']} 对计时）",
    ]
    sensitivity = p["elapsed_sensitivity"]
    if sensitivity is None:
        lines.append("    耗时敏感性需要至少两对已计时任务")
    else:
        lines.append(
            f"    去掉最慢对 {sensitivity['slowest_case_id']} 后，平均端到端耗时降幅 "
            f"{_pct(sensitivity['mean_elapsed_reduction_without_slowest_rate'])}"
            f"（剩 {sensitivity['remaining_pairs']} 对），逐一剔除后的降幅区间 "
            f"{_pct(sensitivity['leave_one_out_min_reduction_rate'])} 至 "
            f"{_pct(sensitivity['leave_one_out_max_reduction_rate'])}"
        )
    return lines


def render(report):
    lines = [f"数据范围 {report['scope']}    配对清单 {report['case_count']} 项"]
    if report["scope"] == "demo":
        lines.append("离线演示数据。模型表现、费用和耗时仅用于演示评测流程。")
    for arm, g in report["groups"].items():
        review_counts = (
            f"{g['accepted_segments']}/{g['reviewed_segments']}"
            if not g["unknown_review_steps"]
            else f"{g['unknown_review_steps']} 步缺少验收计数"
        )
        lines.extend(
            [
                "",
                ARM_NAMES[arm],
                f"  有效任务 {g['valid_tasks']}/{g['manifest_tasks']}，"
                f"已标结果 {g['labeled_tasks']}，进行中 {g['open_tasks']}，"
                f"排除 {g['excluded_tasks']}",
                f"  任务成功率 {_pct(g['task_success_rate'])}"
                f"（{g['successful_tasks']}/{g['labeled_tasks']}）",
                f"  受审段接受率 {_pct(g['acceptance_rate'])}（{review_counts}）",
                f"  已计价步骤均价 {_usd(g['avg_priced_step_cost_usd'])}，"
                f"计价覆盖 {g['priced_steps']}/{g['steps']}，缺价 {g['unpriced_steps']} 步",
            ]
        )
    lines.extend(["", "与仅大模型的同任务配对比较"])
    for arm, p in report["paired_vs_strong"].items():
        lines.extend(_render_paired(arm, p))
    goal = report["adaptive_goal"]["status"]
    goal_text = {
        "incomplete": "需要完整的自适应与大模型配对结果、计价、计时，以及两组各至少一个成功任务。",
        "passed": "通过。成功率持平或提高，每成功任务费用降低，端到端耗时缩短。",
        "failed": "未通过。三项任务指标尚未同时达到目标。",
    }
    goal_label = "离线演示自适应目标评测" if report["scope"] == "demo" else "自适应目标评测"
    lines.extend(["", f"{goal_label} {goal_text[goal]}"])
    lab = report["lab_targets"]
    lab_status = {
        "not_applicable": "离线演示不参与真实模型目标判定",
        "incomplete": "需要完整配对结果、计价和计时，以及可计算的基线",
        "passed": "通过",
        "failed": "未通过",
    }
    lines.extend(
        [
            "",
            f"SpecAgent Lab 项目目标（基线为仅大模型）　{lab_status[lab['status']]}",
            *(
                f"  {label} {_pct(lab['measured'][metric])} / 目标 {_pct(lab['targets'][metric])}"
                for metric, label in (
                    ("task_success_rate", "任务成功率"),
                    ("mean_elapsed_reduction_rate", "平均端到端耗时降幅"),
                    ("cost_per_success_reduction_rate", "每成功任务 API 费用降幅"),
                )
            ),
        ]
    )
    issues = []
    for case in report["cases"]:
        for arm, row in case["arms"].items():
            message = row.get("issue") or (
                "任务尚未标记结果。" if row["status"] == "open" else None
            )
            if message:
                issues.append(
                    f"  {case['id']} / {ARM_NAMES[arm]} / {row['session_id'] or '—'}：{message}"
                )
    if issues:
        lines.extend(["", "缺失、未标结果或排除的记录", *issues])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:18765")
    parser.add_argument("--scope", choices=("live", "demo"), default="live")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--require-improvement", action="store_true")
    parser.add_argument(
        "--require-lab-targets",
        action="store_true",
        help="要求真实配对数据达到项目的三项量化目标。",
    )
    args = parser.parse_args(argv)
    try:
        base = urlsplit(args.base_url)
        if base.scheme not in {"http", "https"} or not base.netloc or base.query or base.fragment:
            raise ValueError("--base-url 应为 HTTP(S) 服务根地址。")
        manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        report = compare(
            manifest, lambda sid: get_session(args.base_url, args.scope, sid), args.scope
        )
        print(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
            if args.as_json
            else render(report)
        )
    except (ValueError, OSError, URLError) as exc:
        print(f"评测失败：{exc}", file=sys.stderr)
        return 2
    return int(
        (args.require_improvement and report["adaptive_goal"]["status"] != "passed")
        or (args.require_lab_targets and report["lab_targets"]["status"] != "passed")
    )


if __name__ == "__main__":
    sys.exit(main())
