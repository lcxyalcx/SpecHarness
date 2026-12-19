import importlib
import json
from pathlib import Path

import httpx
import pytest

from specharness.config import Settings

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
ARCHIVE = BENCHMARK / "recorded" / "coverage-study-v1"


@pytest.fixture
def bench(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCHMARK))
    return importlib.import_module("run_coverage_study")


def test_scripted_task_approvals_keep_outcomes_and_writes(bench):
    grants = importlib.import_module("compare_task_grants")
    recorded = json.loads((ARCHIVE.parent / "task-grants-v1.json").read_text(encoding="utf-8"))
    baseline = {row["case"]: row for row in grants.baseline()}
    pairs = {row["case"]: row for row in recorded["pairs"]}
    assert baseline.keys() == pairs.keys() == grants.CASES.keys()
    for key, pair in pairs.items():
        assert pair["once"] == baseline[key]["actions"]
        assert pair["once"]["edit"] == pair["task"]["edit"]
    functional = [p for key, p in pairs.items() if grants.CASES[key].approval == "allow"]
    for scope in ("once", "task"):
        assert sum(sum(p[scope].values()) for p in functional) == recorded["approvals"][scope]
    assert recorded["approvals"]["task"] < recorded["approvals"]["once"]
    rerun = bench.trial("csv-gap", "F", task_grants=True)
    assert grants.compare(baseline["csv-gap"], rerun) == pairs["csv-gap"]
    with pytest.raises(ValueError, match="changed declared"):
        grants.compare(baseline["csv-gap"], {**rerun, "declared": not rerun["declared"]})
    with pytest.raises(ValueError, match="limited to offline"):
        bench.trial("csv-gap", "F", live=True, task_grants=True)


