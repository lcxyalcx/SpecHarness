import json

import pytest

from specharness import compare, lab


def records(rows):
    manifest, sessions = {"cases": []}, {}
    for case_id, adaptive, strong in rows:
        case = {"id": case_id}
        for arm, request, trial in (
            ("adaptive", "auto", adaptive),
            ("strong_only", "strong", strong),
        ):
            sid = case[arm] = f"{case_id}-{arm}"
            if trial is None:
                continue
            outcome, elapsed, costs = trial
            sessions[sid] = {
                "id": sid,
                "status": outcome,
                "elapsed_ms": elapsed,
                "steps": [
                    {
                        "requested_route": request,
                        "route": "strong",
                        "calls": [{"role": "strong"}],
                        "cost_usd": price,
                        "accepted_segments": 0,
                        "reviewed_segments": 0,
                    }
                    for price in costs
                ],
            }
        manifest["cases"].append(case)
    return manifest, sessions


def test_paired_cli_preserves_existing_gate_and_exposes_outlier(tmp_path, monkeypatch, capsys):
    rows = [
        ("arm-win", ("success", 10, [1]), ("failed", 10, [4])),
        ("baseline-win", ("failed", 10, [2]), ("success", 20, [3])),
        ("both-success", ("success", 10, [1]), ("success", 10, [3])),
        ("both-fail", ("failed", 10, [2]), ("failed", 160, [4])),
    ]
    manifest, sessions = records(rows)
    path = tmp_path / "pairs.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(compare, "get_session", lambda _url, _scope, sid: sessions.get(sid))

    assert compare.main([str(path), "--json", "--require-improvement"]) == 0
    report = json.loads(capsys.readouterr().out)
    p = report["paired_vs_strong"]["adaptive"]
    assert report["lab_targets"]["status"] == "failed"
    assert p["success_rate_preserved"] is True
    assert p["outcome_counts"] == {
        "arm_only_success": 1,
        "strong_only_success": 1,
        "both_success": 1,
        "both_failed": 1,
    }
    assert p["outcome_case_ids"]["strong_only_success"] == ["baseline-win"]
    assert p["outcome_case_ids"]["both_failed"] == ["both-fail"]
    assert p["arm_success_rate"] == p["strong_success_rate"] == 0.5
    assert p["mean_elapsed_reduction_rate"] == pytest.approx(0.8)
    assert p["arm_median_elapsed_ms"] == 10
    assert p["strong_median_elapsed_ms"] == 15
    assert p["median_paired_elapsed_reduction_rate"] == pytest.approx(0.25)
    assert p["elapsed_both_success"]["elapsed_case_ids"] == ["both-success"]
    assert p["elapsed_both_success"]["mean_elapsed_reduction_rate"] == 0
    assert p["elapsed_sensitivity"] == {
        "slowest_case_id": "both-fail",
        "remaining_pairs": 3,
        "mean_elapsed_reduction_without_slowest_rate": pytest.approx(0.25),
        "leave_one_out_min_reduction_rate": pytest.approx(0.25),
        "leave_one_out_max_reduction_rate": pytest.approx(1 - 30 / 190),
    }
    assert p["arm_cost_per_success_usd"] == 3
    assert p["strong_cost_per_success_usd"] == 7
    assert p["failure_cost"]["arm"] == {
        "failed_trials": 2,
        "total_usd": 4,
        "mean_per_failed_trial_usd": 2,
        "share_of_total_cost": pytest.approx(2 / 3),
    }
    assert p["failure_cost"]["strong"]["total_usd"] == 8

    assert compare.main([str(path), "--require-lab-targets"]) == 1
    output = capsys.readouterr().out
    assert "Wins 1, losses 1, both passed 1, both failed 1" in output
    assert "Median time reduction across pairs 25.00%" in output
    assert "without the slowest pair both-fail" in output
    assert "Cost of failed tasks $4 vs $8" in output


