"""Compare frozen live studies using provider receipts and paired task grades."""

import argparse
import json
from collections import Counter
from pathlib import Path

from report import price

ARMS = ("weak_only", "adaptive", "strong_only")
NAMES = {"weak_only": "小模型单跑", "adaptive": "SpecHarness", "strong_only": "大模型单跑"}


def reached_step_limit(folder, run):
    log = folder / "trials" / run["case"] / run["arm"] / "opencode.stdout"
    if run["success"] or not log.is_file():
        return False
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if (
            event.get("type") in {"error", "retry"}
            and "Trial exceeded its gateway step limit" in line
        ):
            return True
    return False


def load_study(folder):
    def load(name):
        return [
            json.loads(line) for line in (folder / name).read_text(encoding="utf-8").splitlines()
        ]

    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    rows, ledger = load("runs.jsonl"), load("ledger.jsonl")
    if len(rows) != len(plan["cases"]) * len(ARMS):
        raise ValueError(f"Incomplete dispatch: {folder}")
    sessions_in_plan = {r["session_id"] for r in rows}
    if any(c["session_id"] not in sessions_in_plan for c in ledger):
        raise ValueError("Provider receipt has no matching trial")
    seen = set()
    for call in ledger:
        if call.get("id"):
            if call["id"] in seen:
                raise ValueError("Duplicate OpenAI receipt")
            seen.add(call["id"])
    arms, per_task = {}, {}
    for arm in ARMS:
        runs = [r for r in rows if r["arm"] == arm]
        assert set(r["case"] for r in runs) == set(plan["cases"])
        sessions = {r["session_id"] for r in runs}
        calls = [c for c in ledger if c["session_id"] in sessions]
        steps = {(r["session_id"], s["index"]): s for r in runs for s in r["detail"]["steps"]}
        for key, s in steps.items():
            actual = [c["role"] for c in calls if (c["session_id"], c["step"]) == key]
            if actual != [c["role"] for c in s["calls"]]:
                raise ValueError(f"Unmatched model receipt: {key}")
        if any((c["session_id"], c["step"]) not in steps for c in calls):
            raise ValueError("Unmatched gateway step")
        billed = [c for c in calls if c.get("id") and price(c) is not None]
        unknown = [c for c in calls if not c.get("id") or price(c) is None]

        def cost(cs):
            return sum(price(c)[0] for c in cs) / 1e9

        review_attempts = [
            c
            for c in calls
            if c["role"] == "strong" and steps[c["session_id"], c["step"]]["route"] == "review"
        ]
        reviews = [c for c in review_attempts if c.get("id") and price(c) is not None]
        review_steps = [s for s in steps.values() if s["route"] == "review"]
        targets_known = [c for c in review_attempts if "review_targets" in c]
        chars = [c["review_chars"] for c in targets_known]
        in_tokens = sum(c["prompt_tokens"] for c in reviews)
        total = cost(billed)
        discount = sum(price(c)[1] for c in billed) / 1e9
        arms[arm] = {
            "runs": len(runs),
            "passed": sum(r["success"] for r in runs),
            "steps": len(steps),
            "calls": len(calls),
            "priced_calls": len(billed),
            "unpriced": [
                {k: c.get(k) for k in ("session_id", "step", "role", "error")} for c in unknown
            ],
            "role_calls": dict(Counter(c["role"] for c in calls)),
            "cost": None if unknown else total,
            "known_cost": total,
            "known_cost_without_cache_discount": total + discount,
            "cache_discount": discount,
            "step_cost": None if unknown else total / len(steps),
            "known_step_cost": total / len(steps),
            "review_calls": len(review_attempts),
            "priced_reviews": len(reviews),
            "unpriced_direct_strong": sum(
                c["role"] == "strong" and steps[c["session_id"], c["step"]]["route"] != "review"
                for c in unknown
            ),
            "review_input": in_tokens,
            "review_input_mean": in_tokens / len(reviews) if reviews else None,
            "review_input_max": max((c["prompt_tokens"] for c in reviews), default=None),
            "review_content_max_chars": max(chars, default=None),
            "review_attempt_target_segments": (
                sum(len(c["review_targets"]) for c in targets_known)
                if len(targets_known) == len(review_attempts)
                else None
            ),
            "review_cost": cost(reviews),
            "direct_strong_cost": cost([c for c in billed if c["role"] == "strong"])
            - cost(reviews),
            "routes": dict(Counter(s["route"] for s in steps.values())),
            "accepted": sum(s["accepted_segments"] for s in review_steps),
            "reviewed": sum(s["reviewed_segments"] for s in review_steps),
            "invalid_reviews": sum(s["status"] == "failed" for s in review_steps),
            "route_reasons": dict(Counter(s["reason"] for s in steps.values())),
        }
        for r in runs:
            per_task.setdefault(r["case"], {})[arm] = {
                k: r.get(k)
                for k in (
                    "success",
                    "tests_run",
                    "tests_passed",
                    "hidden_run",
                    "hidden_passed",
                    "regression_run",
                    "regression_passed",
                    "stop_reason",
                )
            }
            known = cost([c for c in billed if c["session_id"] == r["session_id"]])
            unpriced = sum(c["session_id"] == r["session_id"] for c in unknown)
            per_task[r["case"]][arm].update(
                known_cost=known, cost=None if unpriced else known, unpriced_calls=unpriced
            )
            per_task[r["case"]][arm]["gateway_step_limit"] = reached_step_limit(folder, r)
    priced_pairs = {}
    for baseline in ("weak_only", "strong_only"):
        matched = [
            task
            for task, results in per_task.items()
            if results["adaptive"]["cost"] is not None and results[baseline]["cost"] is not None
        ]
        priced_pairs[baseline] = {
            "tasks": matched,
            "adaptive_cost": sum(per_task[t]["adaptive"]["cost"] for t in matched),
            "baseline_cost": sum(per_task[t][baseline]["cost"] for t in matched),
        }
    return {
        "plan": plan,
        "arms": arms,
        "tasks": per_task,
        "receipt_ids": len(seen),
        "fully_priced_pairs": priced_pairs,
    }


