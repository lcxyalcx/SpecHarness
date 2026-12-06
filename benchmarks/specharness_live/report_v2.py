"""Score offline studies from a JSON manifest, independently of experiment execution.

Usage: python report_v2.py MANIFEST [--output DIR]
Manifest paths are relative to the manifest. Example:
{"studies": [{"label": "v2", "phase": "formal", "directory": "trials-v2"}]}
Phases: historical, regression, screening, calibration, formal. Each has its own denominators.
"""

import argparse
import json
from collections import Counter, defaultdict, deque
from pathlib import Path

from report import (
    LABELS,
    PRICES,
    aggregate,
    cell,
    cost_summary,
    describe,
    paired,
    price,
    rate,
    reconcile_ledger,
    rows,
)

PHASES = {
    "formal": "正式",
    "supplement": "v2.1 补充复测",
    "regression": "原题回归",
    "screening": "预筛",
    "calibration": "校准",
    "historical": "历史对照",
}
REVIEW_PHASES = {"review", "verify", "strong_review"}


def priced_receipts(folder, plan):
    for role, configured in plan.get("usd_per_million", {}).items():
        expected = PRICES.get(role, {})
        prices = (
            configured.get("input"),
            configured.get("cached", configured.get("cached_input")),
            configured.get("output"),
        )
        if prices != (expected.get("input"), expected.get("cached_input"), expected.get("output")):
            raise ValueError(f"Unrecognized unit prices for {role} in {folder}")
    records = rows(folder / "ledger.jsonl")
    for record in records:
        role = record.get("role")
        model = (plan.get("models") or {}).get(role)
        tier = record.get("service_tier")
        # A missing receipt or pricing-coverage mismatch is never treated as free.
        if (
            not record.get("id")
            or (model and record.get("model") != model)
            or tier not in (None, "default")
        ):
            record["cached_tokens"] = None
    return reconcile_ledger(records)


def category_cost(attempts):
    if not attempts:
        return {"attempts": 0, "priced": 0, "known_usd": 0.0, "cost_usd": 0.0}
    measured = [
        receipt for _, receipt in attempts if receipt is not None and price(receipt) is not None
    ]
    known = sum(price(receipt)[0] for receipt in measured) / 1e9
    return {
        "attempts": len(attempts),
        "priced": len(measured),
        "known_usd": known,
        "cost_usd": known if len(measured) == len(attempts) else None,
    }


def client_evidence(folder, row):
    native = None
    unchanged = 0
    trace = folder / "trials" / row["case"] / row["arm"] / "opencode.stdout"
    if trace.is_file():
        with trace.open(encoding="utf-8", errors="replace") as log:
            for line in log:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict):
                    continue
                native = native or event.get("sessionID")
                if event.get("type") in {"error", "retry"}:
                    message = (event.get("error") or {}).get("message", "")
                    unchanged += "tool repair includes an unchanged argument" in message
    return native, unchanged if trace.is_file() else None


