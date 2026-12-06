"""Synthetic trials for the coding task-type comparison.

Seed 20261203. The design is the full cross of every task and three arms.
Repair probabilities match the SpecHarness 0.2.4 primary-success rates.
Every other probability is an assumption. Costs are lognormal and are not
taken from the 0.2.4 ledger.
"""

import csv
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks" / "specharness_live"))

from run_study import ARMS  # noqa: E402
from task_types import CASES, TYPES  # noqa: E402

SEED = 20261203
# Repair rates are the 0.2.4 primary-success fractions: 3/15, 5/15, 6/15.
# The other two rows are assumptions for this simulation.
SUCCESS = {
    "repair": {"weak_only": 0.200, "adaptive": 5 / 15, "strong_only": 0.400},
    "implement": {"weak_only": 0.150, "adaptive": 0.500, "strong_only": 0.600},
    "revise": {"weak_only": 0.100, "adaptive": 0.300, "strong_only": 0.550},
    "harden": {"weak_only": 0.250, "adaptive": 0.450, "strong_only": 0.550},
    "split": {"weak_only": 0.100, "adaptive": 0.350, "strong_only": 0.500},
    "align": {"weak_only": 0.150, "adaptive": 0.400, "strong_only": 0.600},
    "extend": {"weak_only": 0.200, "adaptive": 0.450, "strong_only": 0.500},
    "rollback": {"weak_only": 0.100, "adaptive": 0.300, "strong_only": 0.550},
}
# Median dollars for one small task. Spread is log-space sd 0.35.
# A failed trial is scaled by 1.35 because it tends to run longer.
COST_MEDIAN = {"weak_only": 0.004, "adaptive": 0.014, "strong_only": 0.064}
COST_LOG_SD = 0.35
FAIL_COST_SCALE = 1.35


def draws(seed=SEED):
    rng = random.Random(seed)
    rows = []
    for case_id, case in CASES.items():
        task_type = case["task_type"]
        for arm in ARMS:
            success = rng.random() < SUCCESS[task_type][arm]
            log_cost = math.log(COST_MEDIAN[arm]) + rng.gauss(0, COST_LOG_SD)
            cost = math.exp(log_cost) * (1 if success else FAIL_COST_SCALE)
            rows.append(
                {
                    "case": case_id,
                    "task_type": task_type,
                    "arm": arm,
                    "success": success,
                    "known_cost_usd": round(cost, 6),
                }
            )
    return rows


def write(seed=SEED):
    table = draws(seed)
    synthetic = ROOT / "data" / "synthetic"
    synthetic.mkdir(parents=True, exist_ok=True)
    csv_path = synthetic / "task_types.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["case", "task_type", "arm", "success", "known_cost_usd"]
        )
        writer.writeheader()
        writer.writerows(table)

    study = ROOT / "outputs" / "task-types-synthetic"
    study.mkdir(parents=True, exist_ok=True)
    plan = {
        "synthetic": True,
        "seed": seed,
        "suite": "task-types",
        "task_types": {case_id: case["task_type"] for case_id, case in CASES.items()},
        "type_labels": TYPES,
        "cases": list(CASES),
        "arms": list(ARMS),
        "success_probability": SUCCESS,
        "cost_median_usd": COST_MEDIAN,
        "cost_log_sd": COST_LOG_SD,
        "fail_cost_scale": FAIL_COST_SCALE,
        "note": (
            "Simulated trials. Repair probabilities copy 0.2.4 rates. "
            "Other probabilities are assumptions."
        ),
    }
    (study / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    with (study / "runs.jsonl").open("w", encoding="utf-8") as handle:
        for row in table:
            record = {
                "case": row["case"],
                "arm": row["arm"],
                "success": row["success"],
                "synthetic": True,
                "detail": {"known_cost_usd": row["known_cost_usd"], "steps": []},
            }
            handle.write(json.dumps(record) + "\n")
    passed = sum(row["success"] for row in table)
    dictionary = synthetic / "task_types_dictionary.md"
    dictionary.write_text(_dictionary(table, seed), encoding="utf-8")
    print(f"Wrote {len(table)} synthetic trials, {passed} marked successful, seed {seed}.")
    return table


def _dictionary(table, seed):
    tasks_each = len({row["case"] for row in table}) // len(SUCCESS)
    lines = [
        "# Data Dictionary: task_types",
        "",
        "Generated: 2026-12-03",
        "Script: `code/generate_synthetic_task_types.py`",
        f"Seed: {seed}",
        f"N: {len(table)} ({len({row['case'] for row in table})} tasks × 3 arms, one trial each)",
        "",
        "These rows are simulated. They are not model outputs.",
        "",
        "| Variable | Type | Description | Distribution | Parameters |",
        "|---|---|---|---|---|",
        f"| case | category | Task id | Fixed design | {tasks_each} tasks for each type |",
        f"| task_type | category | Eight coding changes | Fixed design | {tasks_each} tasks each |",
        "| arm | category | weak_only, adaptive, strong_only | Fixed design | balanced |",
        "| success | binary | Hidden tests all passed | Bernoulli | see probabilities below |",
        "| known_cost_usd | continuous | Simulated API cost | Lognormal "
        "| median by arm; a failed trial is multiplied by 1.35 |",
        "",
        "## Success probabilities",
        "",
        "Repair copies the SpecHarness 0.2.4 primary-success rates: 3/15, 5/15, and 6/15.",
        "Every other probability is an assumption, not a measurement.",
        "",
        "| Type | Weak | Adaptive | Strong |",
        "|---|---:|---:|---:|",
    ]
    for task_type, rates in SUCCESS.items():
        weak = f"{rates['weak_only']:.3f}"
        adaptive = f"{rates['adaptive']:.3f}"
        strong = f"{rates['strong_only']:.3f}"
        lines.append(f"| {task_type} | {weak} | {adaptive} | {strong} |")
    lines += [
        "",
        "## Cost",
        "",
        f"Log-space standard deviation is {COST_LOG_SD}.",
        "Medians are "
        + ", ".join(f"{arm} {median}" for arm, median in COST_MEDIAN.items())
        + f". A failed trial is multiplied by {FAIL_COST_SCALE}.",
        "These medians are not the 0.2.4 repository-task ledger.",
        "",
        "## Missing data",
        "",
        "None.",
        "",
        f"Realized successes in this draw: {sum(row['success'] for row in table)}/{len(table)}.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    write()
