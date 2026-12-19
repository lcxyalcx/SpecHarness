import importlib
import json
from pathlib import Path

import pytest

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
RECORDED = BENCHMARK / "recorded" / "delivery-ablation-v1"


@pytest.fixture
def bench(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCHMARK))
    return importlib.import_module("run_delivery_ablation")


@pytest.mark.parametrize(
    ("source", "passed"),
    [
        ("print('loading')\ndef apply(x):\n    print(x)\n    return x + 1\n", 2),
        ("raise ImportError('broken candidate')\n", 0),
    ],
)
def test_judge_isolates_output_and_scores_import_errors(bench, tmp_path, source, passed):
    project = tmp_path / "project"
    project.mkdir()
    (project / "subject.py").write_text(source, encoding="utf-8")
    result = bench._grade(tmp_path, project, [(1, 2), (2, 3)])
    assert result == {"hidden_run": 2, "hidden_passed": passed}


def test_delivery_uses_real_checks_and_hidden_verdict(bench, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-must-not-be-used")
    folder = tmp_path / "trial"
    result = bench.run(folder, ["csv-gap"])
    outcomes = result["outcomes"]["csv-gap"]
    assert all(v["declared"] for v in outcomes.values())
    assert [v["hidden_pass"] for v in outcomes.values()] == [False, False, True, True]
    assert [v["repairs"] for v in outcomes.values()] == [0, 0, 1, 1]
    assert outcomes["D"]["reproduced"]
    rows = (folder / "runs.jsonl").read_text(encoding="utf-8")
    assert "secret-must-not-be-used" not in rows
    assert "subject.py" not in rows
    assert [json.loads(line)["candidate"] for line in rows.splitlines()] == [1, 1, 2, 2]


def test_recorded_report_replays_and_keeps_controls_separate(bench):
    report = importlib.import_module("report_delivery_ablation")
    result = report.summarize(RECORDED)
    assert result == json.loads((RECORDED / "report.json").read_text(encoding="utf-8"))
    assert report.markdown(result) == (RECORDED / "report.md").read_text(encoding="utf-8")
    for arm in bench.ARMS:
        assert result["groups"]["functional"][arm]["trials"] == 10
        assert result["groups"]["all"][arm]["trials"] == 12
        controls = result["groups"]["controls"][arm]
        assert controls["false_completion_rate"] is None
        assert controls["cost_usd"] > 0 and controls["cost_per_true_success_usd"] is None
        assert controls["interventions"]["denied"] == controls["interventions"]["interrupted"] == 1
    d = result["groups"]["functional"]["D"]
    assert d["true_successes"] - d["effective_deliveries"] == d["withheld_passes"] == 1
    assert d["false_completion_rate"] == d["false_completions"] / d["declared"]
    assert result["outcomes"]["cap-percent"]["D"]["hidden_pass"]
    assert not result["outcomes"]["cap-percent"]["D"]["declared"]


@pytest.mark.parametrize("problem", ["omitted", "duplicate", "price", "phase", "counter"])
def test_delivery_rejects_inconsistent_trials(bench, tmp_path, problem):
    (tmp_path / "plan.json").write_bytes((RECORDED / "plan.json").read_bytes())
    lines = (RECORDED / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    if problem == "omitted":
        lines.pop()
    elif problem == "duplicate":
        lines[-1] = lines[0]
    elif problem == "price":
        first["calls"][0]["input_tokens"] += 1
    elif problem == "phase":
        first["declared"] = not first["declared"]
    else:
        first["interventions"]["denied"] += 1
    lines[0] = json.dumps(first)
    (tmp_path / "runs.jsonl").write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError):
        bench.write_report(tmp_path)
    assert not (tmp_path / "report.md").exists()