def inspect_calls(run, receipts):
    queues = defaultdict(deque)
    for receipt in receipts:
        queues[receipt.get("step"), receipt.get("role")].append(receipt)
    reviews, takeovers = [], []
    steps_with_review = without_verdict = 0
    accepted = reviewed = 0
    invalid = failed = unknown = 0
    invalid_reasons = Counter()
    diagnostic = Counter()
    takeover_steps = set()
    for step in (run.get("detail") or {}).get("steps", []):
        step_reviews = []
        for trace in step.get("calls") or []:
            role, phase = trace.get("role"), trace.get("phase")
            queue = queues[step.get("index"), role]
            receipt = queue.popleft() if queue else None
            if role == "strong" and phase in REVIEW_PHASES:
                reviews.append((trace, receipt))
                step_reviews.append(trace)
                invalid += trace.get("status") == "invalid"
                if trace.get("status") == "invalid":
                    invalid_reasons[trace.get("invalid_reason") or "unknown"] += 1
                failed += trace.get("status") == "error"
                unknown += trace.get("status") not in {"invalid", "error", "ok"}
            if run["arm"] == "adaptive" and role == "strong" and phase == "direct":
                reason = trace.get("route_reason") or trace.get("reason")
                if not reason and step.get("status") == "completed":
                    reason = step.get("reason")
                takeovers.append((reason or "unknown", receipt))
                takeover_steps.add(step["index"])
        if not step_reviews:
            continue
        steps_with_review += 1
        values = [
            step.get(k) for k in ("reviewed_segments", "accepted_segments", "repaired_segments")
        ]
        valid = (
            step.get("status") == "completed"
            and any(t.get("status") == "ok" for t in step_reviews)
            and all(type(n) is int and n >= 0 for n in values)
            and values[0] > 0
            and values[1] + values[2] == values[0]
        )
        if valid:
            reviewed += values[0]
            accepted += values[1]
            diagnostic["valid_steps"] += 1
            noop = step.get("noop_segments")
            ignored = step.get("ignored_unchanged_arguments")
            if (
                type(noop) is int
                and type(ignored) is int
                and 0 <= noop <= values[1]
                and ignored >= noop
            ):
                diagnostic["measured_steps"] += 1
                diagnostic["whole_noop_segments"] += noop
                diagnostic["ignored_keys"] += ignored
                diagnostic["mixed_repair_segments"] += sum(
                    s.get("status") == "repaired"
                    and (s.get("ignored_unchanged_arguments") or 0) > 0
                    for s in step.get("segments") or []
                )
        else:
            without_verdict += 1
    return {
        "review": reviews,
        "takeover": takeovers,
        "takeover_steps": len(takeover_steps),
        "review_steps": steps_with_review,
        "review_steps_without_verdict": without_verdict,
        "invalid_review_calls": invalid,
        "errored_review_calls": failed,
        "unknown_review_calls": unknown,
        "valid_reviewed": reviewed,
        "valid_accepted": accepted,
        "noop": diagnostic,
        "invalid_reasons": invalid_reasons,
        "unattributed_ledger_calls": sum(map(len, queues.values())),
    }


def arm_metrics(arm, runs, inspections, cases):
    m = aggregate(arm, runs, cases)
    selected = [inspections[r["session_id"]] for r in runs if r["arm"] == arm]
    for key in (
        "takeover_steps",
        "review_steps",
        "review_steps_without_verdict",
        "invalid_review_calls",
        "errored_review_calls",
        "unknown_review_calls",
        "valid_reviewed",
        "valid_accepted",
        "unattributed_ledger_calls",
    ):
        m[key] = sum(i[key] for i in selected)
    m["valid_acceptance_rate"] = rate(m["valid_accepted"], m["valid_reviewed"])
    noop = sum((i["noop"] for i in selected), Counter())
    m["noop_covered_steps"] = noop["measured_steps"]
    m["valid_review_steps"] = noop["valid_steps"]
    coverage = noop["valid_steps"] > 0 and noop["valid_steps"] == noop["measured_steps"]
    for k in ("whole_noop_segments", "ignored_keys", "mixed_repair_segments"):
        m[k] = noop[k] if coverage else None
    m["accepted_without_noop"] = (
        m["valid_accepted"] - noop["whole_noop_segments"] if coverage else None
    )
    m["deliberate_acceptance_all_valid"] = rate(m["accepted_without_noop"], m["valid_reviewed"])
    m["acceptance_excluding_whole_noops"] = rate(
        m["accepted_without_noop"], m["valid_reviewed"] - noop["whole_noop_segments"]
    )
    m["invalid_reasons"] = dict(sum((i["invalid_reasons"] for i in selected), Counter()))
    m["review"] = category_cost([a for i in selected for a in i["review"]])
    takeovers = [a for i in selected for a in i["takeover"]]
    m["takeover"] = category_cost(takeovers)
    by_reason = defaultdict(list)
    for attempt in takeovers:
        by_reason[attempt[0]].append(attempt)
    m["takeover_reasons"] = {
        reason: category_cost(attempts) for reason, attempts in by_reason.items()
    }
    m["known_avg_step_cost_usd"] = rate(m["known_cost_usd"], m["steps"])
    m["known_usd_without_cache_discount"] = (
        m["known_cost_usd"] + m["cache_discount_usd_on_priced_calls"]
    )
    return m


