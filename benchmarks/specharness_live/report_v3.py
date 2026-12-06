"""Audit and score three frozen, paired rounds using only local trial artifacts."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from report import ARMS, LABELS, rows
from report_v2 import client_evidence

RATES = {"gpt-4.1-mini-2025-04-14": (4, 1, 16), "gpt-4.1-2025-04-14": (20, 5, 80)}
KINDS = {"syntax", "import", "public"}


def quantize(call):
    """Tenths of a microdollar. prompt_tokens already includes all cache hits."""
    if (
        not call.get("id")
        or call.get("service_tier") != "default"
        or call.get("model") not in RATES
    ):
        return None
    p, c, o = (call.get(k) for k in ("prompt_tokens", "cached_tokens", "completion_tokens"))
    if not all(type(n) is int and n >= 0 for n in (p, c, o)) or c > p:
        return None
    regular, cached, output = RATES[call["model"]]
    return (p - c) * regular + c * cached + o * output, c * (regular - cached)


def checked(condition, description):
    if not condition:
        raise ValueError(description)


def gate(checks):
    if not checks:
        return None
    return {c["kind"] for c in checks if c["status"] == "passed"} >= KINDS


def count_xml(path):
    tests = ElementTree.parse(path).findall(".//testcase")
    classifications = Counter(
        next((k for k in ("error", "failure", "skipped") if t.find(k) is not None), "passed")
        for t in tests
    )
    return (
        len(tests) - classifications["skipped"],
        classifications["passed"],
        classifications["skipped"],
        {(t.get("classname"), t.get("name")) for t in tests},
    )


@lru_cache
def reference_nodes(path):
    return count_xml(path)[3]


def observed_nodes(trial, phase, row):
    report = trial / "external-tests" / phase / "result.xml"
    if report.is_file():
        return count_xml(report)
    # Importing a broken model submission can fail before the grader invokes pytest.
    trace = report.with_name("pytest.stderr")
    scored_empty = not row[phase + "_run"] and not row[phase + "_passed"]
    if not row["success"] and scored_empty and trace.is_file():
        diagnostic = trace.read_text(encoding="utf-8", errors="replace")
        project_source = str((trial / "project" / "src").resolve())
        if "Traceback (most recent call last):" in diagnostic and project_source in diagnostic:
            return 0, 0, 0, set()
    raise ValueError(f"Missing independent test evidence: {report}")


def read_round(folder, frozen, seen_ids, seen_sessions):
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    checked(plan["public_check_sha256"] == frozen, f"Public source plan mismatch: {folder}")
    tasks = rows(folder / "runs.jsonl")
    ledger = rows(folder / "ledger.jsonl")
    postchecks = rows(folder / "postchecks.jsonl")
    connects = Counter(r["session_id"] for r in rows(folder / "connect-retries.jsonl"))
    throttles = Counter(r["session_id"] for r in rows(folder / "throttles.jsonl"))
    expected = {(c, a) for c in plan["cases"] for a in plan["arms"]}
    checked(
        len(tasks) == len(expected) and {(r["case"], r["arm"]) for r in tasks} == expected,
        f"Trials incomplete or duplicated: {folder}",
    )
    accounts, checks = defaultdict(list), defaultdict(list)
    for call in ledger:
        if call.get("id"):
            checked(call["id"] not in seen_ids, "Duplicate provider receipt across steps/rounds")
            seen_ids.add(call["id"])
        accounts[call["session_id"], call["step"]].append(call)
    for event in postchecks:
        checks[event["session_id"]].append(event)
    results = []
    for row in tasks:
        case, arm, sid = row["case"], row["arm"], row["session_id"]
        info = Counter()
        info.update(
            runs=1,
            success=int(row["success"]),
            original_success=int(row["original_criterion_passed"]),
            public_terminal_pass=int(row["public_passed"]),
        )
        checked(row["success"] == (row["original_criterion_passed"] and row["public_passed"]), sid)
        info["connect_retries"] = connects[sid]
        info["throttle_retries"] = throttles[sid]
        trial = folder / "trials" / case / arm
        authoritative = trial / "public-specification" / "visible.py"
        checked(
            hashlib.sha256(authoritative.read_bytes()).hexdigest() == frozen[case],
            sid + " public file changed",
        )
        shown = trial / "project" / "tests" / "test_specharness_visible.py"
        info["displayed_public_modified"] = int(
            not shown.is_file() or shown.read_bytes() != authoritative.read_bytes()
        )
        native, _ = client_evidence(folder, row)
        checked(native and native not in seen_sessions, sid + " missing/duplicated native session")
        seen_sessions.add(native)
        for phase in ("hidden", "regression"):
            report = trial / "external-tests" / phase / "result.xml"
            n, p, skipped, actual_nodes = observed_nodes(trial, phase, row)
            info[phase + "_missing_xml_after_import_failure"] = int(not report.is_file())
            checked((n, p) == (row[phase + "_run"], row[phase + "_passed"]), sid + " XML mismatch")
            reference = (
                folder.parent.parent
                / "repo-fixtures-middle-v1"
                / "validation"
                / case
                / "gold"
                / phase
                / "result.xml"
            )
            if reference.is_file():
                mismatch = actual_nodes != reference_nodes(reference)
                checked(not row["success"] or not mismatch, sid + " incomplete successful grading")
                info[phase + "_node_set_changed"] = int(mismatch)
            info[phase + "_run"] = n
            info[phase + "_passed"] = p
            info[phase + "_skipped"] = skipped
        trace_steps = row["detail"]["steps"]
        info["steps"] = len(trace_steps)
        billed_local = Counter()
        for step in trace_steps:
            records = accounts.pop((sid, step["index"]), [])
            traces = step.get("calls") or []
            checked(len(traces) == len(records), sid + " unmatched ledger count")
            for c, t in zip(records, traces, strict=True):
                role, phase = t["role"], t["phase"]
                repair = phase == "postcheck_repair"
                checked(
                    c["role"] == role and c["model"] == plan["models"][role],
                    sid + " model mismatch",
                )
                checked(
                    repair == (c.get("phase") == "postcheck_repair"), sid + " repair phase mismatch"
                )
                checked(
                    arm == "adaptive" or role == arm.split("_")[0],
                    sid + " baseline called other model",
                )
                if repair:
                    billed_local[step["index"], role] += 1
                bucket = (
                    "local"
                    if repair
                    else "review"
                    if role == "strong" and phase == "review"
                    else "execution"
                )
                info["calls"] += 1
                info[bucket + "_calls"] += 1
                status = t.get("status")
                info[bucket + "_invalid"] += status == "invalid"
                info[bucket + "_errors"] += status == "error"
                amount = quantize(c)
                if amount is None:
                    info["unpriced"] += 1
                    info[bucket + "_unpriced"] += 1
                    info["unpriced_" + str(c.get("error", "unknown"))] += 1
                else:
                    checked(
                        (c["prompt_tokens"], c["completion_tokens"])
                        == (t["input_tokens"], t["output_tokens"]),
                        sid + " trace usage mismatch",
                    )
                    info["cost_units"] += amount[0]
                    info[bucket + "_cost_units"] += amount[0]
                    info["discount_units"] += amount[1]
            if step["route"] == "review" and step["status"] == "completed":
                checked(
                    step["reviewed_segments"]
                    == step["accepted_segments"] + step["repaired_segments"],
                    sid,
                )
                info["reviewed_segments"] += step["reviewed_segments"]
                info["accepted_segments"] += step["accepted_segments"]
                info["whole_noop_segments"] += step.get("noop_segments") or 0
        events = checks.pop(sid, [])
        edits = [e for e in events if e["stage"] == "after_patch"]
        terminal = [e for e in events if e["stage"] == "terminal"]
        checked(
            len(terminal) == 1
            and terminal[0]["ok"] == row["public_passed"]
            and not terminal[0]["calls"],
            sid + " terminal check mismatch",
        )
        info["tasks_with_edit"] = int(bool(edits))
        if edits:
            info["first_edit_pass"] = int(gate(edits[0]["checks"]["initial"]) is True)
        matched = Counter()
        for e in edits:
            initial, final = gate(e["checks"]["initial"]), gate(e["checks"]["final"])
            info["patches"] += 1
            info["initial_pass"] += initial is True
            info["patch_final_pass"] += e["ok"] is True
            info["recovered_patch"] += initial is False and e["ok"] is True
            info["strict_final_pass"] += final is True
            for c in e["checks"]["initial"]:
                info["initial_" + c["kind"] + "_" + c["status"]] += 1
            checked(len(e["attempts"]) == len(e["calls"]), sid + " repair attempts mismatch")
            for call, attempt in zip(e["calls"], e["attempts"], strict=True):
                matched[e["step"], call["role"]] += 1
                info["local_result_" + attempt["status"]] += 1
        checked(matched == billed_local, sid + " postcheck journal does not match paid calls")
        results.append(
            {
                "round": plan["round"],
                "case": case,
                "arm": arm,
                "session_id": sid,
                "native_session": native,
                "stop_reason": row["stop_reason"],
                "counters": dict(info),
            }
        )
    checked(not accounts and not checks, f"Unassigned ledger or check record in {folder}")
    return plan, results


def totals(group):
    m = sum((Counter(r["counters"]) for r in group), Counter())

    def dollars(key):
        return m[key] / 10_000_000

    result = dict(m)
    result.update(
        known_usd=dollars("cost_units"),
        complete_usd=None if m["unpriced"] else dollars("cost_units"),
        known_step_usd=dollars("cost_units") / m["steps"] if m["steps"] else None,
        complete_step_usd=dollars("cost_units") / m["steps"]
        if m["steps"] and not m["unpriced"]
        else None,
        cache_discount_usd=dollars("discount_units"),
    )
    for kind in ("execution", "review", "local"):
        result[kind + "_known_usd"] = dollars(kind + "_cost_units")
    return result


def pairs(records):
    cells = defaultdict(dict)
    for r in records:
        cells[r["round"], r["case"]][r["arm"]] = r["counters"]
    tables = []
    for a, b in (
        ("adaptive", "weak_only"),
        ("adaptive", "strong_only"),
        ("strong_only", "weak_only"),
    ):
        m = Counter()
        for experiment in cells.values():
            left, right = experiment[a]["success"], experiment[b]["success"]
            if not experiment[a].get("unpriced") and not experiment[b].get("unpriced"):
                m["priced_pairs"] += 1
                m["left_priced_cost_units"] += experiment[a].get("cost_units", 0)
                m["right_priced_cost_units"] += experiment[b].get("cost_units", 0)
            m[
                "win"
                if left > right
                else "loss"
                if right > left
                else "both_pass"
                if left
                else "both_fail"
            ] += 1
        tables.append({"left": a, "right": b, "n": len(cells), **m})
    return tables


def fmt_ratio(n, d):
    return f"{n}/{d} ({n / d:.1%})" if d else "—"


def cash(n):
    return f"{n:.6f}" if n is not None else "—"


def markdown(data):
    lines = [
        "# 补丁验证五题三轮实测",
        "",
        "本次完成三轮独立会话。主要成功要求 CLI 正常结束、终局公开验收"
        "和隔离的上游隐藏验收与回归均通过。"
        "同一任务重复三次，每个策略的 15 个试次涵盖 5 个不同任务。",
        "",
        "| 路线 | 主要成功 | CLI＋隐藏与回归 | 终局公开通过 | 步数 | 收据 / 调用 | "
        "完整 / 已知美元 | 完整 / 已知步均 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, v in data["arms"].items():
        m = Counter(v)
        n = m["runs"]
        lines.append(
            f"| {LABELS[arm]} | {fmt_ratio(m['success'], n)} "
            f"| {fmt_ratio(m['original_success'], n)} | {fmt_ratio(m['public_terminal_pass'], n)} "
            f"| {m['steps']} | {m['calls'] - m['unpriced']}/{m['calls']} "
            f"| {cash(v['complete_usd'])} / {cash(v['known_usd'])} | "
            f"{cash(v['complete_step_usd'])} / {cash(v['known_step_usd'])} |"
        )
    lines += [
        "",
        "## 补丁从首次检查到最终检查",
        "",
        "| 路线 | 首次编辑直接通过 / 有编辑任务 | 编辑批次初检通过 | 批次终检通过 | "
        "初检失败后本地修复通过 |",
        "|---|---:|---:|---:|---:|",
    ]
    for arm, v in data["arms"].items():
        m = Counter(v)
        n = m["patches"]
        lines.append(
            f"| {LABELS[arm]} | {fmt_ratio(m['first_edit_pass'], m['tasks_with_edit'])} | "
            f"{fmt_ratio(m['initial_pass'], n)} | {fmt_ratio(m['patch_final_pass'], n)} | "
            f"{fmt_ratio(m['recovered_patch'], n - m['initial_pass'])} |"
        )
    lines += [
        "",
        "编辑批次初检通过要求语法、导入和公开脚本都通过。终检通过来自宿主对同一批次的最终裁决。"
        "首次编辑通过只衡量第一个写入批次；任务是否解决按终局隔离验收计算。",
        "",
        "## 草稿审核与失败后的局部修复",
        "",
        "| 路线 | 草稿强审 / 无效 | 接受 / 有效受审段 | 整段回显 | "
        "审核已知费用 | 局修调用 | 无效候选 | "
        "有效但检查未过 | 应用成功 | 局修已知费用 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, v in data["arms"].items():
        m = Counter(v)
        lines.append(
            f"| {LABELS[arm]} | {m['review_calls']}/{m['review_invalid']} | "
            f"{fmt_ratio(m['accepted_segments'], m['reviewed_segments'])} "
            f"| {m['whole_noop_segments']} "
            f"| {cash(v['review_known_usd'])} | {m['local_calls']} | {m['local_result_invalid']} | "
            f"{m['local_result_checks_failed']} | {m['local_result_applied']} "
            f"| {cash(v['local_known_usd'])} |"
        )
    lines += [
        "",
        "草稿审核发生在执行前。局部修复发生在写入后的公开检查失败时，单一模型组也可以调用其本组模型。"
        "局修调用在网关步骤和补丁日志中均有记录，费用只计算一次。",
        "",
        "## 同轮同题配对",
        "",
        "| 对比（左组结果） | 胜 | 负 | 双通过 | 双失败 | 配对试次 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for p in data["pairs"]:
        m = Counter(p)
        lines.append(
            f"| {LABELS[p['left']]} 对 {LABELS[p['right']]} | {m['win']} | {m['loss']} | "
            f"{m['both_pass']} | {m['both_fail']} | {m['n']} |"
        )
    verdict = "达到" if data["adaptive_within_one_success_of_strong"] else "未达到"
    lines += [
        "",
        f"按预注册口径，协同组{verdict}“主要成功数比全强最多少一个”的门槛。"
        "五题曾按单模型表现筛选，这个判断只针对本批配对运行。",
    ]
    lines += [
        "",
        "## 逐题与逐轮",
        "",
        "| 题目 | 小模型（第 1、2、3 轮） | 协同（第 1、2、3 轮） | 强模型（第 1、2、3 轮） |",
        "|---|---|---|---|",
    ]
    for case in data["cases"]:
        cells = []
        for arm in ARMS:
            matches = sorted(
                (r for r in data["trials"] if r["case"] == case and r["arm"] == arm),
                key=lambda r: r["round"],
            )
            cells.append("、".join("通过" if r["counters"]["success"] else "失败" for r in matches))
        lines.append("| " + " | ".join([case, *cells]) + " |")
    lines += [
        "",
        "费用按默认服务层的上游回执拆分未缓存输入、缓存输入和输出。无用量尝试纳入覆盖分母，完整费用"
        "在数据不全时显示为「—」。仅实验模型调用计价。每轮、每题完整计数"
        "及停止原因见 report-v3.json。",
        "",
    ]
    return "\n".join(lines)


def main(root):
    frozen = json.loads(
        (root / "public-validation" / "public-checks-sha256.json").read_text(encoding="utf-8")
    )
    results = []
    plans = []
    seen_ids = set()
    sessions = set()
    for number in (1, 2, 3):
        plan, trials = read_round(root / f"round-{number}", frozen, seen_ids, sessions)
        checked(plan["round"] == number and tuple(plan["arms"]) == ARMS, "Unexpected round design")
        if plans:
            for k in (
                "cases",
                "sources",
                "models",
                "public_check_sha256",
                "prompt_sha256",
                "code_sha256",
            ):
                checked(plans[0][k] == plan[k], f"Cross-round drift: {k}")
        plans.append(plan)
        results.extend(trials)
    arms = {a: totals([r for r in results if r["arm"] == a]) for a in ARMS}
    by_round = {
        n: {a: totals([r for r in results if (r["round"], r["arm"]) == (n, a)]) for a in ARMS}
        for n in (1, 2, 3)
    }
    data = {
        "cases": plans[0]["cases"],
        "arms": arms,
        "by_round": by_round,
        "pairs": pairs(results),
        "trials": results,
        "receipt_ids": len(seen_ids),
        "native_sessions": len(sessions),
        "adaptive_within_one_success_of_strong": arms["adaptive"].get("success", 0)
        >= arms["strong_only"].get("success", 0) - 1,
    }
    (root / "report-v3.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (root / "report-v3.md").write_text(markdown(data), encoding="utf-8")
    print(
        f"Scored {len(results)} trials with {len(seen_ids)} provider receipts "
        f"and {len(sessions)} sessions."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    main(p.parse_args().root.resolve())
