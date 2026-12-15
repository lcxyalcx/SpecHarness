"""Reconcile the checked-in study reports with their public, offline receipts."""

import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

import pytest

from specharness.study_report import build_report, render_markdown

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks" / "specharness_live"
RECORDED = BENCH / "recorded" / "2026-12-15"
STATIC = ROOT / "src" / "specharness" / "static"

CALL_FIELDS = set("attempt cost_usd input_tokens output_tokens phase role status".split())
STEP_FIELDS = set("calls cost_usd duration_ms index requested_route route status".split())
DELEGATE_STEP_FIELDS = STEP_FIELDS | {"worker", "delegate_id", "delegate_complexity"}
CODING_FIELDS = set(
    "arm case detail elapsed_s provider_attempts provider_estimate_usd session_id "
    "stop_reason success task_type tests_passed tests_run wall_elapsed_ms".split()
)
DELEGATED_FIELDS = set(
    "answer_valid arm call_phases case_id category cost_usd delegate_complexity delegate_evidence "
    "delegate_routes elapsed_ms exact_answer known_cost_usd provider_attempts "
    "provider_estimate_usd round scenario_complexity session_id status steps verdict".split()
)
RELEASED_RETRIES = {"ConnectError", "ConnectTimeout", "ProxyError", "http_429_rate_limit_exceeded"}
UNCERTAIN_RETRIES = {
    "ReadTimeout",
    "WriteTimeout",
    "ReadError",
    "WriteError",
    "RemoteProtocolError",
}
MILLION = Decimal(1_000_000)