def load_study(folder):
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8-sig"))
    cases, arms = plan["cases"], plan["arms"]
    if len(set(cases)) != len(cases) or len(set(arms)) != len(arms):
        raise ValueError(f"Duplicate case or arm in {folder / 'plan.json'}")
    records = {}
    for row in rows(folder / "runs.jsonl"):
        sid = row["session_id"]
        if sid in records and (row["case"], row["arm"]) != (
            records[sid]["case"],
            records[sid]["arm"],
        ):
            raise ValueError(f"Conflicting run labels for {sid} in {folder}")
        records[sid] = row
    ledger, duplicates, conflicts = priced_receipts(folder, plan)
    all_receipts = [c for calls in ledger.values() for c in calls]
    transport_retries = rows(folder / "connect-retries.jsonl")
    throttles = rows(folder / "throttles.jsonl")
    runs, inspections, outside = [], {}, []
    for sid, row in records.items():
        if row["case"] not in cases or row["arm"] not in arms:
            outside.append(sid)
            continue
        receipts = ledger.pop(sid, [])
        result = describe(row, receipts)
        result["native_session"], result["unchanged_error_events"] = client_evidence(folder, row)
        result.update(
            {
                k: row.get(k)
                for k in ("hidden_passed", "hidden_run", "regression_passed", "regression_run")
            }
        )
        runs.append(result)
        detail = inspections[sid] = inspect_calls(row, receipts)
        result["takeover_reasons"] = dict(Counter(reason for reason, _ in detail["takeover"]))
        result["takeover"] = category_cost(detail["takeover"])
        result["review"] = category_cost(detail["review"])
        result["invalid_review_calls"] = detail["invalid_review_calls"]
        result["noop_telemetry"] = detail["noop"]
        result["invalid_reasons"] = detail["invalid_reasons"]
    cells = Counter((r["case"], r["arm"]) for r in runs)
    expected = [(c, a) for c in cases for a in arms]
    missing = [pair for pair in expected if not cells[pair]]
    repeated = [pair for pair, count in cells.items() if count > 1]
    runs.sort(key=lambda r: (cases.index(r["case"]), arms.index(r["arm"]), r["session_id"]))
    orphan = cost_summary([c for calls in ledger.values() for c in calls])
    all_arms = {arm: arm_metrics(arm, runs, inspections, cases) for arm in arms}
    for arm, m in all_arms.items():
        sessions = {r["session_id"] for r in runs if r["arm"] == arm}
        m["connect_retries"] = sum(r.get("session_id") in sessions for r in transport_retries)
        m["throttle_retries"] = sum(r.get("session_id") in sessions for r in throttles)
        errors = [r for r in all_receipts if r.get("session_id") in sessions and r.get("error")]
        m["upstream_429"] = sum(r["error"] == "HTTP 429" for r in errors)
        m["connection_failures"] = sum(
            r["error"] in {"ConnectError", "ConnectTimeout"} for r in errors
        )
        m["other_upstream_errors"] = len(errors) - m["upstream_429"] - m["connection_failures"]
        recorded = [r["unchanged_error_events"] for r in runs if r["arm"] == arm]
        m["unchanged_error_events"] = None if None in recorded else sum(recorded)
    return {
        "plan": plan,
        "status": "running" if missing else "finished",
        "budget": cost_summary(all_receipts, sum(r["missing_receipts"] for r in runs)),
        "by_arm": all_arms,
        "_receipt_ids": {c["id"] for c in all_receipts if c.get("id")},
        "runs": runs,
        "paired": [
            paired(runs, cases, a)
            for a in ("weak_only", "strong_only")
            if "adaptive" in arms and a in arms
        ],
        "audit": {
            "connect_retries": len(transport_retries),
            "throttle_retries": len(throttles),
            "reported_network_errors": dict(
                Counter(c["error"] for c in all_receipts if c.get("error"))
            ),
            "missing_case_arms": missing,
            "repeated_case_arms": repeated,
            "unmatched_ledger_sessions": sorted(ledger),
            "unmatched_receipts": orphan,
            "out_of_plan_runs": outside,
            "duplicate_receipts": duplicates,
            "conflicting_receipts": conflicts,
        },
    }


def number(value, digits=6):
    return "—" if value is None else f"{value:.{digits}f}"


def fraction(a, b):
    return f"{a}/{b} ({a / b:.1%})" if b and a is not None else "—"


def money(cost):
    if cost["cost_usd"] is None:
        return f"已知 {number(cost['known_usd'])}"
    return number(cost["cost_usd"])


