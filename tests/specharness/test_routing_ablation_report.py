"""Matched task-routing metrics from local records only."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def report(monkeypatch):
    bench = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
    monkeypatch.syspath_prepend(str(bench))
    return importlib.import_module("report_routing_ablation")


def test_recorded_rehearsal_reproduces_published_results(report, tmp_path):
    folder = Path(report.__file__).parent / "recorded" / "2026-12-19" / "routing-scripted"
    for name in ("plan.json", "runs.jsonl", "ledger.jsonl"):
        (tmp_path / name).write_bytes((folder / name).read_bytes())
    result = report.write_report(tmp_path)
    assert result["source"] == "scripted"
    assert result["coverage"]["complete_triplets"] == 12
    for name in ("report.md", "report.json"):
        expected = (folder / name).read_text(encoding="utf-8")
        assert (tmp_path / name).read_text(encoding="utf-8") == expected


def _row(case, number, arm):
    price = {"off": 0.01, "local": 0.02, "llm": 0.03}[arm]
    passed = arm == "local" or (arm == "off" and number == 1)
    calls = []
    assessment = None
    role = "weak" if arm == "off" else "strong"
    if arm != "off":
        fallback = arm == "llm" and number == 2
        assessment = {"source": "fallback" if fallback else arm, "initial_route": role}
    if arm == "llm":
        calls.append({"role": "weak", "phase": "classify", "cost_usd": 0.001})
    calls.append({"role": role, "phase": "direct", "cost_usd": price})
    total = sum(c["cost_usd"] for c in calls)
    step = {"task_assessment": assessment, "calls": calls, "cost_usd": total}
    return {
        "source": "scripted",
        "case": case,
        "round": number,
        "arm": arm,
        "task_type": "migration" if case == "move" else "repair",
        "success": passed,
        "tests_run": 2,
        "tests_passed": 2 if passed else 1,
        "stop_reason": "completed" if passed else "tests_failed",
        "elapsed_s": number + price * 100,
        "detail": {"steps": [step], "cost_usd": total},
        "provider_estimate_usd": total / 2,
    }


def _write(folder, rows, **options):
    plan = {
        "source": "scripted",
        "suite": "task-routing-v1",
        "arms": ["off", "local", "llm"],
        "cases": ["move", "fix"],
        "task_types": {"move": "migration", "fix": "repair"},
        "rounds": 2,
        "expected_trials": 12,
        **options,
    }
    (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (folder / "runs.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")


def test_only_complete_triplets_contribute_and_failures_cost_money(report, tmp_path):
    runs = [_row("move", n, arm) for n in (1, 2) for arm in reversed(report.ARMS)]
    runs += [_row("fix", 1, "off"), _row("fix", 2, "local"), _row("fix", 2, "llm")]
    _write(tmp_path, runs)
    result = report.write_report(tmp_path)
    assert result == json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "SCRIPTED REHEARSAL" in md and "Incomplete run" in md
    assert "| move | 2 | weak / fail | strong / pass | strong / fail |" in md
    assert result["coverage"]["recorded_trials"] == 9
    assert result["coverage"]["complete_triplets"] == 2
    assert result["by_type"]["repair"]["arms"]["off"]["success_rate"] is None
    off = result["arms"]["off"]
    assert off["success_rate"] == 0.5
    assert off["standard_usd_per_success"] == pytest.approx(0.02)
    assert off["after_cache_usd_per_success"] == pytest.approx(0.01)
    assert off["mean_elapsed_s"] == 2.5
    llm = result["arms"]["llm"]
    assert llm["success_rate"] == 0 and llm["standard_usd_per_success"] is None
    assert llm["classifier_calls"] == 2 and llm["fallback_calls"] == 1
    assert llm["classifier_usd"] == 0.002 and llm["fallback_usd"] == 0.001
    assert llm["standard_usd"] == pytest.approx(0.062)
    assert llm["first_executor"] == {"strong": 2}
    pair = result["comparisons"]["local_vs_off"]
    assert pair["left_only"] == pair["both_passed"] == 1
    assert pair["delta_mean_elapsed_s"] == 1 and pair["delta_success_rate"] == 0.5
    assert result["comparisons"]["llm_vs_local"]["delta_standard_usd_per_success"] is None


def test_complex_results_exclude_controls(report, tmp_path):
    rows = [_row(case, 1, arm) for case in ("move", "fix") for arm in report.ARMS]
    for row in rows:
        if row["case"] == "fix":
            row["task_type"] = "control"
            row["elapsed_s"] = 0.1
    _write(tmp_path, rows, task_types={"move": "migration", "fix": "control"})
    result = report.write_report(tmp_path)
    assert result["arms"]["off"]["trials"] == 2
    assert result["complex_tasks"]["arms"]["off"]["trials"] == 1
    assert result["complex_tasks"]["arms"]["off"]["mean_elapsed_s"] == 2
    assert result["outcomes"][1]["arms"]["off"]["elapsed_s"] == 0.1
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "| Complex | local / off |" in md and "| Control | llm / local |" in md


def test_ignore_auxiliary_calls_for_first_executor_only(report, tmp_path):
    runs = [_row("move", 1, arm) for arm in report.ARMS]
    for row in runs:
        row["source"] = "live"
        detail = row["detail"]
        detail["steps"][0]["task_request"] = row["arm"] != "off"
        detail["steps"].insert(
            0,
            {
                "task_request": False,
                "calls": [{"role": "weak", "phase": "draft", "cost_usd": 0.01}],
                "cost_usd": 0.01,
            },
        )
        detail["cost_usd"] += 0.01
    runs[1]["detail"]["steps"][1]["route"] = "review"
    runs[2]["detail"]["steps"][1]["calls"][0]["cost_usd"] = None
    runs[2]["provider_estimate_usd"] = None
    _write(tmp_path, runs, source="live")
    arms = report.write_report(tmp_path)["arms"]
    assert arms["off"]["first_executor"] == {"unknown": 1}
    assert arms["local"]["first_executor"] == {"strong": 1}
    assert arms["local"]["standard_usd"] == pytest.approx(0.03)
    assert arms["llm"]["classifier_usd"] is None
    assert arms["llm"]["standard_usd"] is None
    assert arms["llm"]["after_cache_usd"] is None
    assert "SCRIPTED" not in (tmp_path / "report.md").read_text(encoding="utf-8")


def test_empty_run_is_not_a_zero_pass_rate(report, tmp_path):
    _write(tmp_path, [], stop_reason="budget_exhausted", unresolved_upper_usd=0.125)
    data = report.write_report(tmp_path)
    assert data["arms"]["off"]["standard_usd"] is None
    assert data["arms"]["off"]["success_rate"] is None
    assert data["coverage"]["stop_reason"] == "budget_exhausted"
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "No matched results" in md and "budget_exhausted" in md and "0.1250000 USD" in md


def test_rows_must_belong_to_this_run_and_use_the_declared_source(report, tmp_path):
    row = _row("move", 1, "local")
    for invalid in [row, {**row, "study_id": "other"}]:
        _write(tmp_path, [invalid], study_id="trial")
        with pytest.raises(ValueError, match="plan"):
            report.summarize(tmp_path)
    row["study_id"] = "trial"
    del row["source"]
    _write(tmp_path, [row], study_id="trial")
    with pytest.raises(ValueError, match="plan"):
        report.summarize(tmp_path)


@pytest.fixture
def recorded(tmp_path):
    row = _row("move", 1, "local")
    identity = dict(study_id="trial", source="scripted", session_id="move--r1--local")
    row.update(identity, provider_attempts=1)
    step = row["detail"]["steps"][0]
    step["index"] = 1
    step["calls"][0].update(input_tokens=8000, output_tokens=500)
    receipt = dict(
        **identity,
        case_id="move",
        round=1,
        arm="local",
        step=1,
        role="strong",
        input_tokens=8000,
        cached_tokens=5000,
        output_tokens=500,
        standard_usd=0.02,
        estimate_usd=0.0125,
    )
    row["provider_estimate_usd"] = receipt["estimate_usd"]

    def save(*receipts):
        _write(
            tmp_path,
            [row],
            study_id="trial",
            usd_per_million={"strong": {"input": 2, "cached": 0.5, "output": 8}},
        )
        (tmp_path / "ledger.jsonl").write_text("\n".join(map(json.dumps, receipts)))

    return row, receipt, save


def test_reconcile_only_finished_sessions_and_ignore_failed_retries(report, tmp_path, recorded):
    row, receipt, save = recorded
    save({**receipt, "error": "ReadTimeout"}, receipt, {**receipt, "session_id": "move--r1--off"})
    data = report.summarize(tmp_path)
    assert data["study_id"] == "trial" and data["coverage"]["recorded_trials"] == 1
    assert data["coverage"]["complete_triplets"] == 0
    for invalid in [(), (receipt, receipt)]:
        save(*invalid)
        with pytest.raises(ValueError, match="attempts"):
            report.summarize(tmp_path)
    for field, value in [
        ("provider_attempts", 2),
        ("session_id", "wrong"),
        ("provider_estimate_usd", 0.03),
    ]:
        original = row[field]
        row[field] = value
        save(receipt)
        with pytest.raises(ValueError):
            report.summarize(tmp_path)
        row[field] = original


@pytest.mark.parametrize(
    "field, value",
    [
        ("role", "weak"),
        ("cached_tokens", 4000),
        ("input_tokens", 7999),
        ("output_tokens", 501),
        ("arm", "off"),
        ("study_id", "other"),
        ("step", 2),
        ("estimate_usd", 0.01),
        ("standard_usd", 0.018),
    ],
)
def test_mismatched_ledger_rejected(report, tmp_path, recorded, field, value):
    _, receipt, save = recorded
    save({**receipt, field: value})
    with pytest.raises(ValueError, match="Receipt"):
        report.summarize(tmp_path)


@pytest.mark.parametrize(
    "invalid",
    [
        {"arm": "adaptive"},
        {"round": True},
        {"round": 3},
        {"case": "outside"},
        {"source": "live"},
        {"tests_passed": 1},
        {"stop_reason": "call_limit"},
        {"provider_estimate_usd": -1},
        {"elapsed_s": float("nan")},
    ],
)
def test_invalid_trial_rejected(report, tmp_path, invalid):
    _write(tmp_path, [{**_row("move", 1, "local"), **invalid}])
    with pytest.raises(ValueError):
        report.write_report(tmp_path)


def test_inconsistent_receipts_rejected(report, tmp_path):
    row = _row("move", 1, "llm")
    _write(tmp_path, [row, row])
    with pytest.raises(ValueError, match="Duplicate"):
        report.summarize(tmp_path)
    row["detail"]["cost_usd"] = 0
    _write(tmp_path, [row])
    with pytest.raises(ValueError, match="Cost"):
        report.summarize(tmp_path)
    row["detail"]["steps"][0]["calls"].pop(0)
    _write(tmp_path, [row])
    with pytest.raises(ValueError, match="Classifier"):
        report.summarize(tmp_path)