def _json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _jsonl(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


def _money(value):
    assert type(value) in (int, float)
    amount = Decimal(str(value))
    assert amount.is_finite() and amount >= 0
    return amount


def _count(value):
    assert type(value) is int and value >= 0
    return value


def _key(row, coding, *, ledger=False):
    if coding:
        return (row["case_id"] if ledger else row["case"], row["arm"])
    return (row["case_id"], row["arm"], row["round"])


def _prices(plan, coding):
    common = {"weak": Decimal("0.10"), "strong": Decimal("0.50")}
    supplied = plan["usd_per_million" if coding else "price_per_million"]
    assert supplied.keys() == common.keys()
    result = {}
    for role, row in supplied.items():
        fallback = common[role] if coding else None
        cached = _money(row.get("cached", row.get("cached_input", fallback)))
        result[role] = (_money(row["input"]), cached, _money(row["output"]))
        assert cached <= result[role][0]
    return result


def _audit_ledger(plan, entries, coding):
    prices = _prices(plan, coding)
    identity = {"arm", "case_id", "role", "seq", "attempt_id"}
    identity |= {"session_id", "step"} if coding else {"round"}
    usage = {"input_tokens", "output_tokens", "cached_tokens", "estimate_usd", "standard_usd"}
    attempts, groups = defaultdict(list), defaultdict(list)
    for entry in sorted(entries, key=lambda row: row["seq"]):
        error = "error" in entry
        assert set(entry) == identity | ({"error", "reserved_usd"} if error else usage)
        assert entry["role"] in prices
        attempts[_count(entry["attempt_id"])].append(entry)
        if not error:
            tokens, cached, output = (
                _count(entry[name]) for name in ("input_tokens", "cached_tokens", "output_tokens")
            )
            assert cached <= tokens
            assert output <= plan["max_completion_tokens"]
            input_price, cached_price, output_price = prices[entry["role"]]
            standard = (tokens * input_price + output * output_price) / MILLION
            estimated = standard - cached * (input_price - cached_price) / MILLION
            assert _money(entry["standard_usd"]) == standard
            assert _money(entry["estimate_usd"]) == estimated
            groups[_key(entry, coding, ledger=True)].append(entry)
    assert sorted(_count(row["seq"]) for row in entries) == list(range(1, plan["http_posts"] + 1))
    assert sorted(attempts) == list(range(1, plan["attempts"] + 1))
    for chain in attempts.values():
        assert all(
            all(entry[key] == chain[0][key] for key in identity - {"seq"}) for entry in chain
        )
        assert all("error" in entry for entry in chain[:-1])
        assert "error" not in chain[-1]
    errors = [entry for entry in entries if "error" in entry]
    for entry in errors:
        assert entry["error"] in RELEASED_RETRIES | UNCERTAIN_RETRIES
        assert (_money(entry["reserved_usd"]) == 0) == (entry["error"] in RELEASED_RETRIES)
    assert (
        sum(entry["error"].startswith("http_429") for entry in errors) == plan["rate_limited_posts"]
    )
    for field in ("estimate_usd", "standard_usd"):
        assert sum(_money(entry[field]) for rows in groups.values() for entry in rows) == _money(
            plan[field]
        )
    reserved = sum(_money(entry["reserved_usd"]) for entry in errors)
    assert reserved == _money(plan["unresolved_upper_usd"])
    assert _money(plan["estimate_usd"]) + reserved <= _money(plan["limit_usd"])
    assert plan["stop_reason"] is None
    return groups


def _audit_trial(row, receipts, plan, coding):
    fields = set(row)
    if coding:
        assert fields == CODING_FIELDS
        assert set(row["detail"]) == {"steps", "known_cost_usd", "cost_usd"}
        steps = row["detail"]["steps"]
    else:
        assert fields in (DELEGATED_FIELDS, DELEGATED_FIELDS | {"delegate_actions"})
        steps = row["steps"]
        assert row["session_id"] == row["case_id"]
        assert row["call_phases"] == Counter(
            call["phase"] for step in steps for call in step["calls"]
        )
        assert row["delegate_routes"] == Counter(
            step["route"] for step in steps if step["worker"] == "delegate"
        )
        if plan["suite"] == "delegated-readonly-v3":
            actions = row["delegate_actions"]
            assert actions.keys() <= {"read_file", "glob", "summary", "other", "summary_only_steps"}
            child_steps = [step for step in steps if step["worker"] == "delegate"]
            assert all(_count(value) <= len(child_steps) for value in actions.values())
            assert sum(
                count for action, count in actions.items() if action != "summary_only_steps"
            ) == sum(step["status"] == "completed" for step in child_steps)
    all_calls = []
    for step in steps:
        assert set(step) == (STEP_FIELDS if coding else DELEGATE_STEP_FIELDS)
        for call in step["calls"]:
            assert set(call) == CALL_FIELDS
            if call["cost_usd"] is None:
                # The coding gateway can record a call rejected by the local per-trial cap.
                assert coding and row["stop_reason"] == "call_limit" and call["status"] == "error"
            else:
                all_calls.append((step["index"], call))
    assert 0 < row["provider_attempts"] == len(receipts) == len(all_calls)
    assert row["provider_attempts"] <= plan["max_calls_per_trial"]
    for (step, call), entry in zip(all_calls, receipts, strict=True):
        assert all(call[name] == entry[name] for name in ("role", "input_tokens", "output_tokens"))
        if coding:
            assert step == entry["step"]
            assert row["session_id"] == entry["session_id"]
        assert call["cost_usd"] == pytest.approx(entry["standard_usd"], abs=1e-12)
    expected = sum(_money(entry["estimate_usd"]) for entry in receipts)
    assert _money(row["provider_estimate_usd"]) == expected
    standard = sum(_money(entry["standard_usd"]) for entry in receipts)
    costs = row["detail"] if coding else row
    assert costs["known_cost_usd"] == pytest.approx(float(standard), abs=1e-12)
    if costs["cost_usd"] is None:
        assert coding and row["stop_reason"] == "call_limit"
    else:
        assert costs["cost_usd"] == pytest.approx(float(standard), abs=1e-12)


def _audit(folder, plan, rows, expected, *, coding=False):
    groups = _audit_ledger(plan, _jsonl(folder / "ledger.jsonl"), coding)
    assert len(rows) == plan["completed_trials"] == len(expected)
    assert {_key(row, coding) for row in rows} == groups.keys() == expected
    for row in rows:
        _audit_trial(row, groups[_key(row, coding)], plan, coding)


@pytest.mark.parametrize(
    ("name", "snapshot"),
    [("delegated", "delegated-study.json"), ("delegated-v3", "delegated-study-v3.json")],
)
def test_published_delegation_receipts(name, snapshot):
    folder = RECORDED / name
    if name != "delegated" and not folder.is_dir():
        pytest.skip("no published v3 study")
    plan = _json(folder / "manifest.json")
    rows = _jsonl(folder / "rows.jsonl")
    expected = {
        (case["id"], arm, number)
        for case in plan["cases"]
        for arm in plan["arms"]
        for number in range(1, plan["rounds"] + 1)
    }
    _audit(folder, plan, rows, expected)
    report = build_report(plan, rows)
    for arm, group in report["groups"].items():
        assert group["labeled_tasks"] == group["fully_priced_tasks"] == report["case_count"]
        assert group["successful_tasks"] == sum(
            row["arm"] == arm and row["status"] == "success" for row in rows
        )
    assert render_markdown(report) == (folder / "report.md").read_text(encoding="utf-8")
    assert report == _json(STATIC / snapshot)


def test_published_coding_receipts(monkeypatch):
    folder = RECORDED / "coding"
    monkeypatch.syspath_prepend(str(BENCH))
    from report_task_types import markdown, summarize
    from task_types import CASES

    plan = _json(folder / "plan.json")
    rows = _jsonl(folder / "runs.jsonl")
    _audit(
        folder,
        plan,
        rows,
        {(case, arm) for case in plan["cases"] for arm in plan["arms"]},
        coding=True,
    )
    report = summarize(folder)
    diagnostics = _json(folder / "failed-checks.json")
    failed = Counter()
    for check in diagnostics:
        assert set(check) == {"case", "arm", "outcome", "test"}
        assert check["outcome"] in {"FAIL", "ERROR"}
        assert check["test"].isidentifier() and check["test"].startswith("test_")
        assert f"def {check['test']}(" in CASES[check["case"]]["tests"]
        failed[check["case"], check["arm"]] += 1
    assert failed == {
        (row["case"], row["arm"]): row["tests_run"] - row["tests_passed"]
        for row in rows
        if not row["success"]
    }
    counts = Counter((row["task_type"], row["arm"], row["success"]) for row in rows)
    for task_type, block in report["by_type"].items():
        for arm, summary in block["arms"].items():
            assert summary["success"] == counts[task_type, arm, True]
            assert summary["runs"] == summary["success"] + counts[task_type, arm, False]
    assert report == _json(folder / "task-types.json")
    assert markdown(report) == (folder / "task-types.md").read_text(encoding="utf-8")