def test_coverage_distinguishes_zero_missing_open_and_failed_trials():
    manifest, sessions = records(
        [
            ("incomplete", ("failed", 0, [0, None]), ("success", 3, [1])),
            ("free", ("failed", 4, [0]), ("failed", 4, [0])),
            ("open", ("open", 5, [1]), ("success", 5, [1])),
            ("missing", ("success", 2, [1]), None),
        ]
    )
    report = compare.compare(manifest, sessions.get)
    p = report["paired_vs_strong"]["adaptive"]
    assert report["adaptive_goal"]["status"] == report["lab_targets"]["status"] == "incomplete"
    assert p["success_case_ids"] == ["incomplete", "free"]
    assert p["success_rate_delta"] == -0.5
    assert p["success_rate_preserved"] is None
    assert p["cost_case_ids"] == p["elapsed_case_ids"] == ["free"]
    assert p["elapsed_sensitivity"] is None
    assert p["arm_median_elapsed_ms"] == 4
    assert p["pricing_coverage"]["complete_pair_rate"] == 0.5
    assert p["pricing_coverage"]["arm"]["price_coverage"] == pytest.approx(2 / 3)
    assert p["pricing_coverage"]["strong"]["fully_priced_tasks"] == 2
    assert p["pricing_coverage"]["arm"]["failed"] == {
        "tasks": 2,
        "fully_priced_tasks": 1,
        "steps": 3,
        "priced_steps": 2,
        "price_coverage": pytest.approx(2 / 3),
    }
    assert p["cost_savings_usd"] == 0
    assert p["arm_cost_per_success_usd"] is p["strong_cost_per_success_usd"] is None
    assert p["failure_cost"]["arm"] == {
        "failed_trials": 1,
        "total_usd": 0,
        "mean_per_failed_trial_usd": 0,
        "share_of_total_cost": None,
    }


def test_outcome_only_and_empty_comparisons_have_no_unmeasured_totals():
    manifest, sessions = records(
        [("unmeasured", ("failed", float("nan"), [None]), ("success", 4, [0]))]
    )
    report = compare.compare(manifest, sessions.get)
    p = report["paired_vs_strong"]["adaptive"]
    assert p["success_rate_preserved"] is False
    assert p["cost_savings_usd"] is p["median_paired_elapsed_reduction_rate"] is None
    assert p["failure_cost"]["arm"]["total_usd"] is None
    assert p["pricing_coverage"]["complete_pair_rate"] == 0
    assert p["pricing_coverage"]["arm"]["price_coverage"] == 0
    assert p["elapsed_both_success"]["mean_elapsed_reduction_rate"] is None
    empty = report["paired_vs_strong"]["weak_only"]
    assert set(empty["outcome_counts"].values()) == {0}
    assert empty["arm_success_rate"] is empty["success_rate_preserved"] is None
    assert empty["pricing_coverage"]["complete_pair_rate"] is None
    assert empty["pricing_coverage"]["arm"]["price_coverage"] is None
    json.dumps(report, allow_nan=False)


def test_slowest_pair_tie_is_stable_across_manifest_order():
    rows = [
        ("b", ("success", 20, [1]), ("success", 5, [1])),
        ("a", ("success", 5, [1]), ("success", 20, [1])),
    ]
    for order in (rows, rows[::-1]):
        manifest, sessions = records(order)
        p = compare.compare(manifest, sessions.get)["paired_vs_strong"]["adaptive"]
        assert p["elapsed_sensitivity"] == {
            "slowest_case_id": "a",
            "remaining_pairs": 1,
            "mean_elapsed_reduction_without_slowest_rate": -3,
            "leave_one_out_min_reduction_rate": -3,
            "leave_one_out_max_reduction_rate": 0.75,
        }


def test_offline_lab_outputs_demo_provenance(capsys):
    assert lab.main(["--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["scope"] == "demo"
    assert report["source"] == "scripted_local_fixtures"
    assert report["lab_targets"]["status"] == "not_applicable"
    assert report["paired_vs_strong"]["adaptive"]["outcome_counts"]["both_success"] == 5
    output = compare.render(report)
    assert "Offline demo." in output
    assert "Adaptive goals (offline demo)" in output
