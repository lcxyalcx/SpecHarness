"""Run both CLI paths with real loopback gateways, a stub CLI and no external HTTP."""

import importlib
import json
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest

BENCH = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
SECRET = "test-secret-not-for-export"


def _trial(*, root, case_id, case, session_id, arm, base_url, **_):
    # Catch directory collisions between repeated rounds, as OpenCode would.
    (root / case_id / arm).mkdir(parents=True)
    conn = HTTPConnection("127.0.0.1", urlsplit(base_url).port, timeout=10)
    messages = [{"role": "user", "content": case["prompt"]}]
    tools = [
        {"type": "function", "function": {"name": name, "parameters": {"type": "object"}}}
        for name in ("read", "edit")
    ]
    try:
        for index in range(2):
            body = json.dumps({"model": "specharness", "messages": messages, "tools": tools})
            conn.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
            response = conn.getresponse()
            data = json.loads(response.read())
            if response.status != 200:
                break
            if index == 0:
                msg = data["choices"][0]["message"]
                tid = msg["tool_calls"][0]["id"]
                messages.extend([msg, {"role": "tool", "tool_call_id": tid, "content": "ok"}])
    finally:
        conn.close()
    passed = response.status == 200
    return dict(
        session_id=session_id,
        case=case_id,
        arm=arm,
        success=passed,
        tests_run=1,
        tests_passed=int(passed),
        stop_reason="completed" if passed else "cli_error",
        elapsed_s=2.5,
        wall_elapsed_ms=2300,
        private=SECRET,
    )


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    module = importlib.import_module("run_routing_ablation")
    monkeypatch.setattr(importlib.import_module("opencode_trial"), "run_trial", _trial)
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)

    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected provider request")

    monkeypatch.setattr(httpx.Client, "post", unexpected)
    return module


def _json(folder, name):
    return json.loads((folder / name).read_text(encoding="utf-8"))


def _rows(folder, name="runs.jsonl"):
    return [json.loads(s) for s in (folder / name).read_text(encoding="utf-8").splitlines()]


def test_three_rounds_preserve_adaptive_steps_and_isolate_trials(runner, tmp_path, capsys):
    output = tmp_path / "scripted"
    assert (
        runner.main(
            [
                str(output),
                "--scripted",
                "--workers",
                "3",
                "--rounds",
                "3",
                "--cases",
                "catalog-aliases",
            ]
        )
        == 0
    )
    plan, report = _json(output, "plan.json"), _json(output, "report.json")
    assert len(runner.CASES) == 12
    assert [order[0] for _, _, order in plan["schedule"]] == ["off", "local", "llm"]
    assert plan["completed_trials"] == plan["expected_trials"] == 9
    assert plan["complete_cases"] == ["catalog-aliases"]
    assert report["source"] == "scripted" and report["coverage"]["complete_triplets"] == 3
    rows = _rows(output)
    assert len({r["session_id"] for r in rows}) == 9
    for row in rows:
        arm = row["arm"]
        first, later = row["detail"]["steps"]
        assert first["requested_route"] == later["requested_route"] == "auto"
        assert first["task_request"] and first["route"] == ("weak" if arm == "off" else "strong")
        assert [c["phase"] for c in first["calls"]] == {
            "off": ["draft"],
            "local": ["direct"],
            "llm": ["classify", "direct"],
        }[arm]
        assert later["task_assessment"] is None
        assert later["calls"][0]["role"] == "weak"
    ledger = _rows(output, "ledger.jsonl")
    assert sum(r["provider_attempts"] for r in rows) == len(ledger) == plan["attempts"]
    assert sum(r["detail"]["cost_usd"] for r in rows) == pytest.approx(plan["standard_usd"])
    assert sum(r["provider_estimate_usd"] for r in rows) == pytest.approx(plan["estimate_usd"])
    assert all(SECRET not in p.read_text(encoding="utf-8") for p in output.iterdir())
    assert SECRET not in capsys.readouterr().out


def test_live_transport_with_stub_counts_invalid_classifier_and_cached_usage(
    runner, tmp_path, monkeypatch
):
    scripted = importlib.import_module("scripted_routing")
    cid = "nested-prices"
    seen = []

    def post(client, url, *, json):
        assert url == runner.budget.URL
        assert client.headers["Authorization"] == "Bearer " + SECRET
        result = scripted.scripted_completion(cid, runner.CASES[cid], json)
        result["usage"]["prompt_tokens_details"] = {"cached_tokens": 1}
        fmt = json.get("response_format", {})
        if fmt.get("json_schema", {}).get("name") == "task_assessment":
            seen.append(json)
            assert "tools" not in json and json["max_completion_tokens"] == 192
            result["choices"][0]["message"]["content"] = "not a classification"
        return httpx.Response(200, json=result)

    monkeypatch.setattr(httpx.Client, "post", post)
    output = tmp_path / "mocked"
    assert runner.main([str(output), "--live", "--budget-usd", "10", "--cases", cid]) == 0
    report = _json(output, "report.json")
    llm = report["arms"]["llm"]
    assert len(seen) == llm["classifier_calls"] == llm["fallback_calls"] == 1
    assert llm["first_executor"] == {"weak": 1}
    assert llm["classifier_usd"] == llm["fallback_usd"] > 0
    assert llm["standard_usd"] > llm["after_cache_usd"] > llm["classifier_usd"]
    assert all(SECRET not in p.read_text(encoding="utf-8") for p in output.iterdir())


def test_call_cap_counts_failed_trials_and_preserves_classification_cost(
    runner, tmp_path, monkeypatch
):
    monkeypatch.setattr(runner.coding, "MAX_CALLS", 1)
    output = tmp_path / "limited"
    assert runner.main([str(output), "--scripted", "--cases", "catalog-aliases"]) == 0
    rows = _rows(output)
    assert len(rows) == 3
    assert all(not row["success"] and row["stop_reason"] == "call_limit" for row in rows)
    llm = _json(output, "report.json")["arms"]["llm"]
    assert llm["standard_usd"] == llm["classifier_usd"] > 0
    assert llm["standard_usd_per_success"] is None


def test_insufficient_budget_stops_before_http_and_excludes_missing_trials(runner, tmp_path):
    output = tmp_path / "stopped"
    assert runner.main([str(output), "--live", "--budget-usd", "0.01"]) == 1
    report = _json(output, "report.json")
    assert report["coverage"]["stop_reason"] == "budget_exhausted"
    assert report["coverage"]["recorded_trials"] == 0
    assert all(a["success_rate"] is None for a in report["arms"].values())


def test_gateway_limit_stops_one_trial_without_aborting_other_arms(runner, tmp_path, monkeypatch):
    monkeypatch.setattr(runner.coding, "MAX_STEPS", 1)
    output = tmp_path / "step-cap"
    assert runner.main([str(output), "--scripted", "--cases", "page-window"]) == 0
    rows = _rows(output)
    assert len(rows) == 3
    assert all(r["stop_reason"] == "call_limit" and not r["success"] for r in rows)
    assert _json(output, "plan.json")["stop_reason"] is None


@pytest.mark.parametrize(
    "options",
    [
        [],
        ["--live"],
        ["--scripted", "--live"],
        ["--live", "--budget-usd", "NaN"],
        ["--scripted", "--budget-usd", "5"],
        ["--scripted", "--cases", "page-window", "page-window"],
    ],
)
def test_invalid_invocations_create_no_output(runner, tmp_path, options):
    output = tmp_path / "invalid"
    with pytest.raises(SystemExit):
        runner.main([str(output), *options])
    assert not output.exists()