@pytest.fixture
def config(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    settings = Settings(tmp_path).read()
    for role in ("weak", "strong"):
        settings[role].update(
            model=f"model-{role}",
            input_price=1,
            output_price=2,
            base_url="http://127.0.0.1:9/ignored",
            key_env="MOCK_KEY",
        )
    monkeypatch.setenv("MOCK_KEY", "never-publish-me")
    path.write_text(json.dumps(settings), encoding="utf-8")
    return path


def test_paired_scripted_archive(bench):
    mod = importlib.import_module("report_coverage_study")
    result = mod.summarize(ARCHIVE)
    assert result == json.loads((ARCHIVE / "report.json").read_text(encoding="utf-8"))
    assert mod.markdown(result) == (ARCHIVE / "report.md").read_text(encoding="utf-8")
    assert result["recorded"] == result["paired_trials"] == 128
    for arm in bench.ARMS:
        controls = result["groups"]["controls"][arm]
        assert controls["interventions"]["denied"] == controls["interventions"]["interrupted"] == 1
        assert controls["false_completion_rate"] is None
        assert controls["cost_per_effective_delivery_usd"] is None
        main = result["groups"]["functional"][arm]
        assert main["trials"] == 30
        assert (
            main["cost_per_effective_delivery_usd"]
            == main["cost_usd"] / main["effective_deliveries"]
        )
        assert main["action_count"] == main["interventions"]["allowed"]
    assert result["outcomes"]["floor-zero r1"]["F"]["strengthened"]
    assert not result["outcomes"]["floor-zero r1"]["F"]["declared"]


@pytest.mark.parametrize("problem", ["truncated", "duplicate", "actions", "price", "source"])
def test_rejects_corrupt_paired_data(bench, tmp_path, problem):
    mod = importlib.import_module("report_coverage_study")
    (tmp_path / "plan.json").write_bytes((ARCHIVE / "plan.json").read_bytes())
    lines = (ARCHIVE / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    if problem == "truncated":
        lines.pop()
    elif problem == "duplicate":
        lines[-1] = lines[0]
    elif problem == "actions":
        first["actions"]["suite"] += 1
    elif problem == "source":
        first["source"] = "live"
    else:
        first["calls"][0]["cost_usd"] += 0.01
    lines[0] = json.dumps(first)
    (tmp_path / "runs.jsonl").write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError):
        mod.summarize(tmp_path)


def test_mock_compatible_provider_receipts_and_isolation(bench, config, tmp_path, monkeypatch):
    live = importlib.import_module("coverage_live")
    received = []

    def local(url, *, headers, content, **kwargs):
        assert headers["Authorization"] == "Bearer never-publish-me"
        assert kwargs["follow_redirects"] is kwargs["trust_env"] is False
        assert b"never-publish-me" not in content and bytes(str(tmp_path), "utf-8") not in content
        request = json.loads(content)
        assert request["max_completion_tokens"] <= 4096
        received.append(request["model"])
        result = bench.scripted_provider("cap-percent")(request["model"].split("-")[-1], request)
        return httpx.Response(200, json=result, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", local)
    output = tmp_path / "mock"
    result = bench.run(output, ["cap-percent"], arms=["E", "F"], live=live.Live(config, "1"))
    assert result["complete"] and set(received) == {"model-weak", "model-strong"}
    assert not result["outcomes"]["cap-percent r1"]["E"]["declared"]
    assert result["outcomes"]["cap-percent r1"]["F"]["declared"]
    rows = [json.loads(line) for line in (output / "runs.jsonl").read_text().splitlines()]
    assert len(received) == sum(len(r["calls"]) for r in rows)
    assert result["settled_usd"] == pytest.approx(sum(r["cost_usd"] for r in rows))
    for path in output.iterdir():
        content = path.read_text(encoding="utf-8")
        assert all(
            k not in content for k in ("never-publish-me", "127.0.0.1", "subject.py", "model-weak")
        )
    # A budget stop mid-pair retains the calls already made but excludes the
    # unpaired trial from the comparison, even if that trial ended normally.
    mod = importlib.import_module("report_coverage_study")
    plan = json.loads((output / "plan.json").read_text())
    plan["stop_reason"] = "budget"
    (output / "plan.json").write_text(json.dumps(plan))
    (output / "runs.jsonl").write_text(json.dumps(rows[0]))
    partial = mod.summarize(output)
    assert partial["settled_usd"] == result["settled_usd"]
    assert partial["recorded"] == 1 and not partial["groups"]
    ledger = (output / "ledger.jsonl").read_text().splitlines()
    ledger.pop(0)
    (output / "ledger.jsonl").write_text("\n".join(ledger))
    with pytest.raises(ValueError, match="receipt"):
        mod.summarize(output)


@pytest.mark.parametrize("reason", ["budget", "unsettled", "receipt_overrun"])
def test_halts_keep_unpaired_calls_out_of_rates(bench, config, tmp_path, monkeypatch, reason):
    live = importlib.import_module("coverage_live")
    calls = []

    def fake(url, **kwargs):
        calls.append(url)
        data = (
            {}
            if reason == "unsettled"
            else {"usage": {"prompt_tokens": 2_000_000, "completion_tokens": 1}}
        )
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake)
    budget = "0.000001" if reason == "budget" else "1"
    study = live.Live(config, budget)
    report = bench.run(tmp_path / "partial", ["pages"], arms=["C", "D"], live=study)
    assert not report["complete"] and report["groups"] == {}
    assert report["stop_reason"] == reason
    assert len(calls) == int(reason != "budget")
    assert bool(report["unresolved_upper_usd"]) == (reason == "unsettled")
    assert (report["settled_usd"] > 1) == (reason == "receipt_overrun")


def test_explicit_opt_in_and_prices(bench, config, tmp_path, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("unexpected network access"))
    with pytest.raises(SystemExit):
        bench.main([str(tmp_path / "run"), "--config", str(config)])
    live = importlib.import_module("coverage_live")
    for limit in ("nan", "0", "-1", "31"):
        with pytest.raises(ValueError):
            live.Live(config, limit)
    settings = json.loads(config.read_text())
    settings["weak"]["output_price"] = None
    config.write_text(json.dumps(settings))
    with pytest.raises(ValueError, match="prices"):
        live.Live(config, "1")


def test_restricted_tools_and_syntax(bench, config, tmp_path):
    live = importlib.import_module("coverage_live")
    live.check_subject("def apply(value):\n    return max(0, value)\n")
    live.check_test("from subject import apply\nself.assertEqual(apply(-3), 0)")
    for expr in ("__import__('os')", "value.__class__", "10**10000", "value * value", "open('x')"):
        with pytest.raises(ValueError):
            live.check_subject("def apply(value):\n    return " + expr + "\n")
    with pytest.raises(ValueError):
        live.check_test("from elsewhere import apply\nself.assertEqual(apply(1), 2)")
    file = tmp_path / "subject.py"
    file.write_text("def apply(value):\n    return value\n")
    study = live.Live(config, "1")
    with pytest.raises(ValueError, match="offline"):
        bench.trial("pages", "C", live=study, task_grants=True)
    assert "MOCK_KEY" not in live.child_environment()
    study.begin({})
    with study.guard(tmp_path):
        for path in ("../subject.py", "test_smoke.py", "subject.py"):
            args = dict(path=path, oldString="return value", newString="return open('x')")
            with pytest.raises(ValueError):
                live.native_chat.execute("edit", args, tmp_path)
    assert study.blocked == 3
    assert "open" not in file.read_text()
