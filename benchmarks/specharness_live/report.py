"""Reconcile live runs with upstream token receipts. Run with an experiment directory."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

PRICES = {
    "weak": {"input": 0.4, "cached_input": 0.1, "output": 1.6},
    "strong": {"input": 2.0, "cached_input": 0.5, "output": 8.0},
}
# Integer nanodollars per token, so aggregating small calls loses no precision.
NANODOLLARS = {
    role: tuple(round(prices[k] * 1000) for k in ("input", "cached_input", "output"))
    for role, prices in PRICES.items()
}
ARMS = ("weak_only", "adaptive", "strong_only")
LABELS = {"weak_only": "全程轻模型", "adaptive": "自适应协同", "strong_only": "全程强模型"}


def rows(path):
    if not path.exists():
        return []
    records = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.strip():
            try:
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError("expected an object")
            except ValueError as exc:
                raise ValueError(f"{path.name}, line {line_no}: {exc}") from exc
            records.append(value)
    return records


def count(value):
    return value if type(value) is int and value >= 0 else None


def rate(numerator, denominator):
    return numerator / denominator if numerator is not None and denominator else None


def exactly(values):
    values = list(values)
    return None if None in values else sum(values)


def price(call):
    role = call.get("role")
    pt, ct, ot = (
        count(call.get(k)) for k in ("prompt_tokens", "cached_tokens", "completion_tokens")
    )
    if role not in NANODOLLARS or None in (pt, ct, ot) or ct > pt:
        return None
    uncached, cached, output = NANODOLLARS[role]
    return (pt - ct) * uncached + ct * cached + ot * output, ct * (uncached - cached)


def cost_summary(receipts, gaps=0):
    priced = [(call, price(call)) for call in receipts]
    metered = [(call, amount) for call, amount in priced if amount is not None]
    known = sum(amount for _, (amount, _) in metered) / 1e9
    unknown = len(receipts) - len(metered) + gaps
    return {
        "ledger_calls": len(receipts),
        "priced_calls": len(metered),
        "unpriced_calls": unknown,
        "missing_receipts": gaps,
        "error_receipts": sum(bool(call.get("error")) for call in receipts),
        "calls_by_role": dict(Counter(call.get("role", "unknown") for call in receipts)),
        "models": sorted({str(c["model"]) for c in receipts if c.get("model")}),
        "priced_prompt_tokens": sum(c["prompt_tokens"] for c, _ in metered),
        "priced_cached_tokens": sum(c["cached_tokens"] for c, _ in metered),
        "priced_completion_tokens": sum(c["completion_tokens"] for c, _ in metered),
        "cache_discount_usd_on_priced_calls": sum(s for _, (_, s) in metered) / 1e9,
        "known_cost_usd": known,
        "cost_usd": None if unknown or not receipts else known,
    }


def reconcile_ledger(records):
    groups = defaultdict(list)
    seen = {}
    duplicates = conflicts = 0
    for record in records:
        sid = record.get("session_id")
        if not isinstance(sid, str) or not sid:
            raise ValueError("ledger entry has no session_id")
        ident = record.get("id")
        if ident:
            key = (sid, record.get("role"), ident)
            previous = seen.get(key)
            if previous is not None:
                fields = ("prompt_tokens", "cached_tokens", "completion_tokens", "step", "model")
                if any(previous.get(k) != record.get(k) for k in fields):
                    # Attribution for one provider response is ambiguous. Do not charge it twice.
                    previous["cached_tokens"] = None
                    conflicts += 1
                else:
                    duplicates += 1
                continue
            record = dict(record)
            seen[key] = record
        groups[sid].append(record)
    return groups, duplicates, conflicts


def describe(run, receipts):
    detail = run.get("detail") or {}
    steps = detail.get("steps") or []
    # An extra receipt for another step or role cannot cover a missing call.
    expected = Counter(
        (s.get("index"), call.get("role")) for s in steps for call in s.get("calls", []) or []
    )
    actual = Counter((r.get("step"), r.get("role")) for r in receipts)
    gaps = sum((expected - actual).values())
    invoked = bool(receipts or expected)
    reported = run.get("success")
    tested = count(run.get("tests_run"))
    passed = count(run.get("tests_passed"))
    success = reported if type(reported) is bool and invoked else None
    if success and (not tested or passed != tested):
        success = None  # A positive outcome needs an actual passing test suite.
    status = {True: "passed", False: "failed", None: "ungraded"}[success]
    if not invoked:
        status = "not_dispatched"
    elapsed = run.get("elapsed_s")
    valid_seconds = type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0
    review_phases = {"review", "verify", "strong_review"}
    review_steps = [
        s
        for s in steps
        if s.get("route") == "review"
        or any(c.get("phase") in review_phases for c in s.get("calls", []) or [])
    ]
    review_calls = [
        c for s in review_steps for c in s.get("calls", []) or [] if c.get("phase") in review_phases
    ]
    judged = [
        s
        for s in review_steps
        if s.get("status") == "completed"
        and count(s.get("reviewed_segments"))
        and count(s.get("accepted_segments")) is not None
        and count(s.get("repaired_segments")) is not None
        and s["accepted_segments"] + s["repaired_segments"] == s["reviewed_segments"]
    ]
    return {
        "case": run["case"],
        "arm": run["arm"],
        "session_id": run["session_id"],
        "status": status,
        "success": success,
        "exit_code": run.get("exit_code"),
        "stop_reason": run.get("stop_reason"),
        "tests_run": tested,
        "tests_passed": passed,
        "elapsed_s": elapsed if valid_seconds else None,
        "steps": len(steps) if "steps" in detail else None,
        "routes": dict(Counter(s.get("route", "unknown") for s in steps)),
        "calls_by_phase": dict(
            Counter(
                call.get("phase", "unknown") for s in steps for call in s.get("calls", []) or []
            )
        ),
        "review_attempt_steps": len(review_steps),
        "review_steps_without_verdict": len(review_steps) - len(judged),
        "review_attempt_calls": len(review_calls),
        "invalid_or_failed_review_calls": sum(
            c.get("status") in ("error", "invalid") for c in review_calls
        ),
        **{
            k: sum(s[k] for s in judged) if "steps" in detail else None
            for k in ("reviewed_segments", "accepted_segments", "repaired_segments")
        },
        **cost_summary(receipts, gaps),
    }


def aggregate(arm, runs, cases):
    selected = [r for r in runs if r["arm"] == arm]
    actual = [r for r in selected if r["status"] != "not_dispatched"]
    graded = [r for r in actual if r["success"] is not None]
    passed = sum(r["success"] for r in graded)
    costs = exactly(r["cost_usd"] for r in actual) if actual else None
    accepted = exactly(r["accepted_segments"] for r in actual)
    reviewed = exactly(r["reviewed_segments"] for r in actual)
    elapsed = [r["elapsed_s"] for r in actual if r["elapsed_s"] is not None]
    return {
        "planned_cases": len(cases),
        "attempted_cases": len({r["case"] for r in actual}),
        "unattempted_cases": [c for c in cases if all(r["case"] != c for r in actual)],
        "dispatched_runs": len(actual),
        "ungraded_runs": len(actual) - len(graded),
        "graded_runs": len(graded),
        "passed": passed,
        "failed": len(graded) - passed,
        "success_rate": rate(passed, len(graded)),
        "steps": exactly(r["steps"] for r in actual),
        "reviewed_segments": reviewed,
        "accepted_segments": accepted,
        "repaired_segments": exactly(r["repaired_segments"] for r in actual),
        "avg_elapsed_s": mean(elapsed) if elapsed else None,
        "timed_runs": len(elapsed),
        **{
            k: dict(sum((Counter(r[k]) for r in actual), Counter()))
            for k in ("routes", "calls_by_role", "calls_by_phase")
        },
        "models": sorted({m for r in actual for m in r["models"]}),
        "acceptance_rate": rate(accepted, reviewed),
        "cost_usd": costs,
        "avg_step_cost_usd": rate(costs, exactly(r["steps"] for r in actual)),
        "cost_per_pass_usd": rate(costs, passed),
        **{
            k: sum(r[k] for r in actual)
            for k in (
                "ledger_calls",
                "priced_calls",
                "missing_receipts",
                "unpriced_calls",
                "error_receipts",
                "known_cost_usd",
                "priced_prompt_tokens",
                "priced_cached_tokens",
                "priced_completion_tokens",
                "cache_discount_usd_on_priced_calls",
                "review_attempt_steps",
                "review_steps_without_verdict",
                "review_attempt_calls",
                "invalid_or_failed_review_calls",
            )
        },
    }


def paired(runs, cases, baseline):
    pairs = []
    for case in cases:
        groups = [
            [r for r in runs if r["case"] == case and r["arm"] == arm]
            for arm in ("adaptive", baseline)
        ]
        # No trial identifier is specified in the file format. Never guess a pairing on reruns.
        if all(len(group) == 1 and group[0]["success"] is not None for group in groups):
            pairs.append((groups[0][0], groups[1][0]))
    priced = [(a, b) for a, b in pairs if a["cost_usd"] is not None and b["cost_usd"] is not None]
    baseline_total = sum(b["cost_usd"] for _, b in priced)
    adaptive_total = sum(a["cost_usd"] for a, _ in priced)
    return {
        "baseline": baseline,
        "graded_cases": [a["case"] for a, _ in pairs],
        "adaptive_passed": sum(a["success"] for a, _ in pairs),
        "baseline_passed": sum(b["success"] for _, b in pairs),
        "priced_cases": [a["case"] for a, _ in priced],
        "adaptive_cost_usd": adaptive_total if priced else None,
        "baseline_cost_usd": baseline_total if priced else None,
        "cost_reduction_fraction": rate(baseline_total - adaptive_total, baseline_total),
    }


def analyze(directory):
    plan_path = directory / "plan.json"
    plan = json.loads(plan_path.read_text("utf-8-sig")) if plan_path.exists() else {}
    ledger, duplicates, conflicts = reconcile_ledger(rows(directory / "ledger.jsonl"))
    finished = {}
    for row in rows(directory / "runs.jsonl"):
        sid = row.get("session_id")
        if not all(isinstance(row.get(k), str) and row[k] for k in ("case", "arm", "session_id")):
            raise ValueError("run has an invalid case, arm, or session_id")
        if sid in finished and (finished[sid]["case"], finished[sid]["arm"]) != (
            row["case"],
            row["arm"],
        ):
            raise ValueError(f"session {sid} belongs to conflicting cases or arms")
        finished[sid] = row  # A later snapshot of the same run supersedes the earlier one.
    cases = (
        list(plan["cases"]) if "cases" in plan else sorted({r["case"] for r in finished.values()})
    )
    arms = list(plan.get("arms", ARMS))
    runs = []
    outside = []
    for sid, run in finished.items():
        result = describe(run, ledger.pop(sid, []))
        (runs if run["case"] in cases and run["arm"] in arms else outside).append(result)
    runs.sort(key=lambda r: (cases.index(r["case"]), arms.index(r["arm"]), r["session_id"]))
    orphan = [call for calls in ledger.values() for call in calls]
    return {
        "planned": plan_path.exists(),
        "plan": plan,
        "cases": cases,
        "arms": arms,
        "prices_per_million_usd": PRICES,
        "runs": runs,
        "by_arm": {arm: aggregate(arm, runs, cases) for arm in arms},
        "paired": [
            paired(runs, cases, arm)
            for arm in ("weak_only", "strong_only")
            if "adaptive" in arms and arm in arms
        ],
        "audit": {
            "deduplicated_receipts": duplicates,
            "conflicting_receipts": conflicts,
            "unmatched_sessions": sorted(ledger),
            "unmatched_receipts": cost_summary(orphan),
            "out_of_plan_runs": outside,
            "rate_limited_retries": len(rows(directory / "throttles.jsonl")),
        },
    }


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ").replace("\r", "")[:180]


def money(value):
    return "—" if value is None else f"${value:.6f}"


def percent(value):
    return "—" if value is None else f"{value:.1%}"


def ratio(a, b):
    return "—" if a is None or not b else f"{a}/{b}"


def markdown(data):
    arms, runs = data["arms"], data["runs"]
    lines = ["# SpecHarness 编码任务实测", ""]
    plan = data["plan"]
    models = plan.get("models") or {}
    if models.get("weak") and models.get("strong"):
        lines += [
            f"轻模型 `{cell(models['weak'])}`，强模型 `{cell(models['strong'])}`。"
            "两组单模型对照均由 OpenCode 直接调用指定模型。",
            "",
        ]
    if "timeout_s" in plan and "max_gateway_steps" in plan:
        lines += [
            f"每个任务最多运行 {plan['timeout_s']} 秒、调用网关 {plan['max_gateway_steps']} 步。",
            "",
        ]
    lines += [
        "通过率以已发送模型请求且有明确判定的运行计数。分子是通过次数，分母同时包含通过与失败。"
        "通过要求 OpenCode 正常结束、隐藏测试及任务配置的原仓回归全部通过。"
        "步骤包含 OpenCode 发到网关的辅助模型请求。",
        "",
        "| 组别 | 已派工题数 / 计划 | 通过 / 已判定 | 待判定运行 | "
        "步数 | 接受 / 受审段 | 总费用 | 每步费用 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in arms:
        m = data["by_arm"][arm]
        lines.append(
            f"| {cell(LABELS.get(arm, arm))} | {m['attempted_cases']}/{m['planned_cases']} | "
            f"{ratio(m['passed'], m['graded_runs'])} | {m['ungraded_runs']} | "
            f"{m['steps'] if m['steps'] is not None else '—'} | "
            f"{ratio(m['accepted_segments'], m['reviewed_segments'])} | "
            f"{money(m['cost_usd'])} | {money(m['avg_step_cost_usd'])} |"
        )
    lines += [
        "",
        "## 审核裁决",
        "",
        "接受率仅在最终取得有效裁决的审核步中计算，分母是这些步骤的受审段数。"
        "无有效裁决的步骤保留在审核尝试及费用中。",
        "",
        "| 组别 | 无有效裁决步 / 审核尝试步 | 无效或出错的调用 / 审核调用 | "
        "已接受段 | 已修复段 | 条件接受率 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in arms:
        m = data["by_arm"][arm]
        lines.append(
            f"| {LABELS.get(arm, arm)} | "
            f"{m['review_steps_without_verdict']}/{m['review_attempt_steps']} "
            f"| {m['invalid_or_failed_review_calls']}/{m['review_attempt_calls']} "
            f"| {m['accepted_segments']} | {m['repaired_segments']} "
            f"| {percent(m['acceptance_rate'])} |"
        )
    affected = [
        f"{cell(r['case'])}／{LABELS.get(r['arm'], r['arm'])}"
        f"（{r['review_steps_without_verdict']} 步）"
        for r in runs
        if r["review_steps_without_verdict"]
    ]
    if affected:
        lines += ["", "无有效裁决的运行包括 " + "、".join(affected) + "。"]
    lines += [
        "",
        "## 逐题结果",
        "",
        "| 题目 | 组别 | 结果 | 测试通过 / 执行 | 步数 | 耗时（秒） | 费用 | 结束原因 |",
        "|---|---|---|---:|---:|---:|---:|---|",
    ]
    status = {
        "passed": "通过",
        "failed": "失败",
        "ungraded": "已派工，待判定",
        "not_dispatched": "未观测到模型调用",
    }
    for case in data["cases"]:
        for arm in arms:
            label = cell(LABELS.get(arm, arm))
            matches = [r for r in runs if r["case"] == case and r["arm"] == arm]
            if not matches:
                lines.append(f"| {cell(case)} | {label} | 未测 | — | — | — | — | 无完成记录 |")
            for r in matches:
                elapsed = "—" if r["elapsed_s"] is None else f"{r['elapsed_s']:.1f}"
                tests = ratio(r["tests_passed"], r["tests_run"])
                lines.append(
                    f"| {cell(case)} | {label} | {status[r['status']]} | {tests} | "
                    f"{r['steps'] if r['steps'] is not None else '—'} | {elapsed} | "
                    f"{money(r['cost_usd'])} | {cell(r['stop_reason'] or '—')} |"
                )
    lines += ["", "## 同题对照", ""]
    for p in data["paired"]:
        n, k = len(p["graded_cases"]), len(p["priced_cases"])
        baseline = LABELS[p["baseline"]]
        if not n:
            lines.append(f"- 协同与{baseline}暂无可配对的已判定题目。")
            continue
        text = (
            f"- 协同与{baseline}在同一批 {n} 道题上分别通过 {p['adaptive_passed']} 和 "
            f"{p['baseline_passed']} 道。"
        )
        if p["cost_reduction_fraction"] is not None:
            change = p["cost_reduction_fraction"]
            direction = "降低" if change >= 0 else "增加"
            text += (
                f"双方收据完整的 {k} 道题上，总费用分别为 {money(p['adaptive_cost_usd'])} "
                f"和 {money(p['baseline_cost_usd'])}，协同费用{direction} {abs(change):.1%}。"
            )
        else:
            text += "当前账本不足以计算相对费用变化。"
        lines.append(text)
    lines += [
        "",
        "同题对照保留两组中的失败运行。没有配对试次标识时，"
        "同一题同一组有多次运行的情形不参与配对。"
        "跨组结论仅涵盖表中共同完成测量的题目及此次模型、测试和停止条件。",
        "",
        "## 计价审计",
        "",
        "单位为美元。每百万 token 的未缓存输入、缓存输入、输出单价分别为轻模型 "
        "0.4 / 0.1 / 1.6，强模型 2 / 0.5 / 8。未缓存输入等于输入总数减去缓存命中数。"
        "按这些单价估算模型调用费用，基础设施费用未计入。",
        "",
        "| 组别 | 可计价 / 可见调用 | 缺收据 | 已知费用小计 | 命中 token / 已计价输入 | 缓存折扣 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in arms:
        m = data["by_arm"][arm]
        lines.append(
            f"| {LABELS.get(arm, arm)} | {m['priced_calls']}/{m['ledger_calls']} | "
            f"{m['missing_receipts']} | {money(m['known_cost_usd'])} | "
            f"{m['priced_cached_tokens']}/{m['priced_prompt_tokens']} | "
            f"{money(m['cache_discount_usd_on_priced_calls'])} |"
        )
    audit = data["audit"]
    lines += [
        "",
        "任何预期调用缺少可用收据、角色或用量时，相应运行及组别的完整费用显示为「—」。"
        "已知费用小计和缓存折扣只汇总可以完整计价的收据。"
        "验收分母是参与审查的段数，任务完成率以运行结果单独计算。",
        "",
        f"剔除重复收据 {audit['deduplicated_receipts']} 条，发现冲突收据 "
        f"{audit['conflicting_receipts']} 条。未匹配完成记录的收据有 "
        f"{audit['unmatched_receipts']['ledger_calls']} 条，已知费用 "
        f"{money(audit['unmatched_receipts']['known_cost_usd'])}。另有 "
        f"{len(audit['out_of_plan_runs'])} 条计划外记录未计入组间比较。"
        f"另记录限流重试 {audit['rate_limited_retries']} 次。",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("directory does not exist")
    data = analyze(args.directory)
    (args.directory / "metrics.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (args.directory / "report.md").write_text(markdown(data), encoding="utf-8")


if __name__ == "__main__":
    main()
