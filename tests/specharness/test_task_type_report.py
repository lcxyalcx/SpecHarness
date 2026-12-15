"""Offline cases for the coding task-type report and its historical inputs."""

import json
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
sys.path.insert(0, str(BENCH))

from report_task_types import ARMS, CASES, TYPES, markdown, summarize  # noqa: E402


def plan(*case_ids, **fields):
    return {
        "suite": "task-types",
        "cases": list(case_ids),
        "task_types": {case: CASES[case]["task_type"] for case in case_ids},
        "type_labels": TYPES.copy(),
        "arms": list(ARMS),
        **fields,
    }


def run(case, arm, *, passed=True, standard=0.02, billed=0.01, wall=2000, elapsed=2.1):
    return {
        "case": case,
        "task_type": CASES[case]["task_type"],
        "arm": arm,
        "success": passed,
        "tests_run": 4,
        "tests_passed": 4 if passed else 1,
        "stop_reason": "completed" if passed else "tests_failed",
        "provider_attempts": 1,
        "provider_estimate_usd": billed,
        "wall_elapsed_ms": wall,
        "elapsed_s": elapsed,
        "detail": {
            "steps": [{"index": 1, "cost_usd": standard}],
            "cost_usd": standard,
            "known_cost_usd": standard,
        },
    }


def save(root, manifest, entries):
    (root / "plan.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "runs.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in entries), encoding="utf-8"
    )


def test_three_arms_costs_and_same_task_win_loss(tmp_path):
    cases = ("clamp-ends", "running-balance")
    assert {CASES[case]["task_type"] for case in cases} == {"repair"}
    records = [
        run(cases[0], "weak_only", passed=False, standard=0.007, billed=0.003),
        run(cases[0], "adaptive", standard=0.015, billed=0.009, wall=1000),
        run(cases[0], "strong_only", passed=False, wall=1800),
        run(cases[1], "weak_only"),
        run(cases[1], "adaptive", passed=False, standard=0.025, billed=0.018, wall=None),
        run(cases[1], "strong_only"),
    ]
    save(
        tmp_path,
        plan(*cases, expected_trials=6, completed_trials=6, complete_cases=list(cases)),
        reversed(records),
    )
    data = summarize(tmp_path)
    assert len(data["by_type"]) == 8
    assert "success_rate" not in data
    block = data["by_type"]["repair"]
    assert block["arms"]["adaptive"]["standard_cost"]["total_usd"] == pytest.approx(0.04)
    assert block["arms"]["adaptive"]["after_cache_cost"]["total_usd"] == pytest.approx(0.027)
    assert block["arms"]["weak_only"]["usd"] == pytest.approx(0.027)
    assert len(block["paired"]) == 3
    comparison = block["paired"]["adaptive_vs_strong_only"]
    assert comparison["outcomes"] == {
        "left_only": 1,
        "right_only": 1,
        "both_passed": 0,
        "both_failed": 0,
    }
    assert comparison["opencode_wall"]["case_ids"] == [cases[0]]
    assert comparison["opencode_wall"]["mean_delta_s"] == pytest.approx(-0.8)
    assert comparison["trial_elapsed"]["pairs"] == 2
    assert "标准价估算" in markdown(data) and "缓存后估算" in markdown(data)


@pytest.mark.parametrize("price", [None, -1, True, float("nan"), float("inf")])
def test_missing_or_invalid_cost_cannot_become_zero(tmp_path, price):
    case = "clamp-ends"
    records = [run(case, arm) for arm in ARMS]
    records[1]["detail"].update(cost_usd=price, known_cost_usd=0.014)
    records[1]["provider_estimate_usd"] = price
    save(tmp_path, plan(case), records)
    data = summarize(tmp_path)
    arm = data["by_type"]["repair"]["arms"]["adaptive"]
    assert arm["usd"] is None
    assert arm["standard_cost"]["priced_trials"] == 0
    assert arm["after_cache_cost"]["total_usd"] is None
    assert "—（0/1）" in markdown(data)


@pytest.mark.parametrize(
    "change",
    [
        {"cases": ["clamp-ends", "clamp-ends"]},
        {"arms": ["adaptive", "weak_only", "adaptive"]},
        {"task_types": {"clamp-ends": "extend"}},
        {"type_labels": {"repair": "修复"}},
        {"expected_trials": 5},
        {"complete_cases": []},
        {"completed_trials": 1},
    ],
)
def test_reject_invalid_plan(tmp_path, change):
    case = "clamp-ends"
    manifest = {**plan(case), **change}
    save(tmp_path, manifest, [run(case, arm) for arm in ARMS])
    with pytest.raises(ValueError, match="Plan"):
        summarize(tmp_path)


@pytest.mark.parametrize("error", ["missing", "duplicate", "unexpected", "wrong_type"])
def test_reject_missing_duplicate_or_unplanned_runs(tmp_path, error):
    case = "clamp-ends"
    entries = [run(case, arm) for arm in ARMS]
    if error == "missing":
        entries.pop()
    elif error == "duplicate":
        entries.append(entries[0])
    elif error == "unexpected":
        entries.append(run("running-balance", "adaptive"))
    else:
        entries[0]["task_type"] = "split"
    save(tmp_path, plan(case), entries)
    with pytest.raises(ValueError, match="Missing|Duplicate|outside|disagrees"):
        summarize(tmp_path)


@pytest.mark.parametrize(
    "change",
    [
        {"success": "true"},
        {"tests_run": 0, "tests_passed": 0},
        {"tests_run": 4, "tests_passed": 5},
        {"tests_passed": 3},
        {"tests_passed": None},
        {"hidden_run": 4, "hidden_passed": 3},
        {"success": False},
    ],
)
def test_reject_contradictory_hidden_test_counts(tmp_path, change):
    case = "clamp-ends"
    entries = [run(case, arm) for arm in ARMS]
    entries[1].update(change)
    save(tmp_path, plan(case), entries)
    with pytest.raises(ValueError, match="success|Successful|hidden|Hidden"):
        summarize(tmp_path)


def test_legacy_and_synthetic_inputs(tmp_path):
    case = "clamp-ends"
    old = [
        {
            "case": case,
            "arm": arm,
            "success": False,
            "tests_run": 2,
            "tests_passed": 2,
            "stop_reason": "cli_timeout",
            "elapsed_s": 12,
            "detail": {"known_cost_usd": 0.12},
        }
        for arm in ARMS
    ]
    save(tmp_path, plan(case), old)
    data = summarize(tmp_path)
    cost = data["by_type"]["repair"]["arms"]["adaptive"]
    assert cost["usd"] == 0.12
    assert cost["after_cache_cost"]["total_usd"] is None
    synthetic = [
        {
            "case": case,
            "arm": arm,
            "success": True,
            "synthetic": True,
            "detail": {"known_cost_usd": 0.05, "steps": []},
        }
        for arm in ARMS
    ]
    save(tmp_path, plan(case, synthetic=True, seed=22), synthetic)
    data = summarize(tmp_path)
    assert data["by_type"]["repair"]["arms"]["adaptive"]["usd"] == 0.05
    assert "模拟" in markdown(data) and "种子 22" in markdown(data)
