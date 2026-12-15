"""Summarize previously recorded four-arm SpecHarness trials without model calls."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from .compare import (
    _cost,
    _paired_cost,
    _paired_elapsed,
    _paired_outcomes,
    _ratio,
    _summary,
)

ARMS = ("fixed_agent", "adaptive", "strong_only", "weak_only")
ARM_NAMES = {
    "fixed_agent": "子 Agent 固定选模",
    "adaptive": "自适应路由",
    "strong_only": "仅大模型",
    "weak_only": "仅小模型",
}
SCHEMA = "specharness.study-report.v1"
DIAGNOSES = {
    "passed": "成功",
    "missing_trial": "缺少试次记录",
    "budget_exhausted": "研究预算中止",
    "route_mismatch": "记录与组别路由不符",
    "invalid_reply": "回复格式无效",
    "answer_mismatch": "答案不匹配",
    "incomplete_evidence": "委派证据不完整",
    "call_limit": "单试次调用耗尽",
    "service_failure": "模型服务调用报错",
    "turn_error": "会话执行错误",
}
STOP_REASON_NAMES = {
    "budget_exhausted": "达到本次研究预算上限",
    "transport_error": "模型服务连接失败",
    "invalid_receipt": "模型服务返回的收据不可用",
}
VERDICTS = {
    "passed": "passed",
    "incorrect_answer": "answer_mismatch",
    "missing_delegate_evidence": "incomplete_evidence",
    "call_limit": "call_limit",
    "turn_error": "turn_error",
    "budget_exhausted": "budget_exhausted",
}


def _identifier(value):
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value) <= 256
        and all(ord(char) >= 32 for char in value)
    )


def _validate_manifest(manifest):
    if not isinstance(manifest, dict):
        raise ValueError("清单须为 JSON 对象。")
    rounds = manifest.get("rounds")
    arms = manifest.get("arms")
    cases = manifest.get("cases")
    if (
        not _identifier(manifest.get("suite"))
        or type(rounds) is not int
        or rounds < 1
        or not isinstance(arms, list)
        or len(arms) != len(ARMS)
        or not all(arm in arms for arm in ARMS)
        or not isinstance(cases, list)
        or not cases
    ):
        raise ValueError("清单须包含套件名称、正整数轮数、四个对照组和非空任务列表。")
    fixtures = {}
    for case in cases:
        if not isinstance(case, dict) or not all(
            _identifier(case.get(key)) for key in ("id", "category", "complexity")
        ):
            raise ValueError("任务须包含有效的 id、category 和 complexity。")
        if case["id"] in fixtures:
            raise ValueError(f"清单中的任务 ID 重复：{case['id']}")
        fixtures[case["id"]] = case
    return fixtures, rounds


def _index_rows(rows, fixtures, rounds):
    index = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("每条试次记录须为 JSON 对象。")
        fixture, arm, number = row.get("case_id"), row.get("arm"), row.get("round", 1)
        if (
            not _identifier(fixture)
            or fixture not in fixtures
            or arm not in ARMS
            or type(number) is not int
            or not 1 <= number <= rounds
        ):
            raise ValueError("试次记录中的任务、轮次或策略未在清单定义。")
        key = (fixture, number, arm)
        if key in index:
            raise ValueError(f"同题同轮同策略存在重复试次：{key}")
        case = fixtures[fixture]
        if row.get("category") != case["category"] or (
            row.get("scenario_complexity", case["complexity"]) != case["complexity"]
        ):
            raise ValueError(f"试次的任务分类或复杂度与清单不符：{key}")
        session = row.get("session_id")
        if session is not None and not _identifier(session):
            raise ValueError(f"试次的会话 ID 无效：{key}")
        index[key] = row
    return index


def _select_receipts(row):
    """Retain only receipt metadata used by the report."""
    steps = row.get("steps")
    if not isinstance(steps, list):
        raise ValueError("试次步骤须为数组。")
    evidence = []
    for step in steps:
        calls = step.get("calls") if isinstance(step, dict) else None
        if not isinstance(calls, list) or not all(isinstance(call, dict) for call in calls):
            raise ValueError("步骤缺少有效的调用收据数组。")
        if any(
            call.get("role") not in ("weak", "strong")
            or call.get("status") not in ("ok", "invalid", "error")
            or not _identifier(call.get("phase"))
            or (call.get("cost_usd") is not None and not _cost(call["cost_usd"]))
            for call in calls
        ):
            raise ValueError("调用收据缺少有效的模型档位、状态、阶段或费用。")
        evidence.append(
            {
                **{
                    key: step.get(key)
                    for key in (
                        "index",
                        "worker",
                        "delegate_id",
                        "delegate_complexity",
                        "route",
                        "requested_route",
                        "status",
                        "duration_ms",
                    )
                },
                "calls": [
                    {
                        key: call.get(key)
                        for key in (
                            "role",
                            "phase",
                            "attempt",
                            "status",
                            "input_tokens",
                            "output_tokens",
                            "cost_usd",
                        )
                    }
                    for call in calls
                ],
            }
        )
    return evidence


def _expected_route(arm, step):
    if arm == "weak_only":
        return "weak"
    if arm == "strong_only":
        return "strong"
    if arm == "fixed_agent" and step["worker"] == "delegate":
        complexity = step["delegate_complexity"]
        return (
            {"routine": "weak", "critical": "strong"}.get(complexity)
            if isinstance(complexity, str)
            else None
        )
    return "auto"


def _policy_matches(arm, steps):
    complexities = {}
    for step in steps:
        expected = _expected_route(arm, step)
        if (
            expected is None
            or step["worker"] not in ("parent", "delegate")
            or step["requested_route"] != expected
            or step["route"] not in ("weak", "strong", "review")
        ):
            return False
        if expected != "auto" and (
            step["route"] != expected or any(call["role"] != expected for call in step["calls"])
        ):
            return False
        child, complexity = step["delegate_id"], step["delegate_complexity"]
        if step["worker"] == "parent":
            if child is not None or complexity is not None:
                return False
        elif (
            type(child) is not int
            or child < 1
            or complexity not in ("routine", "critical")
            or complexities.setdefault(child, complexity) != complexity
        ):
            return False
    return True


def _generated(step):
    return step["status"] == "completed" and any(
        call["status"] == "ok" and call["phase"] in ("draft", "direct", "fallback")
        for call in step["calls"]
    )


def _evidence_issue(row, steps):
    verdict = row["verdict"]
    exact, valid, delegate = (
        row.get(key) for key in ("exact_answer", "answer_valid", "delegate_evidence")
    )
    if not all(type(flag) is bool for flag in (exact, valid, delegate)):
        return "答案与委派证据标记须为布尔值。"
    if (
        (exact and not valid)
        or (verdict == "passed" and not (exact and delegate))
        or (verdict == "incorrect_answer" and (exact or not delegate))
        or (verdict == "missing_delegate_evidence" and delegate)
    ):
        return "试次判定与答案或委派证据标记不一致。"
    if (valid or delegate) and any(
        type(step["index"]) is not int or step["index"] != index
        for index, step in enumerate(steps, start=1)
    ):
        return "答案或委派证据声明对应的步骤序号重复或不完整。"
    if (valid or delegate) and not (
        steps
        and steps[0]["worker"] == steps[-1]["worker"] == "parent"
        and _generated(steps[0])
        and _generated(steps[-1])
    ):
        return "答案或委派证据声明缺少主 Agent 的生成调用收据。"
    if delegate:
        complexity = row.get("delegate_complexity")
        calls_by_child = Counter(
            step["delegate_id"]
            for step in steps
            if step["worker"] == "delegate"
            and step["delegate_complexity"] == complexity
            and _generated(step)
        )
        # At least one child step must read a file and a later one return the evidence.
        if not any(count >= 2 for count in calls_by_child.values()):
            return "委派证据声明缺少同一子 Agent 的完整生成调用收据。"
    return None


def _diagnosis(row, steps):
    verdict = row["verdict"]
    diagnosis = VERDICTS[verdict]
    if verdict == "turn_error":
        failed = [step for step in steps if step["status"] == "failed" and step["calls"]]
        tail = failed[-1]["calls"][-1]["status"] if failed else None
        diagnosis = {"error": "service_failure", "invalid": "invalid_reply"}.get(tail, diagnosis)
    if (
        verdict in ("incorrect_answer", "missing_delegate_evidence")
        and row.get("answer_valid") is False
    ):
        diagnosis = "invalid_reply"
    return diagnosis


def _measure(row, arm):
    if row is None:
        return {"diagnosis": "missing_trial", "issue": DIAGNOSES["missing_trial"]}, None
    verdict, status = row.get("verdict"), row.get("status")
    if not isinstance(verdict, str) or verdict not in VERDICTS:
        raise ValueError(f"未知试次判定：{verdict}")
    if verdict != "budget_exhausted" and status != ("success" if verdict == "passed" else "failed"):
        raise ValueError("试次状态与评判结果不符。")
    steps = _select_receipts(row)
    actual_calls = [call for step in steps for call in step["calls"]]
    attempts = row.get("provider_attempts")
    if type(attempts) is not int or attempts < 0:
        raise ValueError("试次的调用次数须为非负整数。")
    priced = sum(
        bool(step["calls"]) and all(_cost(call["cost_usd"]) for call in step["calls"])
        for step in steps
    )
    cost = row.get("cost_usd")
    elapsed = row.get("elapsed_ms")
    complete_cost = (
        bool(steps) and attempts == len(actual_calls) and priced == len(steps) and _cost(cost)
    )
    priced_calls = [call["cost_usd"] for call in actual_calls if _cost(call["cost_usd"])]
    known_cost = math.fsum(priced_calls) if priced_calls else None
    if complete_cost and not math.isclose(cost, known_cost):
        raise ValueError("试次的估算总费用与调用收据不符。")
    diagnosis = _diagnosis(row, steps)
    entry = {
        "session_id": row.get("session_id"),
        "status": status,
        "verdict": verdict,
        "diagnosis": diagnosis,
        "exact_answer": row.get("exact_answer") is True,
        "answer_valid": row.get("answer_valid") if type(row.get("answer_valid")) is bool else None,
        "delegate_evidence": row.get("delegate_evidence") is True,
        "provider_attempts": attempts,
        "steps": len(steps),
        "priced_steps": priced,
        "pricing_complete": complete_cost,
        "known_cost_usd": known_cost,
        "elapsed_ms": elapsed if _cost(elapsed) and elapsed > 0 else None,
        "accepted_segments": 0,
        "reviewed_segments": 0,
        "unknown_review_steps": len(steps),
    }
    if verdict == "budget_exhausted":
        entry["issue"] = DIAGNOSES[diagnosis]
    elif not _policy_matches(arm, steps):
        entry.update(diagnosis="route_mismatch", issue=DIAGNOSES["route_mismatch"])
    elif issue := _evidence_issue(row, steps):
        entry.update(diagnosis="incomplete_evidence", issue=issue)
    return entry, {"steps": steps}


def _coverage(rows):
    steps = sum(row["steps"] for row in rows)
    priced = sum(row["priced_steps"] for row in rows)
    return {
        "tasks": len(rows),
        "fully_priced_tasks": sum(row["pricing_complete"] for row in rows),
        "steps": steps,
        "priced_steps": priced,
        "price_coverage": _ratio(priced, steps),
    }


def _paired(cases, arm, baseline):
    pairs = []
    for case in cases:
        left, right = case["arms"][arm], case["arms"][baseline]
        if "issue" not in left and "issue" not in right:
            pairs.append((case["id"], left, right))
    priced = [
        (identifier, left, right)
        for identifier, left, right in pairs
        if left["pricing_complete"] and right["pricing_complete"]
    ]
    cost = _paired_cost(priced)
    cost["pricing_coverage"]["complete_pair_rate"] = _ratio(len(priced), len(pairs))
    for index, side in enumerate(("arm", "strong"), 1):
        rows = [pair[index] for pair in pairs]
        cost["pricing_coverage"][side] = {
            **_coverage(rows),
            "failed": _coverage([row for row in rows if row["status"] == "failed"]),
        }
    result = {
        **_paired_outcomes(pairs, len(cases)),
        **cost,
        **_paired_elapsed(pairs),
        "baseline": baseline,
    }
    # Compare reports and existing viewers use the original names for strong-only.
    if baseline == "strong_only":
        return result
    for key in tuple(result):
        if key.startswith("strong_"):
            result[key.replace("strong_", "baseline_", 1)] = result.pop(key)
    for key in ("failure_cost", "pricing_coverage", "elapsed_both_success"):
        values = result[key]
        for field in tuple(values):
            if field == "strong" or field.startswith("strong_"):
                values[field.replace("strong", "baseline", 1)] = values.pop(field)
    for key in ("outcome_counts", "outcome_case_ids"):
        result[key]["baseline_only_success"] = result[key].pop("strong_only_success")
    return result


def _groups(cases):
    result = {}
    for arm in ARMS:
        rows = [case["arms"][arm] for case in cases]
        result[arm] = {
            **_summary(rows),
            "diagnoses": dict(Counter(row["diagnosis"] for row in rows)),
            "recorded_tasks": sum(row["diagnosis"] != "missing_trial" for row in rows),
            "fully_priced_tasks": sum(row.get("pricing_complete", False) for row in rows),
        }
    return result


def _routes(cases, trajectories):
    counts = Counter()
    for case in cases:
        for arm, trial in trajectories[case["id"]].items():
            if "issue" in case["arms"][arm]:
                continue
            for step in trial["steps"]:
                counts[(arm, step["worker"], step["requested_route"], step["route"])] += 1
    return [
        {"arm": arm, "worker": worker, "requested": requested, "route": route, "steps": count}
        for (arm, worker, requested, route), count in sorted(counts.items())
    ]


def build_report(manifest, rows, *, source=None, scope=None):
    """Return a four-arm matched report with one slot per fixture and round."""
    fixtures, rounds = _validate_manifest(manifest)
    source = manifest.get("source", "recorded_study") if source is None else source
    scope = manifest.get("scope", "live") if scope is None else scope
    if scope not in ("demo", "live") or not _identifier(source):
        raise ValueError("报告须有有效的数据来源，范围须为 demo 或 live。")
    index = _index_rows(rows, fixtures, rounds)
    stop = manifest.get("stop_reason")
    stop = stop if _identifier(stop) else None
    models = manifest.get("models")
    models = {
        key: models[key]
        for key in ("weak", "strong")
        if isinstance(models, dict) and _identifier(models.get(key))
    }
    cases, trajectories, types = [], {}, defaultdict(list)
    for fixture, case in fixtures.items():
        for number in range(1, rounds + 1):
            identifier = f"{fixture}-r{number}" if rounds > 1 else fixture
            entries, traces = {}, {}
            for arm in ARMS:
                entries[arm], trace = _measure(index.get((fixture, number, arm)), arm)
                if trace is not None:
                    traces[arm] = trace
            match = {
                "id": identifier,
                "fixture_id": fixture,
                "round": number,
                "category": case["category"],
                "complexity": case["complexity"],
                "arms": entries,
            }
            cases.append(match)
            trajectories[identifier] = traces
            types[case["category"]].append(match)
    return {
        "schema": SCHEMA,
        "scope": scope,
        "source": source,
        "study": {
            "suite": manifest["suite"],
            "rounds": rounds,
            "fixtures": len(fixtures),
            "expected_trials": len(cases) * len(ARMS),
            "recorded_trials": len(index),
            "cost_basis": "standard_rates_before_cache_discount",
            "stop_reason": stop,
            "models": models,
        },
        "case_count": len(cases),
        "cases": cases,
        "groups": _groups(cases),
        "paired_vs_fixed": {
            arm: _paired(cases, arm, "fixed_agent") for arm in ARMS if arm != "fixed_agent"
        },
        "paired_vs_strong": {
            arm: _paired(cases, arm, "strong_only") for arm in ARMS if arm != "strong_only"
        },
        "categories": {
            category: {
                "case_count": len(matches),
                "groups": _groups(matches),
                "adaptive_vs_fixed": _paired(matches, "adaptive", "fixed_agent"),
            }
            for category, matches in types.items()
        },
        "route_breakdown": _routes(cases, trajectories),
        "trajectories": trajectories,
    }


def _cell(value):
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "&#124;")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _format(value, pattern):
    return format(value, pattern) if value is not None and math.isfinite(value) else "—"


def _metric_row(label, pair, size, baseline):
    rate = pair["success_rate_delta"]
    points = _format(rate * 100 if rate is not None else None, "+.1f")
    left = _format(pair["arm_cost_per_success_usd"], ".6g")
    right = _format(pair[baseline + "_cost_per_success_usd"], ".6g")
    elapsed = _format(pair["mean_elapsed_reduction_rate"], "+.1%")
    coverage = " / ".join(str(pair[f"{key}_pairs"]) for key in ("success", "cost", "elapsed"))
    return f"| {_cell(label)} | {points} | {left} / {right} | {elapsed} | {coverage}（共 {size}） |"


def render_markdown(report):
    """Render an auditable summary and retain case-by-arm diagnoses."""
    study = report["study"]
    source = _cell(report["source"])
    origin = "演示数据" if report["scope"] == "demo" else "已记录试次"
    stop = study["stop_reason"]
    model_note = "，".join(
        f"{role} {_cell(study['models'][role])}"
        for role in ("weak", "strong")
        if role in study["models"]
    )
    table_columns = (
        " | 成功率差（百分点） | 每成功一题费用（USD） | 平均耗时降幅 "
        "| 对数（结果 / 费用 / 耗时） |"
    )
    lines = [
        "# SpecHarness 同题配对评测",
        "",
        f"{_cell(study['suite'])} · {origin}（{source}） · {study['fixtures']} 道题 × "
        f"{study['rounds']} 轮 · 收录 {study['recorded_trials']}/"
        f"{study['expected_trials']} 个试次。",
        "",
        *([f"模型 {model_note}。", ""] if model_note else []),
        *([f"运行中止。{_cell(STOP_REASON_NAMES.get(stop, stop))}。", ""] if stop else []),
        "同题同轮且两组均有可用结项记录才计入成功率；费用和耗时分别要求配对完整。"
        "费用按标准单价估算，未计缓存折扣。每成功一题费用含已完整计价的失败试次开销。"
        "重复轮次共享题目，"
        "小样本差异用于诊断，不能推断一般性能。",
        "",
        "## 配对指标",
        "",
        "| 策略（左 / 右）" + table_columns,
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for key, baseline, field in (
        ("paired_vs_fixed", "fixed_agent", "baseline"),
        ("paired_vs_strong", "strong_only", "strong"),
    ):
        for arm, pair in report[key].items():
            if key == "paired_vs_strong" and arm == "fixed_agent":
                continue
            lines.append(
                _metric_row(
                    f"{ARM_NAMES[arm]} / {ARM_NAMES[baseline]}",
                    pair,
                    report["case_count"],
                    field,
                )
            )
    lines.extend(
        [
            "",
            "## 按任务类型对照",
            "",
            "自适应路由 / 子 Agent 固定选模。",
            "",
            "| 任务类型" + table_columns,
            "| --- | ---: | ---: | ---: | --- |",
        ]
    )
    for category, group in report["categories"].items():
        lines.append(
            _metric_row(category, group["adaptive_vs_fixed"], group["case_count"], "baseline")
        )
    lines.extend(
        [
            "",
            "## 步骤路由",
            "",
            "| 策略 | 执行者 | 请求路由 | 实际路由 | 步骤 |",
            "| --- | --- | --- | --- | ---: |",
        ]
    )
    for row in report["route_breakdown"]:
        lines.append(
            f"| {ARM_NAMES[row['arm']]} | {row['worker']} | {row['requested']} "
            f"| {row['route']} | {row['steps']} |"
        )
    lines.extend(
        [
            "",
            "## 逐题诊断",
            "",
            "| 任务 | 类型 | " + " | ".join(ARM_NAMES.values()) + " |",
            "| --- | --- | " + " | ".join("---" for _ in ARMS) + " |",
        ]
    )
    for case in report["cases"]:
        results = [DIAGNOSES[case["arms"][arm]["diagnosis"]] for arm in ARMS]
        lines.append("| " + " | ".join(map(_cell, [case["id"], case["category"], *results])) + " |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("rows", type=Path, help="逐行 JSON 试次记录")
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--markdown-output", type=Path)
    parser.add_argument("--source", help="覆盖清单中的数据来源")
    parser.add_argument("--scope", choices=["live", "demo"], help="覆盖清单中的数据范围")
    args = parser.parse_args(argv)
    if {p.resolve() for p in (args.manifest, args.rows)} & {
        p.resolve() for p in (args.json_output, args.markdown_output) if p
    } or (
        args.json_output
        and args.markdown_output
        and args.json_output.resolve() == args.markdown_output.resolve()
    ):
        parser.error("输入文件和输出文件须使用不同路径。")
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        with args.rows.open(encoding="utf-8-sig") as stream:
            report = build_report(
                manifest,
                (json.loads(line) for line in stream if line.strip()),
                source=args.source,
                scope=args.scope,
            )
        result = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        if args.json_output:
            args.json_output.write_text(result + "\n", encoding="utf-8")
        else:
            print(result)
        if args.markdown_output:
            args.markdown_output.write_text(render_markdown(report), encoding="utf-8")
    except (OSError, ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