def task_table(study):
    arms = study["plan"]["arms"]
    results = defaultdict(list)
    labels = {"passed": "通过", "failed": "失败", "ungraded": "待判定", "not_dispatched": "未派工"}
    for run in study["runs"]:
        outcome = labels[run["status"]]
        if run["hidden_run"] is not None and run["regression_run"] is not None:
            outcome += (
                f"（{run['hidden_passed']}/{run['hidden_run']}，"
                f"{run['regression_passed']}/{run['regression_run']}）"
            )
        results[run["case"], run["arm"]].append(outcome)
    table = [
        "",
        "正式逐题结果的括号内依次为隐藏验收与选定回归的通过数 / 执行数。",
        "",
        "| 任务 | " + " | ".join(cell(LABELS.get(a, a)) for a in arms) + " |",
        "|---|" + "---|" * len(arms),
    ]
    for case in study["plan"]["cases"]:
        outcomes = ["、".join(results[case, arm]) or "尚无结果" for arm in arms]
        table.append("| " + " | ".join([cell(case), *outcomes]) + " |")
    return table


def budget(studies, overheads):
    figures = [s["budget"] for s in studies if "budget" in s]
    priced = sum(f["priced_calls"] for f in figures)
    attempts = sum(f["ledger_calls"] + f["missing_receipts"] for f in figures)
    known = sum(f["known_cost_usd"] for f in figures)
    complete = all(s["status"] == "finished" for s in studies)
    overhead = sum(o["cost_usd"] for o in overheads)
    return {
        "priced": priced,
        "attempts": attempts,
        "known_usd": known,
        "overhead_usd": overhead,
        "known_total_with_overhead_usd": known + overhead,
        "full_total_with_overhead_usd": known + overhead
        if priced == attempts and complete
        else None,
        "finished": complete,
        "cost_usd": known if priced == attempts and complete else None,
        "cache_discount": sum(f["cache_discount_usd_on_priced_calls"] for f in figures),
    }


