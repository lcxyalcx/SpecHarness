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
    call_cost = cost / 4 if cost is not None else None
    steps = []
    for index, worker in enumerate(("parent", "delegate", "delegate", "parent"), start=1):
        child = worker == "delegate"
        requested = "auto" if arm == "fixed_agent" and not child else request
        actual = requested if requested != "auto" else "weak"
        result = call_status if index == 4 else "ok"
        steps.append(
            {
                "index": index,
                "worker": worker,
                "delegate_id": 1 if child else None,
                "delegate_complexity": complexity if child else None,
                "route": actual,
                "requested_route": requested,
                "status": "completed" if result == "ok" else "failed",
                "calls": [
                    {
                        "role": actual,
                        "phase": "direct" if actual == "strong" else "draft",
                        "attempt": 1,
                        "status": result,
                        "input_tokens": 1000,
                        "output_tokens": 20,
                        "cost_usd": call_cost,
                    }
                ],
            }
        )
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
        "delegate_complexity": complexity if evidence else None,
        "answer_valid": reply,
        "elapsed_ms": elapsed,
        "cost_usd": cost,
        "provider_attempts": len(steps),
        "steps": steps,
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
        (
            {"verdict": "turn_error", "call_status": "error", "reply": False, "evidence": False},
            "service_failure",
        ),
        (
            {"verdict": "turn_error", "call_status": "invalid", "reply": False, "evidence": False},
            "invalid_reply",
        ),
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


@pytest.mark.parametrize(
    "steps_kept",
    [
        (0, 3),  # No evidence from a child.
        (1, 2, 3),  # No parent dispatch.
        (0, 1, 2),  # No parent answer.
        (0, 1, 3),  # No complete evidence-bearing child turn.
    ],
)
def test_success_requires_parent_and_delegate_receipts(steps_kept):
    fixed = trial("fixed_agent")
    fixed["steps"] = [fixed["steps"][index] for index in steps_kept]
    for index, step in enumerate(fixed["steps"], start=1):
        step["index"] = index
    calls = [call for step in fixed["steps"] for call in step["calls"]]
    fixed.update(provider_attempts=len(calls), cost_usd=sum(call["cost_usd"] for call in calls))
    report = study_report.build_report(manifest(), [trial("adaptive"), fixed])
    measured = report["cases"][0]["arms"]["fixed_agent"]
    assert measured["diagnosis"] == "incomplete_evidence" and measured["issue"]
    comparison = report["paired_vs_fixed"]["adaptive"]
    assert comparison["success_pairs"] == 0
    assert comparison["outcome_counts"]["both_success"] == 0


@pytest.mark.parametrize("tampered_receipt", ["review_only", "another_child", "repeated_index"])
def test_child_generation_receipts_must_form_one_complete_turn(tampered_receipt):
    fixed = trial("fixed_agent")
    first, last = fixed["steps"][1:3]
    if tampered_receipt == "review_only":
        first["calls"][0]["phase"] = "review"
    elif tampered_receipt == "another_child":
        last["delegate_id"] = 2
    else:
        last["index"] = first["index"]
    report = study_report.build_report(manifest(), [trial("adaptive"), fixed])
    assert report["paired_vs_fixed"]["adaptive"]["success_pairs"] == 0


def test_fixed_child_cannot_change_complexity_and_requested_route():
    fixed = trial("fixed_agent")
    last_child = fixed["steps"][2]
    last_child.update(delegate_complexity="critical", requested_route="strong", route="strong")
    last_child["calls"][0].update(role="strong", phase="direct")
    report = study_report.build_report(manifest(), [trial("adaptive"), fixed])
    assert report["cases"][0]["arms"]["fixed_agent"]["diagnosis"] == "route_mismatch"
    assert report["paired_vs_fixed"]["adaptive"]["success_pairs"] == 0


@pytest.mark.parametrize(
    "fields",
    [
        {"answer_valid": False},
        {"delegate_evidence": False},
        {"exact_answer": False},
        {"delegate_complexity": "critical"},
        {"verdict": "missing_delegate_evidence", "status": "failed"},
    ],
)
def test_claims_must_agree_with_verdict_and_receipts(fields):
    fixed = {**trial("fixed_agent"), **fields}
    report = study_report.build_report(manifest(), [trial("adaptive"), fixed])
    assert report["cases"][0]["arms"]["fixed_agent"]["issue"]
    assert report["paired_vs_fixed"]["adaptive"]["success_pairs"] == 0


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
