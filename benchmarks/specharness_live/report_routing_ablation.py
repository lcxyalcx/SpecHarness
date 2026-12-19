"""Recompute a matched off/local/llm report without calling any models."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

from report import count, rate, rows

ARMS = ("off", "local", "llm")
COMPLEX_TYPES = ("refactor", "migration", "design")
PAIRS = (("local", "off"), ("llm", "off"), ("llm", "local"))
SOURCES = {"off": (), "local": ("local",), "llm": ("llm", "fallback")}
REASONS = {
    "completed",
    "cli_timeout",
    "cli_error",
    "cli_incomplete",
    "tests_timeout",
    "tests_failed",
    "call_limit",
}


def _validate_plan(plan):
    if not isinstance(plan, dict) or plan.get("suite") != "task-routing-v1":
        raise ValueError("Expected a task-routing-v1 plan")
    if plan.get("source") not in ("live", "scripted") or plan.get("arms") != list(ARMS):
        raise ValueError("Unknown source or study arms")
    if "study_id" in plan and (
        not isinstance(plan["study_id"], str) or not plan["study_id"].strip()
    ):
        raise ValueError("Invalid study ID")
    if plan.get("unresolved_upper_usd") is not None:
        _number(plan["unresolved_upper_usd"])
    cases, types = plan.get("cases"), plan.get("task_types")
    if (
        not isinstance(cases, list)
        or not cases
        or not all(isinstance(c, str) and c.strip() for c in cases)
        or len(set(cases)) != len(cases)
        or not isinstance(types, dict)
        or set(types) != set(cases)
        or not all(isinstance(t, str) and t.strip() for t in types.values())
    ):
        raise ValueError("Expected distinct tasks with matching task types")
    rounds = count(plan.get("rounds"))
    if not rounds or count(plan.get("expected_trials")) != len(cases) * len(ARMS) * rounds:
        raise ValueError("Invalid round or trial count")


def _number(value):
    if type(value) not in (float, int) or value < 0 or not math.isfinite(value):
        raise ValueError("Expected a finite nonnegative measurement")
    return value


def _total(values):
    return None if None in values else math.fsum(values)


def _cost(record, parts):
    price = record.get("cost_usd")
    total = _total(parts)
    if price is None:
        return None
    _number(price)
    if total is None:
        return None
    if not math.isclose(price, total, abs_tol=1e-12):
        raise ValueError("Cost disagrees with the recorded calls")
    return price


def _reconcile(row, calls, receipts, prices, standard, cached):
    # Retries can add error entries to the ledger, but only the final receipt is charged.
    if (
        not calls
        or count(row.get("provider_attempts")) != len(calls)
        or len(calls) != len(receipts)
    ):
        raise ValueError("Provider attempts, calls and receipts disagree")

    def check_price(actual, expected):
        if not math.isclose(_number(actual), expected, rel_tol=0, abs_tol=1e-12):
            raise ValueError("Receipt price disagrees with usage or trial cost")

    totals, estimates = [], []
    for (step, call), receipt in zip(calls, receipts, strict=True):
        pt, ct, ot = (
            count(receipt.get(k)) for k in ("input_tokens", "cached_tokens", "output_tokens")
        )
        role = call["role"]
        if (
            any(receipt.get(k) != row[k] for k in ("study_id", "source", "arm"))
            or receipt.get("case_id") != row["case"]
            or count(receipt.get("round")) != row["round"]
            or not count(step)
            or count(receipt.get("step")) != step
            or receipt.get("role") != role
            or None in (pt, ct, ot)
            or ct > pt
            or count(call.get("input_tokens")) != pt
            or count(call.get("output_tokens")) != ot
        ):
            raise ValueError("Receipt identity or usage differs from the call trace")
        rates = prices.get(role, {})
        i, c, o = (_number(rates.get(k)) for k in ("input", "cached", "output"))
        totals.append((pt * i + ot * o) / 1e6)
        estimates.append(((pt - ct) * i + ct * c + ot * o) / 1e6)
        check_price(call.get("cost_usd"), totals[-1])
        check_price(receipt.get("standard_usd"), totals[-1])
        check_price(receipt.get("estimate_usd"), estimates[-1])
    check_price(standard, math.fsum(totals))
    check_price(cached, math.fsum(estimates))
    if cached > standard + 1e-12:
        raise ValueError("After-cache estimate exceeds standard cost")


def _trial(row, ledger, tariffs):
    success, reason = row.get("success"), row.get("stop_reason")
    tested, passed = count(row.get("tests_run")), count(row.get("tests_passed"))
    if (
        type(success) is not bool
        or not isinstance(reason, str)
        or reason not in REASONS
        or success != (reason == "completed")
        or tested is None
        or passed is None
        or passed > tested
        or (success and (not tested or tested != passed))
    ):
        raise ValueError("Invalid outcome or hidden test counts")
    detail = row.get("detail")
    steps = detail.get("steps") if isinstance(detail, dict) else None
    if not isinstance(steps, list) or not steps:
        raise ValueError("Missing trial trace")
    tagged = any(isinstance(s, dict) and "task_request" in s for s in steps)
    executor, assessments, classifiers, fallbacks, costs = None, [], [], [], []
    submitted = []
    for step in steps:
        calls = step.get("calls") if isinstance(step, dict) else None
        if not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls):
            raise ValueError("Invalid call trace")
        task_request = step.get("task_request", not tagged)
        if type(task_request) is not bool:
            raise ValueError("Invalid task request marker")
        assessment = step.get("task_assessment")
        source = None
        if assessment is not None:
            allowed = SOURCES[row["arm"]]
            if not isinstance(assessment, dict) or assessment.get("source") not in allowed:
                raise ValueError("Assessment disagrees with the study arm")
            source = assessment["source"]
            if assessment.get("initial_route") not in ("weak", "strong"):
                raise ValueError("Invalid initial route")
            assessments.append(assessment["initial_route"])
        classified = [c for c in calls if c.get("phase") == "classify"]
        if len(classified) != int(source in ("llm", "fallback")):
            raise ValueError("Classifier call count disagrees with the assessment")
        prices = []
        for call in calls:
            role, phase = call.get("role"), call.get("phase")
            if role not in ("weak", "strong") or not isinstance(phase, str) or not phase:
                raise ValueError("Invalid role or phase")
            price = call.get("cost_usd")
            prices.append(None if price is None else _number(price))
            if call.get("status") == "error" and price == 0:
                continue  # A local call limit can block an attempt before it reaches a model.
            submitted.append((step.get("index"), call))
            if phase == "classify":
                if role != "weak":
                    raise ValueError("The classifier must use the small model")
                classifiers.append(price)
                if source == "fallback":
                    fallbacks.append(price)
            elif task_request and executor is None:
                executor = role
        costs.append(_cost(step, prices) if calls else None)
    cached = row.get("provider_estimate_usd")
    standard = _cost(detail, costs)
    if ledger is not None:
        sid = f"{row['case']}--r{row['round']}--{row['arm']}"
        if row.get("session_id") != sid:
            raise ValueError("Session ID disagrees with task, round or arm")
        _reconcile(row, submitted, ledger[sid], tariffs, standard, cached)
    return {
        "success": success,
        "elapsed_s": _number(row.get("elapsed_s")),
        "standard_usd": standard,
        "after_cache_usd": None if cached is None else _number(cached),
        "executor": executor or "unknown",
        "assessment": assessments[0] if assessments else "skipped",
        "classifiers": classifiers,
        "fallbacks": fallbacks,
    }


def _summary(trials):
    n = len(trials)
    passes = sum(t["success"] for t in trials)
    elapsed = [t["elapsed_s"] for t in trials]
    result = {
        "trials": n,
        "successes": passes,
        "success_rate": rate(passes, n),
        "mean_elapsed_s": mean(elapsed) if n else None,
        "median_elapsed_s": median(elapsed) if n else None,
        "first_executor": dict(Counter(t["executor"] for t in trials)),
        "first_assessment": dict(Counter(t["assessment"] for t in trials)),
    }
    for key in ("standard", "after_cache"):
        values = [t[f"{key}_usd"] for t in trials]
        total = _total(values) if n else None
        result[f"{key}_priced_trials"] = n - values.count(None)
        result[f"{key}_usd"] = total
        result[f"{key}_usd_per_success"] = rate(total, passes)
    for key in ("classifier", "fallback"):
        costs = [cost for t in trials for cost in t[key + "s"]]
        result[f"{key}_calls"] = len(costs)
        result[f"{key}_usd"] = _total(costs) if n else None
    return result


def _summarize(matched):
    arms = {arm: _summary([group[arm] for group in matched]) for arm in ARMS}
    comparisons = {}
    for left, right in PAIRS:
        outcomes = Counter((g[left]["success"], g[right]["success"]) for g in matched)
        pair = {
            "left_only": outcomes[True, False],
            "right_only": outcomes[False, True],
            "both_passed": outcomes[True, True],
            "both_failed": outcomes[False, False],
        }
        for key in ("success_rate", "standard_usd_per_success", "mean_elapsed_s"):
            a, b = arms[left][key], arms[right][key]
            pair[f"delta_{key}"] = a - b if None not in (a, b) else None
        comparisons[f"{left}_vs_{right}"] = pair
    return {"arms": arms, "comparisons": comparisons}


def summarize(folder):
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8-sig"))
    _validate_plan(plan)
    ledger = None
    if "study_id" in plan:
        ledger = defaultdict(list)
        for receipt in rows(folder / "ledger.jsonl"):
            if "error" not in receipt:
                ledger[receipt.get("session_id")].append(receipt)
    index = {}
    for row in rows(folder / "runs.jsonl"):
        case, number, arm = row.get("case"), count(row.get("round")), row.get("arm")
        if (
            case not in plan["cases"]
            or not number
            or number > plan["rounds"]
            or arm not in ARMS
            or row.get("task_type") != plan["task_types"][case]
            or row.get("source") != plan["source"]
            or ("study_id" in plan and row.get("study_id") != plan["study_id"])
        ):
            raise ValueError("Trial does not match the plan")
        group = index.setdefault((case, number), {})
        if arm in group:
            raise ValueError(f"Duplicate trial for {case}, round {number}, arm {arm}")
        group[arm] = _trial(row, ledger, plan.get("usd_per_million", {}))

    matched, complex_tasks, incomplete, outcomes = [], [], [], []
    by_type = {kind: [] for kind in plan["task_types"].values()}
    for case in plan["cases"]:
        for number in range(1, plan["rounds"] + 1):
            group = index.get((case, number), {})
            missing = [arm for arm in ARMS if arm not in group]
            if missing:
                incomplete.append({"case": case, "round": number, "missing_arms": missing})
            else:
                matched.append(group)
                kind = plan["task_types"][case]
                by_type[kind].append(group)
                if kind in COMPLEX_TYPES:
                    complex_tasks.append(group)
                outcomes.append(
                    {
                        "case": case,
                        "round": number,
                        "arms": {
                            arm: {
                                k: group[arm][k]
                                for k in ("executor", "success", "standard_usd", "elapsed_s")
                            }
                            for arm in ARMS
                        },
                    }
                )
    return {
        "source": plan["source"],
        "study_id": plan.get("study_id"),
        "coverage": {
            "expected_trials": plan["expected_trials"],
            "recorded_trials": sum(map(len, index.values())),
            "planned_triplets": plan["expected_trials"] // len(ARMS),
            "complete_triplets": len(matched),
            "incomplete": incomplete,
            "stop_reason": plan.get("stop_reason"),
            "unresolved_upper_usd": plan.get("unresolved_upper_usd"),
        },
        **_summarize(matched),
        "complex_tasks": _summarize(complex_tasks),
        "outcomes": outcomes,
        "by_type": {kind: _summarize(groups) for kind, groups in by_type.items()},
    }


def _fmt(value, spec=".6f"):
    return "N/A" if value is None else format(value, spec)


def _markdown(report):
    cov = report["coverage"]
    lines = ["# Task routing ablation", ""]
    if report["source"] == "scripted":
        lines += [
            "> **SCRIPTED REHEARSAL.** Injected responses and simulated usage test the "
            "pipeline. These measurements cannot establish model quality, cost or speed.",
            "",
        ]
    lines += [
        f"Recorded {cov['recorded_trials']}/{cov['expected_trials']} trials. "
        f"Matched **{cov['complete_triplets']}/{cov['planned_triplets']}** task rounds "
        "across all three arms.",
        "",
    ]
    if cov["incomplete"]:
        lines += ["**Incomplete run.** Only complete triplets enter the tables.", ""]
        if cov["stop_reason"]:
            lines += [f"Run stopped with `{cov['stop_reason']}`.", ""]
    held = cov["unresolved_upper_usd"]
    if held is not None and (cov["incomplete"] or held):
        lines += [
            f"Unsettled reservations of up to {_fmt(held, '.7f')} USD are excluded from costs.",
            "",
        ]
    if not cov["complete_triplets"]:
        return "\n".join(lines) + "No matched results are available.\n"
    lines += [
        "## Outcomes",
        "",
        "Costs in USD include failed trials. Standard estimates use uncached prices. "
        "Time covers setup, agent execution and hidden tests. N/A marks incomplete prices, "
        "empty groups or undefined ratios.",
        "",
        "| Task type | Arm | Passed | Success | Standard | After cache | Standard/pass | "
        "After cache/pass | Mean s | Median s |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    cohorts = [("All", report)]
    if report["complex_tasks"]["arms"]["off"]["trials"]:
        cohorts.append(("Complex", report["complex_tasks"]))
    for kind, group in [*cohorts, *report["by_type"].items()]:
        for arm, a in group["arms"].items():
            lines.append(
                f"| {kind} | {arm} | {a['successes']}/{a['trials']} | "
                f"{_fmt(a['success_rate'], '.1%')} | {_fmt(a['standard_usd'])} | "
                f"{_fmt(a['after_cache_usd'])} | {_fmt(a['standard_usd_per_success'])} | "
                f"{_fmt(a['after_cache_usd_per_success'])} | {_fmt(a['mean_elapsed_s'], '.3f')} | "
                f"{_fmt(a['median_elapsed_s'], '.3f')} |"
            )
    lines += [
        "",
        "## Paired differences",
        "",
        "Deltas subtract the right arm from the left. Repeated rounds reuse the same tasks.",
        "",
        "| Tasks | Left / right | Left only | Right only | Both pass | Both fail | "
        "Δ success (pp) | Δ standard USD/pass | Δ mean s |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    control = report["by_type"].get("control")
    if control and control["arms"]["off"]["trials"]:
        cohorts.append(("Control", control))
    for kind, group in cohorts:
        for name, pair in group["comparisons"].items():
            lines.append(
                f"| {kind} | {name.replace('_vs_', ' / ')} | {pair['left_only']} | "
                f"{pair['right_only']} | {pair['both_passed']} | {pair['both_failed']} | "
                f"{100 * pair['delta_success_rate']:+.1f} | "
                f"{_fmt(pair['delta_standard_usd_per_success'], '+.6f')} | "
                f"{_fmt(pair['delta_mean_elapsed_s'], '+.3f')} |"
            )
    lines += [
        "",
        "## Opening model and classification",
        "",
        "Starts use the first execution call on a task request. Classifier spend covers all "
        "steps and is included in standard costs. Fallback spend counts classifier calls "
        "that led to local rules.",
        "",
        "| Arm | Small starts | Large starts | Unknown | Skipped assessment | "
        "Classifier calls | Classifier USD | Fallbacks | Fallback USD |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, a in report["arms"].items():
        starts = a["first_executor"]
        lines.append(
            f"| {arm} | {starts.get('weak', 0)} | {starts.get('strong', 0)} | "
            f"{starts.get('unknown', 0)} | {a['first_assessment'].get('skipped', 0)} | "
            f"{a['classifier_calls']} | {_fmt(a['classifier_usd'])} | "
            f"{a['fallback_calls']} | {_fmt(a['fallback_usd'])} |"
        )
    lines += [
        "",
        "## Opening executor and outcome by task",
        "",
        "| Task | Round | off | local | llm |",
        "|---|---:|---|---|---|",
    ]
    for outcome in report["outcomes"]:
        cells = [
            f"{a['executor']} / {'pass' if a['success'] else 'fail'}"
            for a in outcome["arms"].values()
        ]
        lines.append(f"| {outcome['case']} | {outcome['round']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_report(folder):
    report = summarize(folder)
    (folder / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    (folder / "report.md").write_text(_markdown(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    write_report(parser.parse_args().folder)