def markdown(studies, budgets):
    lines = [
        "# v2 编码任务评测",
        "",
        "各批次单独计分，任务通过要求 CLI 正常结束且隐藏测试通过；仓库任务还要求选定回归通过。"
        "任务通过率的分母是该组已派工且有明确判定的运行。",
        "",
    ]
    for phase, phase_label in PHASES.items():
        selected = [s for s in studies if s["phase"] == phase]
        if not selected:
            continue
        lines += [f"## {phase_label}", ""]
        for study in selected:
            if study["status"] == "pending":
                lines += [f"### {cell(study['label'])}", "", "尚无运行计划或账本。", ""]
                continue
            lines += [
                f"### {cell(study['label'])}",
                "",
                "| 组别 | 通过 / 已判定 | 已派工题 / 计划 | 步数 | 完整费用 | 已知小计 | "
                "完整步均 / 已知步均 | 已计价 / 尝试 | 缓存折扣 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
            for arm, m in study["by_arm"].items():
                attempted = m["ledger_calls"] + m["missing_receipts"]
                label = cell(LABELS.get(arm, arm))
                lines.append(
                    f"| {label} | {fraction(m['passed'], m['graded_runs'])} | "
                    f"{m['attempted_cases']}/{m['planned_cases']} | {m['steps']} "
                    f"| {number(m['cost_usd'])} "
                    f"| {number(m['known_cost_usd'])} | {number(m['avg_step_cost_usd'])} / "
                    f"{number(m['known_avg_step_cost_usd'])} | {m['priced_calls']}/{attempted} "
                    f"| {number(m['cache_discount_usd_on_priced_calls'])} |"
                )
            lines += [
                "",
                "| 组别 | 原样接受 / 有效受审段 | 强审调用 | 无效裁决调用 | "
                "调用错误 | 无有效裁决步 / 实际强审步 | 审核费 | 接手步 / 接手调用 | 接手费 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
            for arm, m in study["by_arm"].items():
                label = cell(LABELS.get(arm, arm))
                accepted = fraction(m["valid_accepted"], m["valid_reviewed"])
                lines.append(
                    f"| {label} | {accepted} | {m['review']['attempts']} "
                    f"| {m['invalid_review_calls']} | {m['errored_review_calls']} "
                    f"| {m['review_steps_without_verdict']}/{m['review_steps']} "
                    f"| {money(m['review'])} | {m['takeover_steps']}/{m['takeover']['attempts']} "
                    f"| {money(m['takeover'])} |"
                )
            for arm, m in study["by_arm"].items():
                if m["takeover_reasons"]:
                    details = [
                        f"{cell(r)}（{v['attempts']} 次，{money(v)} 美元）"
                        for r, v in m["takeover_reasons"].items()
                    ]
                    lines += [
                        "",
                        f"{cell(LABELS.get(arm, arm))}的接手原因包括 " + "、".join(details) + "。",
                    ]
                if arm == "adaptive" and m["review"]["attempts"]:

                    def show(value):
                        return "未记录" if value is None else str(value)

                    excluded = (
                        m["valid_reviewed"] - m["whole_noop_segments"]
                        if m["whole_noop_segments"] is not None
                        else None
                    )
                    lines += [
                        "",
                        f"整段仅回显原值 {show(m['whole_noop_segments'])} 段，剔除的原值参数 "
                        f"{show(m['ignored_keys'])} 个；同时含原值与有效修改的修复 "
                        f"{show(m['mixed_repair_segments'])} 段。"
                        f"无修改提案的原样接受 / 全部有效受审段为 "
                        f"{fraction(m['accepted_without_noop'], m['valid_reviewed'])}，"
                        f"去掉整段回显后为 {fraction(m['accepted_without_noop'], excluded)}。"
                        f"客户端原值参数错误或重试通知 {show(m['unchanged_error_events'])} 条。",
                    ]
                    if m["invalid_reasons"]:
                        breakdown = "、".join(
                            f"{cell(r)}（{c} 次）" for r, c in m["invalid_reasons"].items()
                        )
                        lines += ["", "无效强审调用的原因记录为 " + breakdown + "。"]
            service_errors = [
                f"{LABELS.get(a, a)}（连接失败 {m['connection_failures']}，"
                f"上游 HTTP 429 {m['upstream_429']}，其他上游错误 {m['other_upstream_errors']}）"
                for a, m in study["by_arm"].items()
                if m["error_receipts"]
            ]
            if service_errors:
                lines += ["", "未成功完成的上游调用包括 " + "、".join(service_errors) + "。"]
            if study.get("controls_from"):
                lines += [
                    "",
                    f"单模型对照复用 {cell(study['controls_from'])} 的原始结果。"
                    "本节仅统计追加协同试次及其费用。",
                ]
            if phase == "formal":
                lines.extend(task_table(study))
            audit = study["audit"]
            lines += [
                "",
                f"未写回结果的计划组合 {len(audit['missing_case_arms'])} 个，"
                f"多次运行的组合 {len(audit['repeated_case_arms'])} 个，"
                f"未归入上述步骤的会话收据 {audit['unmatched_receipts']['ledger_calls']} 笔。"
                f"连接建立重试 {audit['connect_retries']} 次，"
                f"限流重试 {audit['throttle_retries']} 次。",
                "",
            ]
    lines += [
        "## 各轮费用",
        "",
        "按清单列出的轮次加总账本。预筛、校准、原题回归和正式调用均计入相应轮次；尚未写回结果的"
        "会话收据也计入已知支出。",
        "",
        "| 轮次 | 实验已计价 / 尝试 | 已知实验费 | 非计分预检 | 已知合计 | 完整合计 | 缓存折扣 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for cohort, b in budgets.items():
        lines.append(
            f"| {cell(cohort)} | {b['priced']}/{b['attempts']} | {number(b['known_usd'])} "
            f"| {number(b['overhead_usd'])} | {number(b['known_total_with_overhead_usd'])} "
            f"| {number(b['full_total_with_overhead_usd'])} | {number(b['cache_discount'])} |"
        )
    lines += [
        "",
        "## 分母与费用",
        "",
        "审核调用按强模型实际的 review/verify 阶段计数。一份无效裁决算一次，因此一次成功重试仍会"
        "保留前一次无效。调用错误单列。段接受率仅汇总有有效裁决的审核步。强模型接手指协同组直接"
        "执行该步，仅计该直接调用的收据。历史失败步若未保存原因，标作 unknown。",
        "",
        "凡最终没有有效改动的受审段，均计入表中原样接受。单独列出的整段回显表示强审曾提出"
        "修改，但所有值与原值相同；修订版将其作为已接受段。混合回显编辑仍按真实修复计数。"
        "旧版客户端的错误通知只证明检测到原值参数，无法区分整段回显与部分回显，也不等价于调用数。",
        "",
        "费用单位为美元，按上游收据的未缓存输入、缓存输入和输出分别计价。已知步均为该组"
        "可计价调用小计除以全部步骤，缺收据时完整费用与完整步均显示为「—」。预筛和校准"
        "只用于选题与调参，各自保留分母。每题成绩、配对比较和缓存用量见同目录 JSON。",
        "",
    ]
    return "\n".join(lines)


def generate(manifest, output):
    config = json.loads(manifest.read_text(encoding="utf-8-sig"))
    studies, directories = [], set()
    seen_receipts, seen_native_sessions = set(), set()
    for entry in config["studies"]:
        phase = entry["phase"]
        if phase not in PHASES:
            raise ValueError(f"Unsupported phase: {phase}")
        folder = (manifest.parent / entry["directory"]).resolve()
        if folder in directories:
            raise ValueError(f"Directory counted twice: {folder}")
        directories.add(folder)
        if entry.get("planned") and not (folder / "plan.json").exists():
            result = {"status": "pending"}
        else:
            result = load_study(folder)
            receipt_ids = result.pop("_receipt_ids")
            native_sessions = {r["native_session"] for r in result["runs"] if r["native_session"]}
            if seen_receipts & receipt_ids or seen_native_sessions & native_sessions:
                raise ValueError(
                    f"Reused provider receipt or OpenCode session across studies: {folder}"
                )
            seen_receipts.update(receipt_ids)
            seen_native_sessions.update(native_sessions)
            recorded_phase = result["plan"].get("phase")
            if recorded_phase and recorded_phase != entry.get("recorded_phase", phase):
                raise ValueError(
                    f"Manifest phase {phase} differs from recorded {recorded_phase} in {folder}"
                )
        studies.append(
            {
                "label": entry["label"],
                "phase": phase,
                "directory": str(folder),
                "cohort": entry.get("cohort", "v1" if phase == "historical" else "v2"),
                "controls_from": entry.get("controls_from"),
                **result,
            }
        )
    if not studies:
        raise ValueError("The manifest contains no studies")
    by_path = {Path(s["directory"]): s for s in studies}
    for study in studies:
        if not study["controls_from"] or study["status"] == "pending":
            continue
        control = by_path[(manifest.parent / study["controls_from"]).resolve()]
        if control["status"] == "pending":
            continue
        if (
            study["plan"]["arms"] != ["adaptive"]
            or study["plan"]["cases"] != control["plan"]["cases"]
            or not {"weak_only", "strong_only"}.issubset(control["plan"]["arms"])
        ):
            raise ValueError(f"Unmatched controls: {study['directory']}")
        pool = study["runs"] + [
            r for r in control["runs"] if r["arm"] in {"weak_only", "strong_only"}
        ]
        study["paired_reused_controls"] = [
            paired(pool, study["plan"]["cases"], a) for a in ("weak_only", "strong_only")
        ]
    groups = defaultdict(list)
    for study in studies:
        groups[study["cohort"]].append(study)
    overheads = []
    for entry in config.get("overheads", []):
        raw = json.loads((manifest.parent / entry["receipt"]).read_text(encoding="utf-8-sig"))
        if entry["cohort"] not in groups or not raw.get("id") or raw["id"] in seen_receipts:
            raise ValueError(f"Unexpected or duplicate overhead receipt: {entry['receipt']}")
        seen_receipts.add(raw["id"])
        usage = raw["usage"]
        call = {
            "role": entry["role"],
            "prompt_tokens": usage["prompt_tokens"],
            "completion_tokens": usage["completion_tokens"],
            "cached_tokens": usage["prompt_tokens_details"]["cached_tokens"],
        }
        amount = price(call)
        if not amount:
            raise ValueError(f"Incomplete overhead usage: {entry['receipt']}")
        overheads.append({**entry, **call, "model": raw["model"], "cost_usd": amount[0] / 1e9})
    budgets = {
        key: budget(value, [o for o in overheads if o["cohort"] == key])
        for key, value in groups.items()
    }
    budgets["合计"] = budget(studies, overheads)
    output.mkdir(parents=True, exist_ok=True)
    (output / "report-v2.json").write_text(
        json.dumps(
            {"studies": studies, "budgets": budgets, "overheads": overheads},
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    (output / "report-v2.md").write_text(markdown(studies, budgets), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    generate(args.manifest.resolve(), args.output or args.manifest.resolve().parent)
