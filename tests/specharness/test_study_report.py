"""Protect aligned study denominators and evidence-backed diagnoses."""

import json

import pytest

from specharness import study_report


def manifest(*, rounds=1):
    return {
        "suite": "local-test",
        "rounds": rounds,
        "arms": list(study_report.ARMS),
        "scope": "demo",
        "source": "injected_completions",
        "cases": [
            {"id": "lookup-one", "category": "lookup", "complexity": "routine"},
            {"id": "policy-one", "category": "policy", "complexity": "critical"},
        ],
    }


def trial(
    arm,
    case_id="lookup-one",
    *,
    number=1,
    verdict="passed",
    cost=0.001,
    elapsed=30,
    call_status="ok",
    reply=True,
    evidence=True,
):
    complexity = "routine" if case_id == "lookup-one" else "critical"
    request = {
        "fixed_agent": "weak" if complexity == "routine" else "strong",
        "weak_only": "weak",
        "strong_only": "strong",
        "adaptive": "auto",
    }[arm]
    actual = request if request != "auto" else "weak"
    return {
        "arm": arm,
        "case_id": case_id,
        "category": case_id.split("-")[0],
        "round": number,
        "session_id": case_id,
        "scenario_complexity": complexity,
        "status": "success" if verdict == "passed" else "failed",
        "verdict": verdict,
        "exact_answer": verdict == "passed",
        "delegate_evidence": evidence,
        "answer_valid": reply,
        "elapsed_ms": elapsed,
        "cost_usd": cost,
        "provider_attempts": 1,
        "steps": [
            {
                "index": 1,
                "worker": "delegate",
                "delegate_id": 1,
                "delegate_complexity": complexity,
                "route": actual,
                "requested_route": request,
                "cost_usd": cost,
                "status": "completed" if call_status == "ok" else "failed",
                "calls": [
                    {
                        "role": actual,
                        "phase": "test",
                        "attempt": 1,
                        "status": call_status,
                        "input_tokens": 1000,
                        "output_tokens": 20,
                        "cost_usd": cost,
                    }
                ],
            }
        ],
    }


def test_withheld_rows_and_pair_subsets():
    rows = [
        trial("adaptive", cost=0.004, elapsed=10),
        trial("fixed_agent", cost=0.008, elapsed=20),
        trial("strong_only", cost=None),
        trial("adaptive", "policy-one", number=2, verdict="incorrect_answer", cost=0.006),
        trial("fixed_agent", "policy-one", number=2, cost=0.014, elapsed=None),
        trial("adaptive", "lookup-one", number=2),
        trial("fixed_agent", "policy-one", number=1),
    ]
    report = study_report.build_report(manifest(rounds=2), reversed(rows))
    assert report["scope"] == "demo"
    assert report["source"] == "injected_completions"
    assert report["case_count"] == 4
    assert report["study"]["expected_trials"] == 16
    assert report["study"]["recorded_trials"] == 7
    fixed = report["paired_vs_fixed"]["adaptive"]
    assert fixed["success_case_ids"] == ["lookup-one-r1", "policy-one-r2"]
    assert fixed["elapsed_case_ids"] == ["lookup-one-r1"]
    assert fixed["cost_case_ids"] == ["lookup-one-r1", "policy-one-r2"]
    assert fixed["arm_cost_per_success_usd"] == pytest.approx(0.010)
    assert fixed["baseline_cost_per_success_usd"] == pytest.approx(0.011)
    assert fixed["success_rate_delta"] == -0.5
    assert fixed["success_rate_preserved"] is None
    assert fixed["outcome_case_ids"]["baseline_only_success"] == ["policy-one-r2"]
    assert fixed["failure_cost"]["arm"]["failed_trials"] == 1
    assert fixed["mean_elapsed_reduction_rate"] == 0.5
    assert report["paired_vs_strong"]["adaptive"]["cost_pairs"] == 0
    assert report["groups"]["weak_only"]["diagnoses"] == {"missing_trial": 4}
    assert report["categories"]["policy"]["adaptive_vs_fixed"]["success_pairs"] == 1
    assert any(
        row["requested"] == "auto" and row["route"] == "weak" for row in report["route_breakdown"]
    )


@pytest.mark.parametrize(
    ("changes", "diagnosis"),
    [
        ({"verdict": "missing_delegate_evidence", "evidence": False}, "incomplete_evidence"),
        ({"verdict": "incorrect_answer", "reply": False}, "invalid_reply"),
        ({"verdict": "incorrect_answer"}, "answer_mismatch"),
        ({"verdict": "turn_error", "call_status": "error"}, "service_failure"),
        ({"verdict": "turn_error", "call_status": "invalid"}, "invalid_reply"),
        ({"verdict": "turn_error"}, "turn_error"),
        ({"verdict": "call_limit"}, "call_limit"),
        ({"verdict": "budget_exhausted"}, "budget_exhausted"),
    ],
)
def test_diagnosis(changes, diagnosis):
    rows = [trial("fixed_agent"), trial("adaptive", **changes)]
    report = study_report.build_report(manifest(), rows)
    measured = report["cases"][0]["arms"]["adaptive"]
    paired = report["paired_vs_fixed"]["adaptive"]
    assert measured["diagnosis"] == diagnosis
    assert paired["success_pairs"] == (changes["verdict"] != "budget_exhausted")
    assert paired["arm_success_rate"] in (0, None)


def test_costs_require_all_provider_calls_and_policy_receipts():
    adaptive = trial("adaptive")
    adaptive["provider_attempts"] = 2
    fixed = trial("fixed_agent")
    weak = trial("weak_only")
    weak["steps"][0]["requested_route"] = "auto"
    report = study_report.build_report(manifest(), [adaptive, fixed, weak])
    assert report["cases"][0]["arms"]["adaptive"]["pricing_complete"] is False
    assert report["paired_vs_fixed"]["adaptive"]["cost_pairs"] == 0
    assert report["paired_vs_fixed"]["weak_only"]["success_pairs"] == 0
    assert report["cases"][0]["arms"]["weak_only"]["diagnosis"] == "route_mismatch"


def test_duplicate_unmatched_and_inconsistent_rows():
    row = trial("adaptive")
    with pytest.raises(ValueError, match="重复试次"):
        study_report.build_report(manifest(), [row, row])
    with pytest.raises(ValueError, match="未在清单"):
        study_report.build_report(manifest(), [{**row, "round": 2}])
    with pytest.raises(ValueError, match="分类"):
        study_report.build_report(manifest(), [{**row, "category": "other"}])
    with pytest.raises(ValueError, match="费用"):
        study_report.build_report(manifest(), [{**row, "cost_usd": 1}])


def test_offline_command_writes_markdown_and_json(tmp_path):
    source = tmp_path / "manifest.json"
    rows = tmp_path / "rows.jsonl"
    report = tmp_path / "report.json"
    markdown = tmp_path / "report.md"
    source.write_text(json.dumps(manifest()), encoding="utf-8")
    rows.write_text(
        "\n".join(map(json.dumps, [trial("adaptive"), trial("fixed_agent")])), encoding="utf-8"
    )
    assert (
        study_report.main(
            [
                str(source),
                str(rows),
                "--json-output",
                str(report),
                "--markdown-output",
                str(markdown),
            ]
        )
        == 0
    )
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["paired_vs_fixed"]["adaptive"]["success_pairs"] == 1
    text = markdown.read_text(encoding="utf-8")
    assert "缺少试次记录" in text
    assert "子 Agent 固定选模" in text
    assert "小样本" in text
