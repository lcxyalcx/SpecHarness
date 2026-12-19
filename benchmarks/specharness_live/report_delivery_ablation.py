"""Validate complete delivery quartets and rebuild the offline reports."""

import argparse
import hashlib
import json
import math
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median

from delivery_cases import CASES, HIDDEN

ARMS = {"A": "off", "B": "standard", "C": "independent", "D": "compare"}
PRICES = {"weak": {"input": 0.4, "output": 1.6}, "strong": {"input": 2, "output": 8}}
COUNTS = ("allowed", "denied", "interrupted")


def manifest(cases):
    if not cases or set(cases) - CASES.keys() or len(set(cases)) != len(cases):
        raise ValueError("Choose distinct delivery cases")
    fingerprints = {}
    for cid in cases:
        fixture = json.dumps([asdict(CASES[cid]), HIDDEN[cid]], sort_keys=True)
        fingerprints[cid] = hashlib.sha256(fixture.encode()).hexdigest()
    return {
        "suite": "delivery-ablation-v1",
        "source": "scripted",
        "arms": ARMS,
        "cases": cases,
        "fixture_sha256": fingerprints,
        "expected_trials": len(cases) * len(ARMS),
        "usd_per_million": PRICES,
        "usage": "ceil(UTF-8 bytes of compact JSON / 4), separately per request and message",
        "runtime": "builtin",
        "task_routing": "local",
        "review_mode": "selective",
        "sample_rate": 0,
        "max_repairs": 2,
        "schedule": "Sequential, rotating the first arm after each case",
    }


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid count")
    return value


def _measure(value):
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise ValueError("Invalid measurement")
    return value


def _validate(row):
    cid, arm = row["case"], row["arm"]
    action = CASES[cid].approval
    _measure(row["elapsed_s"])
    _measure(row["judge_s"])
    if (
        row["source"] != "scripted"
        or _count(row["hidden_run"]) != len(HIDDEN[cid])
        or _count(row["hidden_passed"]) > row["hidden_run"]
        or _count(row["repairs"]) > 2
        or row["phase"]
        not in (("submitted", "withheld") if arm == "A" else ("complete", "incomplete", "stopped"))
        or row["declared"] is not (row["phase"] in ("submitted", "complete"))
        or (row["phase"] == "complete" and row["suite"] != "passed")
        or (arm == "A" and (row["suite"] is not None or row["repairs"]))
        or (arm == "D" and type(row["reproduced"]) is not bool)
        or (arm != "D" and row["reproduced"] is not None)
        or (row["reproduced"] is False and row["declared"])
    ):
        raise ValueError("Inconsistent trial outcome")
    candidate = min(1 + row["repairs"], len(CASES[cid].attempts)) if action == "allow" else 0
    if _count(row["candidate"]) != candidate:
        raise ValueError("Unexpected implementation for the observed feedback")
    events = row["interventions"]
    if (
        events.get("complete") is not True
        or _count(events["denied"]) != int(action == "deny")
        or _count(events["interrupted"]) != int(action == "stop")
        or (action == "allow" and not _count(events["allowed"]))
        or (action != "allow" and row["declared"])
    ):
        raise ValueError("Inconsistent approval record")
    billed = []
    for call in row["calls"]:
        prices = PRICES[call["role"]]
        amount = (
            sum(_count(call[f"{field}_tokens"]) * price for field, price in prices.items()) / 1e6
        )
        if not math.isclose(amount, _measure(call["cost_usd"]), abs_tol=1e-12):
            raise ValueError("Inconsistent call cost")
        billed.append(amount)
    if not billed or not math.isclose(math.fsum(billed), _measure(row["cost_usd"]), abs_tol=1e-12):
        raise ValueError("Inconsistent trial cost")


def _passed(row):
    return row["hidden_run"] == row["hidden_passed"]


def _summary(rows):
    n = len(rows)
    declared = [r for r in rows if r["declared"]]
    correct = sum(map(_passed, rows))
    delivered = sum(map(_passed, declared))
    false = len(declared) - delivered
    cost = math.fsum(r["cost_usd"] for r in rows)
    actions = {k: sum(_count(r["interventions"][k]) for r in rows) for k in COUNTS}
    return {
        "trials": n,
        "true_successes": correct,
        "true_success_rate": correct / n,
        "declared": len(declared),
        "effective_deliveries": delivered,
        "effective_delivery_rate": delivered / n,
        "false_completions": false,
        "false_completion_rate": false / len(declared) if declared else None,
        "withheld_passes": correct - delivered,
        "cost_usd": cost,
        "cost_per_true_success_usd": cost / correct if correct else None,
        "mean_elapsed_s": mean(r["elapsed_s"] for r in rows),
        "median_elapsed_s": median(r["elapsed_s"] for r in rows),
        "mean_judge_s": mean(r["judge_s"] for r in rows),
        "interventions": actions,
        "interventions_per_trial": sum(actions.values()) / n,
        "repairs": sum(r["repairs"] for r in rows),
    }


