"""Exercise the opt-in adaptive study through a local, fully mocked HTTP transport."""

import importlib
import json
from pathlib import Path

import httpx
import pytest

from specharness.config import Settings

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
CASE = "wb-runner-selector"
PRICES = {"weak": (1, 2), "strong": (5, 13)}


def _rows(folder, name):
    return [json.loads(line) for line in (folder / name).read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(BENCHMARK))
    study = importlib.import_module("run_adaptive_study")
    engineering = importlib.import_module("run_engineering_study")
    report = importlib.import_module("report_recovery_study")
    adapter = importlib.import_module("recovery_live")
    settings = Settings(tmp_path).read()
    for role, (prompt, completion) in PRICES.items():
        variable = "MOCK_STUDY_" + role.upper()
        monkeypatch.setenv(variable, f"mock-credential-{role}")
        settings[role].update(
            model=f"private-{role}",
            base_url=f"http://127.0.0.1:9/{role}",
            key_env=variable,
            input_price=prompt,
            output_price=completion,
        )
    config = tmp_path / "config.json"
    config.write_text(json.dumps(settings), encoding="utf-8")
    sent = []

    def send(url, *, content, headers, **kwargs):
        data = json.loads(content)
        role = data["model"].removeprefix("private-")
        assert url == f"http://127.0.0.1:9/{role}/chat/completions"
        assert headers["Authorization"] == f"Bearer mock-credential-{role}"
        assert kwargs["follow_redirects"] is kwargs["trust_env"] is False
        assert 0 < data["max_completion_tokens"] <= 4096
        sent.append(role)
        provider = engineering._provider(engineering.CASES[CASE], engineering._message)
        answer = provider(role, data)
        return httpx.Response(200, json=answer, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", send)
    monkeypatch.setattr(adapter, "_interactive", lambda: True)
    monkeypatch.setattr(adapter, "_review", lambda _: True)

    def run(folder, *options, budget="3", exit_code=0):
        args = [str(folder), "--live", "--cases", CASE, "--config", str(config), "--budget-usd"]
        assert study.main([*args, budget, *options]) == exit_code
        result = report.summarize(folder, catalog=study.CATALOG)
        assert result == json.loads((folder / "report.json").read_text(encoding="utf-8"))
        return result

    return run, sent


@pytest.mark.parametrize("missing", ["--live", "--cases", "--config", "--budget-usd"])
def test_live_requires_explicit_opt_in_and_bounds(pilot, tmp_path, missing):
    _, sent = pilot
    folder = tmp_path / "missing-option"
    flags = {
        "--live": [],
        "--cases": [CASE],
        "--config": [str(tmp_path / "config.json")],
        "--budget-usd": ["1"],
    }
    del flags[missing]
    args = [arg for key, values in flags.items() for arg in [key, *values]]
    with pytest.raises(SystemExit) as error:
        importlib.import_module("run_adaptive_study").main([str(folder), *args])
    assert error.value.code == 2 and not sent and not folder.exists()


def test_live_matched_arms_send_and_charge_actual_roles(pilot, tmp_path):
    run, sent = pilot
    folder = tmp_path / "paired"
    result = run(folder)
    assert result["source"] == "live" and result["complete"]
    assert result["recorded"] == result["paired_trials"] == 4
    rows = _rows(folder, "runs.jsonl")
    assert [row["arm"] for row in rows] == ["F", "L", "adaptive", "strong"]
    assert result["groups"]["F"]["false_completions"] == 1
    assert result["groups"]["L"]["effective_deliveries"] == 1
    adaptive, strong = rows[2:]
    assert strong["adaptive"] == adaptive["adaptive"]
    assert strong["adaptive"]["preference"] == "balanced"
    assert strong["adaptive"]["level"] in {"base", "challenge", "coverage"}
    assert strong["adaptive"]["reasons"]
    assert {call["role"] for call in adaptive["calls"]} == {"weak", "strong"}
    assert {call["role"] for call in strong["calls"]} == {"strong"}
    assert all(call["phase"] == "direct" for call in strong["calls"])
    ledger = _rows(folder, "ledger.jsonl")
    settled = [item for item in ledger if item["event"] == "settled"]
    assert sent == [entry["role"] for entry in settled]
    assert sent == [call["role"] for row in rows for call in row["calls"]]
    assert result["unresolved_upper_usd"] == 0
    assert result["settled_usd"] == pytest.approx(sum(r["cost_usd"] for r in rows))
    for entry in settled:
        i, o = PRICES[entry["role"]]
        expected = (entry["input_tokens"] * i + entry["output_tokens"] * o) / 1_000_000
        assert float(entry["usd"]) == pytest.approx(expected)
    for path in folder.iterdir():
        text = path.read_text(encoding="utf-8")
        assert all(
            x not in text for x in ("mock-credential", "127.0.0.1", "private-", "MOCK_STUDY")
        )


def test_live_stop_keeps_only_whole_rounds_but_all_charges(pilot, tmp_path, monkeypatch):
    run, _ = pilot
    folder = tmp_path / "denied"
    # Each trial has its own external judge approval. Decline the last one after billing.
    decisions = iter([True, True, True, False])

    def review(preview):
        return next(decisions) if preview.startswith("Run the external Python judge") else True

    monkeypatch.setattr("recovery_live._review", review)
    result = run(folder, "--arms", "adaptive", "strong", "--rounds", "2", exit_code=1)
    rows = _rows(folder, "runs.jsonl")
    assert [(r["round"], r["arm"]) for r in rows] == [(1, "adaptive"), (1, "strong"), (2, "strong")]
    assert result["stop_reason"] == "approval_denied"
    assert result["recorded"] == 3 and result["paired_trials"] == 2
    assert list(result["outcomes"]) == [f"{CASE} r1"]
    for row in rows[:2]:
        assert result["groups"][row["arm"]]["cost_usd"] == row["cost_usd"]
    assert result["settled_usd"] > sum(r["cost_usd"] for r in rows)
    assert result["unresolved_upper_usd"] == 0


def test_live_budget_stops_before_first_strong_request(pilot, tmp_path):
    run, sent = pilot
    result = run(
        tmp_path / "budget", "--arms", "strong", "adaptive", budget="0.000001", exit_code=1
    )
    assert not sent and result["stop_reason"] == "budget"
    assert not result["groups"] and result["paired_trials"] == 0
    assert result["settled_usd"] == result["unresolved_upper_usd"] == 0


def test_live_missing_usage_retains_strong_reservation(pilot, tmp_path, monkeypatch):
    run, _ = pilot
    folder = tmp_path / "missing"

    def missing_usage(url, **kwargs):
        return httpx.Response(200, json={}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", missing_usage)
    result = run(folder, "--arms", "strong", "adaptive", exit_code=1)
    (reservation,) = _rows(folder, "ledger.jsonl")
    assert reservation["arm"] == reservation["role"] == "strong"
    assert reservation["event"] == "reserved"
    assert result["stop_reason"] == "unsettled" and not result["groups"]
    assert result["unresolved_upper_usd"] == float(reservation["usd"]) > 0
    assert result["settled_usd"] == 0
