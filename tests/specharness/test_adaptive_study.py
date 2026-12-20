"""Offline adaptive/strong pairing, mixed decision levels and report integrity."""

import importlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCHMARK))
    return importlib.import_module("run_adaptive_study")


def test_mixed_levels_and_pinned_routing(study, tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("The default study must not contact any model endpoint")

    monkeypatch.setattr("httpx.post", no_network)
    report = importlib.import_module("report_recovery_study")
    folder = tmp_path / "study"
    cases = ["transfer-currency", "wb-read-pages"]
    assert study.main([str(folder), "--cases", *cases, "--arms", "adaptive", "strong"]) == 0
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    assert plan["source"] == "scripted" and plan["suite"] == "adaptive-v1"
    assert plan["transfer_cases"] == cases[:1]
    assert plan["strategies"]["strong"] == dict(recovery_policy="adaptive", model_routing="strong")
    rows = [json.loads(line) for line in (folder / "runs.jsonl").read_text().splitlines()]
    assert [row["arm"] for row in rows] == ["adaptive", "strong", "strong", "adaptive"]
    result = report.summarize(folder, catalog=study.CATALOG)
    assert result == json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert report.markdown(result) == (folder / "report.md").read_text(encoding="utf-8")
    assert result["paired_trials"] == 4
    assert result["contrasts"]["adaptive to strong"]["both"] == 2
    for arm, group in result["groups"].items():
        assert group["levels"] == dict(base=0, challenge=1, coverage=1, pending=0)
        assert group["coverage"]["mapped"] == 1
        assert group["challenged"] == group["reasons"]["fix"] == 2
        assert (group["strong_calls"] == group["calls"]) == (arm == "strong")
        assert group["action_count"] == sum(group["actions"].values())

    def validate(row):
        report._validate(row, plan, study.CATALOG)

    # An altered role, fabricated decision or missing gate must not survive recomputation.
    bad = deepcopy(rows[1])
    bad["calls"][0]["phase"] = "review"
    with pytest.raises(ValueError, match="Strong-only"):
        validate(bad)
    for change in (
        dict(level="base", reasons=["simple"]),
        dict(level="pending", reasons=[]),
        dict(level="challenge", reasons=["scope", "fix"]),
        dict(preference="cost"),
    ):
        bad = deepcopy(rows[0])
        bad["adaptive"].update(change)
        with pytest.raises(ValueError, match="(?i)adaptive verification"):
            validate(bad)
    with pytest.raises(ValueError, match="Missing challenge"):
        validate({k: v for k, v in rows[0].items() if k != "probe_runs"})
    with pytest.raises(ValueError, match="Missing requirement coverage"):
        validate({k: v for k, v in rows[-1].items() if k != "coverage"})
    bad = deepcopy(rows[-1])
    bad["adaptive"]["reasons"].append("repairs")
    with pytest.raises(ValueError, match="first challenge attempt"):
        validate(bad)
    with pytest.raises(ValueError, match="Invalid adaptive"):
        validate({**rows[0], "adaptive": None})
    with pytest.raises(ValueError, match="required checks"):
        validate({**rows[0], "actions": {**rows[0]["actions"], "baseline": 0}})


def test_full_plan_rotates_first_arm(study):
    report = importlib.import_module("report_recovery_study")
    catalog = study.CATALOG
    assert catalog.arms == ("F", "L", "adaptive", "strong")
    schedule = report.manifest(list(catalog.cases), catalog.arms, 2, catalog=catalog)["schedule"]
    assert len(schedule) == 400
    assert [s[2] for s in schedule[200:204]] == ["L", "adaptive", "strong", "F"]
