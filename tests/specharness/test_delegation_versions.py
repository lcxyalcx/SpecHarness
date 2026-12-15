"""Construct v3 inputs only under tmp_path. The published v2 fixture stays read-only."""

import importlib
import json
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def comparison(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "benchmarks/specharness_live")
    )
    return importlib.import_module("compare_delegation")


@pytest.fixture
def pair(comparison, tmp_path):
    source = comparison.REFERENCE
    plan = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in (source / "rows.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    plan["suite"] = "delegated-readonly-v3"
    for row in rows:
        count = sum(s["worker"] == "delegate" for s in row["steps"])
        row["delegate_actions"] = {"read_file": count - 1, "summary": 1}

    def write():
        (tmp_path / "manifest.json").write_text(json.dumps(plan), encoding="utf-8")
        (tmp_path / "rows.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in reversed(rows)), encoding="utf-8"
        )
        return source, tmp_path

    return plan, rows, write


def test_compares_by_id_not_order_and_counts_only_tool_free_closures(comparison, pair, capsys):
    plan, rows, write = pair
    row = next(
        r
        for r in rows
        if r["case_id"] == "event-replay" and r["round"] == 1 and r["arm"] == "adaptive"
    )
    step = deepcopy(row["steps"][-2])
    step["index"] += 1
    row["steps"][-1]["index"] += 1
    row["steps"].insert(-1, step)
    row.update(
        status="success",
        verdict="passed",
        exact_answer=True,
        delegate_evidence=True,
        delegate_complexity=step["delegate_complexity"],
    )
    row["delegate_actions"] = {"glob": 3, "read_file": 3, "summary": 1, "summary_only_steps": 1}
    row["provider_attempts"] += len(step["calls"])
    row["cost_usd"] += step["cost_usd"]
    plan["attempts"] += len(step["calls"])
    plan["standard_usd"] += step["cost_usd"]
    # Exercise a regression in the other direction while the arm total stays fixed.
    lost = next(r for r in rows if r["case_id"] == "catalog-lookup" and r["arm"] == "adaptive")
    lost.update(status="failed", verdict="incorrect_answer", exact_answer=False)
    old, new = write()
    comparison.main([str(old), str(new)])
    text = capsys.readouterr().out
    assert "20/24 → 20/24 | 3 → 2" in text
    assert "| 1 | 1 | 1 | 1/1 |" in text
    assert "event-replay | 1 | 自适应路由 | 委派证据不完整 → 成功 | 1" in text
    assert "catalog-lookup | 1 | 自适应路由 | 成功 → 答案不匹配 | 0" in text
    assert "0.00754 → 0.00754 | 13.91 → 13.91" in text
    assert "+25.7%" in text
    target = new / "comparison.md"
    comparison.main([str(old), str(new), "--output", str(target)])
    assert target.read_text(encoding="utf-8") == text


@pytest.mark.parametrize(
    "edit",
    [
        lambda p, r: p["cases"][0].update(sha256="0" * 64),
        lambda p, r: p["models"].update(weak="different"),
        lambda p, r: p.update(workers=1),
        lambda p, r: p.update(temperature=0.5),
        lambda p, r: p.update(max_calls_per_trial=16),
        lambda p, r: p.update(stop_reason="budget_exhausted"),
        lambda p, r: p.update(standard_usd=0),
        lambda p, r: r.pop(),
        lambda p, r: r.__setitem__(0, r[1]),
        lambda p, r: r[0].pop("round"),
        lambda p, r: r[0].pop("delegate_actions"),
        lambda p, r: r[0]["delegate_actions"].update(summary_only_steps=1),
        lambda p, r: r[0]["steps"][0].update(requested_route="strong"),
        lambda p, r: r[0].update(verdict="call_limit", status="failed"),
        lambda p, r: r[0].update(elapsed_ms=0),
        lambda p, r: r[0].update(cost_usd=None),
    ],
)
def test_rejects_unmatched_or_unusable_trials(comparison, pair, edit):
    plan, rows, write = pair
    edit(plan, rows)
    with pytest.raises(ValueError):
        comparison.compare(*write())


def test_never_overwrites_original_records(comparison, pair):
    _, _, write = pair
    old, new = write()
    path = new / "rows.jsonl"
    original = path.read_bytes()
    with pytest.raises(SystemExit):
        comparison.main([str(old), str(new), "--output", str(path)])
    assert path.read_bytes() == original
