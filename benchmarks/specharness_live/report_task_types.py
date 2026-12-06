"""Summarize a task-type run. Each type keeps its own success and cost."""

import argparse
import json
from collections import Counter
from pathlib import Path

from report import rows
from run_study import ARMS


def summarize(root):
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    runs = rows(root / "runs.jsonl")
    expected = {(case_id, arm) for case_id in plan["cases"] for arm in plan["arms"]}
    found = {(row["case"], row["arm"]) for row in runs}
    if found != expected:
        missing = expected - found
        raise ValueError(f"Missing trials: {sorted(missing)}")
    types = plan["task_types"]
    by_type = {}
    for task_type in plan["type_labels"]:
        members = [case_id for case_id, name in types.items() if name == task_type]
        table = {}
        for arm in ARMS:
            chosen = [row for row in runs if row["arm"] == arm and row["case"] in members]
            passed = sum(bool(row["success"]) for row in chosen)
            cost = sum(row["detail"].get("known_cost_usd") or 0 for row in chosen)
            table[arm] = {"runs": len(chosen), "success": passed, "usd": cost}
        by_type[task_type] = {"cases": members, "arms": table}
    return {
        "labels": plan["type_labels"],
        "by_type": by_type,
        "trials": len(runs),
        "synthetic": bool(plan.get("synthetic")),
        "seed": plan.get("seed"),
    }


def markdown(data):
    lines = [
        "# 按任务类型的对照",
        "",
    ]
    if data.get("synthetic"):
        lines += [
            "这是模拟结果，不是模型实测。通过与否和费用都由固定种子的生成过程抽出，"
            f"种子是 {data.get('seed')}。不能把它当成 SpecHarness 的真实通过率。",
            "",
        ]
    lines += [
        "每种任务分开计分，不合成一个通过率。每种任务内，小模型、协同和大模型做同一批题。",
        "通过指隐藏测试全部跑完且全部通过。",
        "",
        "| 任务类型 | 小模型 | 协同 | 大模型 | 协同费用 | 大模型费用 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for task_type, label in data["labels"].items():
        arms = data["by_type"][task_type]["arms"]
        order = ("weak_only", "adaptive", "strong_only")
        cells = [f"{arms[arm]['success']}/{arms[arm]['runs']}" for arm in order]
        lines.append(
            f"| {label} | {cells[0]} | {cells[1]} | {cells[2]} "
            f"| {arms['adaptive']['usd']:.6f} | {arms['strong_only']['usd']:.6f} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(root):
    data = summarize(root)
    (root / "task-types.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (root / "task-types.md").write_text(markdown(data), encoding="utf-8")
    counts = Counter()
    for task_type, block in data["by_type"].items():
        counts[task_type] = block["arms"]["adaptive"]["success"]
    print(f"Scored {data['trials']} trials. Adaptive by type: {dict(counts)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    main(parser.parse_args().root.resolve())
