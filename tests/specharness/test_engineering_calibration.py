"""Frozen split, policy eligibility and proof validation without provider access."""

import importlib
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def calibration(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "benchmarks/specharness_live")
    )
    return importlib.import_module("engineering_calibration")


def _sample(transfer_misses):
    aligned = {arm: [] for arm in "FKLM"}
    cohorts = {}
    for split in ("original", "transfer"):
        groups = {}
        for arm in aligned:
            passed = arm in "LM" if split == "original" else arm != "M" or not transfer_misses
            aligned[arm].append(
                {"declared": True, "case": split, "hidden_run": 1, "hidden_passed": int(passed)}
            )
            groups[arm] = dict(
                true_successes=int(passed),
                effective_deliveries=int(passed),
                false_completions=int(not passed),
                withheld_passes=0,
                cost_per_effective_delivery_usd=0.1 if passed else None,
                p95_elapsed_s=10 if arm == "M" else 1,
                challenged=int(arm != "M"),
                action_count=5 if arm == "M" else 6,
            )
        cohorts[split] = {"tasks": [split], "groups": groups}
    return cohorts, aligned


def test_transfer_can_veto_but_never_choose_a_candidate(calibration):
    for misses in (True, False):
        data = _sample(misses)
        result = calibration.calibrate(*data, source="live", full=True)
        assert result["candidate"] == "M"
        assert result["advice"] == ("transfer_regression" if misses else "review_candidate")
        assert (
            result["versus_k"]["original"]["M"]["change"]["cost_per_effective_delivery_usd"] is None
        )
        assert result["versus_k"]["transfer"]["M"]["lost"] == int(misses)
        offline = calibration.calibrate(*data, source="scripted", full=True)
        assert offline["advice"] == "offline_rehearsal"
        pilot = calibration.calibrate(*data, source="live", full=False)
        assert pilot["advice"] == "pilot_only"


def test_quality_vetoes_a_matched_loss_even_if_aggregate_counts_improve(calibration):
    cohort = _sample(False)[0]["original"]
    cohort["tasks"] = ["a", "b", "c"]
    records = {
        arm: [
            dict(case=case, declared=True, hidden_passed=int(case in passes), hidden_run=1)
            for case in cohort["tasks"]
        ]
        for arm, passes in (("K", "a"), ("M", "bc"))
    }
    for arm, success in (("K", 1), ("M", 2)):
        cohort["groups"][arm].update(
            true_successes=success, effective_deliveries=success, false_completions=3 - success
        )
    score = calibration._compare(cohort, records, "M")
    assert score["gained"] == 2 and score["lost"] == 1 and not score["quality_guard"]


def test_reuse_requires_current_low_risk_multi_input_evidence(calibration):
    row = dict(
        arm="M",
        challenge_status="skipped",
        challenge_reason="covered",
        probe_runs=[],
        repairs=0,
        declared=True,
        actions={},
        coverage=dict(
            decision="reuse",
            reason="covered",
            inputs={"AC1": 2},
            probes=[],
            behaviors=[
                dict(
                    id="AC1",
                    behavior="B1",
                    examples=[1, 2],
                    risk="low",
                    status="passed",
                    targeted=False,
                )
            ],
        ),
    )
    calibration.validate_coverage(row)
    with pytest.raises(ValueError, match="frozen script"):
        calibration.validate_coverage(
            row, script=[("amount", "low", [1, 2], None), ("refund", "high", [], None)]
        )
    for change in [
        {"arm": "L"},
        {"repairs": 1},
        {"challenge_reason": "not_reached"},
        {"actions": {"challenge": 1}},
    ]:
        with pytest.raises(ValueError):
            calibration.validate_coverage({**row, **change})
    for change in [
        {"status": "pending"},
        {"risk": "high"},
        {"examples": [1]},
        {"examples": [1, 1]},
        {"targeted": True},
    ]:
        bad = deepcopy(row)
        bad["coverage"]["behaviors"][0].update(change)
        with pytest.raises(ValueError):
            calibration.validate_coverage(bad)
    row["coverage"]["inputs"]["AC1"] = 1
    with pytest.raises(ValueError):
        calibration.validate_coverage(row)


def test_bad_scripted_plan_cannot_be_counted_as_a_model_failure(calibration, monkeypatch):
    eng = importlib.import_module("run_engineering_study")
    monkeypatch.setattr(eng, "plan", lambda case: [])
    with pytest.raises(ValueError, match="scripted challenge"):
        eng.trial("wb-read-pages", "L")