def save(old, easy, repos, dest):
    modes = {"旧策略·原五题": old, "疑点策略·原五题": easy, "疑点策略·真实仓库": repos}
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "comparison.json").write_text(
        json.dumps(modes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# 选择性审核实测",
        "",
        "每组在每个任务上运行一次 OpenCode v2.3.2。费用按真实 OpenAI 标准层回执中的非缓存输入、"
        "缓存输入和输出分别计价，单位为美元。步均费用等于整组费用除以网关步骤数，包含失败试次。"
        "接受率以取得有效裁决的受审段为分母。",
        "",
        "| 批次 | 路线 | 成功 | 步数 | 有用量回执 / 调用尝试 | 总费用 | 步均费用 | 审核调用 |"
        " 原样接受 / 有有效裁决的受审段 | 无有效裁决的审核步 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, study in modes.items():
        for arm, a in study["arms"].items():
            acc = f"{a['accepted']}/{a['reviewed']}" if a["reviewed"] else "—"
            bound = "≥" if a["unpriced"] else ""
            lines.append(
                f"| {name} | {NAMES[arm]} | {a['passed']}/{a['runs']} | "
                f"{a['steps']} | {a['priced_calls']}/{a['calls']} | "
                f"{bound}{a['known_cost']:.6f} | {bound}{a['known_step_cost']:.6f} | "
                f"{a['review_calls']} | "
                f"{acc} | {a['invalid_reviews']} |"
            )
    lines.append("")
    for name, study in modes.items():
        for arm, a in study["arms"].items():
            if a["unpriced"]:
                why = "、".join(
                    f"{c['session_id']} 第 {c['step']} 步 {c['error']}" for c in a["unpriced"]
                )
                lines.append(
                    f"{name}的{NAMES[arm]}有 {len(a['unpriced'])} 次尝试缺少用量回执（{why}）。"
                    "≥ 表示可核算费用下界，步均下界以该组所有网关步骤为分母。"
                )
    lines.extend(
        [
            "",
            "## 审核上下文",
            "",
            "| 批次 | 审核输入总 token | 每次平均 | 单次最高 | 审核费用 | "
            "强模型直接接手步数 | 接手费用 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name, study in modes.items():
        a = study["arms"]["adaptive"]
        avg = f"{a['review_input_mean']:.0f}" if a["priced_reviews"] else "—"
        review_bound = "≥" if a["priced_reviews"] < a["review_calls"] else ""
        direct_bound = "≥" if a["unpriced_direct_strong"] else ""
        direct = a["routes"].get("strong", 0)
        lines.append(
            f"| {name} | {review_bound}{a['review_input']} | {avg} | "
            f"{a['review_input_max'] or '—'} | {review_bound}{a['review_cost']:.6f} | "
            f"{direct} | {direct_bound}{a['direct_strong_cost']:.6f} |"
        )
    lines.extend(
        [
            "",
            "## 仓库任务明细",
            "",
            "括号内先列上游隐藏验收通过数 / 执行数，再列修复前选定回归通过数 / 执行数。"
            "完整通过还要求 CLI 正常完成。未通过的试次保留全部花费。",
            "",
            "| 上游修复 | 小模型单跑 | 疑点策略 | 大模型单跑 |",
            "|---|---|---|---|",
        ]
    )
    for task in repos["plan"]["cases"]:
        cells = []
        for arm in ARMS:
            r = repos["tasks"][task][arm]
            state = "通过" if r["success"] else "失败"
            if r["gateway_step_limit"]:
                state = "达到步数上限"
            cells.append(
                f"{state}（{r['hidden_passed']}/{r['hidden_run']}，"
                f"{r['regression_passed']}/{r['regression_run']}），"
                f"{'≥' if r['unpriced_calls'] else ''}${r['known_cost']:.5f}"
            )
        url = repos["plan"].get("sources", {}).get(task, {}).get("url", "")
        lines.append("| " + " | ".join([f"[{task}]({url})" if url else task, *cells]) + " |")
    lines.extend(
        [
            "",
            "同题配对使用相同初始仓库与验收条件。两批任务应分别解读。"
            "原五题为教学修复，仓库题为五个公开上游修复。单题差异会改变仓库成功率 20 个百分点。",
            "",
            "## 缓存影响",
            "",
            "将同一批真实输入按全价计费，保留实际输出量，得到以下敏感性分析。单位为美元。",
            "",
            "| 批次 | 小模型单跑 | SpecHarness | 大模型单跑 |",
            "|---|---:|---:|---:|",
        ]
    )
    for name, study in modes.items():
        values = [
            f"{'≥' if a['unpriced'] else ''}{a['known_cost_without_cache_discount']:.6f}"
            for a in (study["arms"][arm] for arm in ARMS)
        ]
        lines.append("| " + " | ".join([name, *values]) + " |")
    lines.append("")
    p = repos["fully_priced_pairs"]["strong_only"]
    if p["tasks"]:
        lines.append(
            f"仓库组中，协同和大模型双方的调用均有用量回执的题目为 "
            f"{'、'.join(p['tasks'])}。同题费用小计分别为 "
            f"${p['adaptive_cost']:.6f} 和 ${p['baseline_cost']:.6f}。"
            "上方成功率仍计入全部五道题。"
        )
        lines.append("")
    (dest / "comparison.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for argument in ("old", "easy", "repos", "dest"):
        p.add_argument(argument, type=Path)
    args = p.parse_args()
    save(load_study(args.old), load_study(args.easy), load_study(args.repos), args.dest)