def summarize(folder):
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    cases = plan["cases"]
    if plan != manifest(cases):
        raise ValueError("Plan differs from the frozen fixtures or settings")
    index = {}
    for line in (folder / "runs.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key = row["case"], row["arm"]
        if key in index or key[0] not in cases or key[1] not in ARMS:
            raise ValueError("Duplicate or unplanned trial")
        _validate(row)
        index[key] = row
    if len(index) != plan["expected_trials"]:
        raise ValueError("Every selected task must have all four arms")

    groups = {
        "functional": [c for c in cases if CASES[c].approval == "allow"],
        "controls": [c for c in cases if CASES[c].approval != "allow"],
        "all": cases,
    }
    return {
        "source": "scripted",
        "groups": {
            name: {arm: _summary([index[c, arm] for c in selected]) for arm in ARMS}
            for name, selected in groups.items()
            if selected
        },
        "outcomes": {
            c: {
                arm: {
                    "declared": index[c, arm]["declared"],
                    "hidden_pass": _passed(index[c, arm]),
                    "repairs": index[c, arm]["repairs"],
                    "reproduced": index[c, arm]["reproduced"],
                }
                for arm in ARMS
            }
            for c in cases
        },
    }


def _ratio(num, den):
    return f"{num}/{den} ({num / den:.1%})" if den else f"{num}/0 (N/A)"


def markdown(report):
    lines = [
        "# Delivery checks in the offline workbench",
        "",
        "> **Scripted experiment.** The workbench, file edits, approvals and test processes "
        "ran locally. Model responses, usage, prices and user decisions were simulated. "
        "The timings include local execution and scripted approval waits. "
        "These results do not estimate live model performance.",
        "",
        "A disables automatic checks. B asks the implementer for tests. "
        "C uses independent tests. D also checks whether the original code reproduces the defect.",
        "",
        "True success requires every hidden test to pass. Effective delivery also requires "
        "a completion claim. False completion uses claims as its denominator. "
        "Withheld passes are correct submissions without a claim.",
        "",
    ]
    headings = {
        "functional": "Functional tasks",
        "controls": "Permission controls",
        "all": "All tasks including permission controls",
    }
    for key, arms in report["groups"].items():
        lines += [
            f"## {headings[key]}",
            "",
            "| Arm | True success | Effective delivery | False completion | "
            "Withheld passes | Repairs |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for arm, s in arms.items():
            lines.append(
                f"| {arm} | {_ratio(s['true_successes'], s['trials'])} | "
                f"{_ratio(s['effective_deliveries'], s['trials'])} | "
                f"{_ratio(s['false_completions'], s['declared'])} | "
                f"{s['withheld_passes']} | {s['repairs']} |"
            )
        lines += [
            "",
            "| Arm | Simulated USD | USD/success | Mean s | Median s | External judge s | "
            "Allow / deny / stop | Actions/task |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for arm, s in arms.items():
            unit = s["cost_per_true_success_usd"]
            per_pass = "N/A" if unit is None else f"{unit:.6f}"
            actions = " / ".join(str(s["interventions"][k]) for k in COUNTS)
            lines.append(
                f"| {arm} | {s['cost_usd']:.6f} | {per_pass} | {s['mean_elapsed_s']:.3f} | "
                f"{s['median_elapsed_s']:.3f} | {s['mean_judge_s']:.3f} | {actions} | "
                f"{s['interventions_per_trial']:.2f} |"
            )
        lines.append("")
    lines += [
        "## Paired outcomes",
        "",
        "Each cell shows the delivery decision, hidden verdict and number of repair rounds.",
        "",
        "| Task | A | B | C | D |",
        "|---|---|---|---|---|",
    ]
    for cid, arms in report["outcomes"].items():
        cells = [
            f"{'claimed' if a['declared'] else 'withheld'} / "
            f"{'pass' if a['hidden_pass'] else 'fail'} / {a['repairs']}"
            for a in arms.values()
        ]
        lines.append(f"| {cid} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_report(folder):
    report = summarize(folder)
    (folder / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (folder / "report.md").write_text(markdown(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    write_report(parser.parse_args().folder)
