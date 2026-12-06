from specharness import lab


def test_lab_runs_three_arms_and_reports_actual_delivered_actions():
    report = lab.run()
    assert report["source"] == "scripted_local_fixtures"
    assert report["scope"] == "demo"
    assert report["lab_targets"]["status"] == "not_applicable"
    assert report["groups"]["weak_only"]["successful_tasks"] == 2
    assert report["groups"]["adaptive"]["successful_tasks"] == report["case_count"] == 5
    assert report["groups"]["strong_only"]["successful_tasks"] == 5
    assert report["paired_vs_strong"]["adaptive"]["cost_pairs"] == 5

    adaptive = {scenario: arms["adaptive"] for scenario, arms in report["trajectories"].items()}
    assert {
        name: [step["route"] for step in detail["steps"]] for name, detail in adaptive.items()
    } == {
        "read-only": ["weak", "weak"],
        "review-accept": ["review", "weak"],
        "argument-repair": ["review", "weak"],
        "review-handoff": ["strong", "weak"],
        "failure-escalation": ["weak", "weak", "strong", "weak"],
    }
    handoff = adaptive["review-handoff"]
    assert handoff["actions"] == ["read_file"]
    assert handoff["steps"][0]["reason"] == "verifier requested strong takeover"
    assert [call["phase"] for call in handoff["steps"][0]["calls"]] == [
        "draft",
        "review",
        "fallback",
    ]
    assert adaptive["argument-repair"]["actions"] == ["record_value"]
