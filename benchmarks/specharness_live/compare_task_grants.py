"""Replay the archived F arm with test-only task permissions on the same fixtures."""

import argparse
import json
from pathlib import Path

from coverage_cases import CASES
from run_coverage_study import trial

BASELINE = Path(__file__).parent / "recorded" / "coverage-study-v1" / "runs.jsonl"


def baseline():
    rows = [json.loads(line) for line in BASELINE.read_text(encoding="utf-8").splitlines()]
    return [row for row in rows if row["arm"] == "F"]


def compare(before, after):
    # Reruns should affect human confirmations only. Model role, result, submitted
    # program and every explicit edit, denial or cancellation must stay identical.
    # Prompt lengths and diagnostic paths vary by environment.
    if [(c["role"], c["phase"]) for c in before["calls"]] != [
        (c["role"], c["phase"]) for c in after["calls"]
    ]:
        raise ValueError(f"{before['case']}: changed model choices")
    for key in before.keys() - {
        "elapsed_s",
        "judge_s",
        "actions",
        "interventions",
        "calls",
        "cost_usd",
    }:
        if before[key] != after[key]:
            raise ValueError(f"{before['case']}: changed {key}")
    for key in ("denied", "interrupted", "complete"):
        if before["interventions"][key] != after["interventions"][key]:
            raise ValueError(f"Changed intervention: {key}")
    if before["actions"]["edit"] != after["actions"]["edit"]:
        raise ValueError("Changed edit approvals")
    for row in (before, after):
        if sum(row["actions"].values()) != row["interventions"]["allowed"]:
            raise ValueError("Approval counts disagree")
    return {"case": before["case"], "once": before["actions"], "task": after["actions"]}


def report():
    rows = [compare(row, trial(row["case"], "F", task_grants=True)) for row in baseline()]
    if len(rows) != len(CASES) or {r["case"] for r in rows} != CASES.keys():
        raise ValueError("Incomplete F baseline")
    tasks = [r for r in rows if CASES[r["case"]].approval == "allow"]
    return {
        "source": "scripted",
        "arm": "F",
        "functional": len(tasks),
        "controls": len(rows) - len(tasks),
        "approvals": {
            scope: sum(sum(r[scope].values()) for r in tasks) for scope in ("once", "task")
        },
        "pairs": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    data = report()
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(data, out, indent=2)
        out.write("\n")
    print(data["approvals"])
