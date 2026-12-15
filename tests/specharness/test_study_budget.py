"""Exercise the live study's accounting without credentials, HTTP traffic or real backoff."""

import importlib.util
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from specharness import delegation_study as study
from specharness.app import Problem

SCRIPT = Path(__file__).resolve().parents[2] / "benchmarks/specharness_live/run_delegation.py"
SPEC = importlib.util.spec_from_file_location("run_delegation", SCRIPT)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)

PRIVATE = "sensitive-test-marker"
RESERVE = runner.WINDOW * 4 + runner.COMPLETION_TOKENS * 16
LIMITED = httpx.Response(429, json={"error": {"code": "rate_limit_exceeded", "message": PRIVATE}})


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", PRIVATE)
    monkeypatch.setattr(runner, "sys", SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: False)))
    monkeypatch.setattr(
        runner, "time", SimpleNamespace(sleep=Mock(), monotonic=runner.time.monotonic)
    )
    monkeypatch.setattr(httpx, "Client", Mock(side_effect=AssertionError("No network in tests")))


def receipt(role="weak", **usage):
    return httpx.Response(
        200,
        json={
            "model": runner.MODELS[role],
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 10,
                "prompt_tokens_details": {"cached_tokens": 40},
                **usage,
            },
            "choices": [
                {"message": {"role": "assistant", "content": PRIVATE}, "finish_reason": "stop"}
            ],
        },
    )


def ledger(root):
    return [json.loads(s) for s in (root / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]


def check_private(root, capsys):
    out, err = capsys.readouterr()
    assert PRIVATE not in out + err
    assert all(PRIVATE not in p.read_text(encoding="utf-8") for p in root.iterdir())


def test_concurrent_reservation_never_exceeds_ceiling(tmp_path):
    arrived, allow = threading.Event(), threading.Event()

    def pending(*args, **kwargs):
        arrived.set()
        assert allow.wait(5)
        return receipt()

    http = Mock(post=Mock(side_effect=pending))
    run = runner.Run(tmp_path, RESERVE * 2 - 1, http)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(run.request, {}, "weak", {})
        try:
            assert arrived.wait(5)
            assert run.report()["unresolved_upper_usd"] == RESERVE / runner.UNIT
            with pytest.raises(Problem):
                run.request({}, "weak", {})
            assert run.report()["stop_reason"] == "budget_exhausted"
        finally:
            allow.set()
        assert first.result()[1] == 440
    assert http.post.call_count == run.attempts == 1
    assert run.held == 0
    assert run.charged == 440 and run.standard == 560


def test_settled_and_unanswered_costs_both_limit_new_calls(tmp_path):
    http = Mock(post=Mock(side_effect=[receipt(), httpx.ReadTimeout(PRIVATE)]))
    run = runner.Run(tmp_path, RESERVE * 2 + 439, http)
    run.request({}, "weak", {})
    with pytest.raises(Problem):
        run.request({}, "weak", {})
    assert run.held == RESERVE and run.charged == 440
    assert run.stop == "budget_exhausted"
    assert run.http_posts == http.post.call_count == 2
    assert ledger(tmp_path)[1]["reserved_usd"] == RESERVE / runner.UNIT


@pytest.mark.parametrize("error", [httpx.ConnectError, httpx.ConnectTimeout, httpx.ProxyError])
def test_failed_connections_release_reservation_and_stop_after_three_retries(
    error, tmp_path, capsys
):
    http = Mock(post=Mock(side_effect=error(PRIVATE)))
    run = runner.Run(tmp_path, RESERVE, http)
    with pytest.raises(Problem) as exc:
        run.request({}, "weak", {})
    assert PRIVATE not in str(exc.value)
    assert run.stop == error.__name__ and run.held == run.charged == 0
    assert run.http_posts == http.post.call_count == 4 and run.attempts == 1
    assert len(ledger(tmp_path)) == 4 and runner.time.sleep.call_count == 3
    check_private(tmp_path, capsys)


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.WriteError, httpx.RemoteProtocolError])
def test_ambiguous_failure_needs_another_full_reservation(error, tmp_path):
    http = Mock(post=Mock(side_effect=error(PRIVATE)))
    run = runner.Run(tmp_path, RESERVE * 5, http)
    with pytest.raises(Problem):
        run.request({}, "weak", {})
    assert run.stop == error.__name__ and run.held == RESERVE * 3
    assert run.http_posts == http.post.call_count == 3 and run.attempts == 1
    assert sum(r["reserved_usd"] for r in ledger(tmp_path)) == pytest.approx(run.held / runner.UNIT)


def test_transient_errors_then_success_keep_the_unanswered_reservation(tmp_path, capsys):
    replies = [httpx.ReadError(PRIVATE), LIMITED, LIMITED, receipt()]
    run = runner.Run(tmp_path, 2 * RESERVE, Mock(post=Mock(side_effect=replies)))
    run.request({}, "weak", {"messages": [{"role": "user", "content": PRIVATE}]})
    report = run.report()
    assert report["attempts"] == 1 and report["http_posts"] == 4
    assert report["rate_limited_posts"] == 2
    assert report["unresolved_upper_usd"] == RESERVE / runner.UNIT
    assert report["estimate_usd"] == 440 / runner.UNIT
    assert report["standard_usd"] == 560 / runner.UNIT
    rows = ledger(tmp_path)
    assert [row["seq"] for row in rows] == [1, 2, 3, 4]
    assert {row["attempt_id"] for row in rows} == {1}
    assert rows[-1]["cached_tokens"] == 40 and rows[-1]["input_tokens"] == 100
    assert rows[-1]["output_tokens"] == 10 and run.stop is None
    check_private(tmp_path, capsys)


def test_observes_parallel_stop_before_retry(tmp_path):
    run = runner.Run(tmp_path, RESERVE, Mock(post=Mock(return_value=LIMITED)))
    runner.time.sleep.side_effect = lambda _: setattr(run, "stop", "http_401_invalid_api_key")
    with pytest.raises(Problem):
        run.request({}, "weak", {})
    assert run.http_posts == 1 and run.rate_limited_posts == 1
    assert run.stop == "http_401_invalid_api_key"


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (
            httpx.Response(401, json={"error": {"code": "invalid_api_key"}}),
            "http_401_invalid_api_key",
        ),
        (
            httpx.Response(429, json={"error": {"code": "insufficient_quota"}}),
            "http_429_insufficient_quota",
        ),
        (httpx.Response(429, text=PRIVATE), "http_429"),
        (httpx.Response(500, json={"error": {"code": PRIVATE}}), "http_500"),
        (receipt("strong"), "invalid_receipt"),
        (receipt(prompt_tokens=True), "invalid_receipt"),
        (receipt(prompt_tokens=runner.WINDOW * 2), "invalid_receipt"),
        (receipt(completion_tokens=-1), "invalid_receipt"),
        (receipt(completion_tokens=runner.COMPLETION_TOKENS + 1), "invalid_receipt"),
        (receipt(prompt_tokens_details={"cached_tokens": 101}), "invalid_receipt"),
    ],
)
def test_terminal_failure_keeps_upper_bound_and_stops_all_calls(reply, reason, tmp_path, capsys):
    run = runner.Run(tmp_path, RESERVE * 5, Mock(post=Mock(return_value=reply)))
    for _ in range(2):
        with pytest.raises(Problem):
            run.request({}, "weak", {})
    assert run.http_posts == run.attempts == 1
    assert run.stop == ledger(tmp_path)[0]["error"] == reason
    assert run.held == RESERVE and run.charged == run.standard == 0
    runner.time.sleep.assert_not_called()
    check_private(tmp_path, capsys)


@pytest.mark.parametrize("budget", ["invalid", "NaN", "inf", "0", "-1", "30.01"])
def test_invalid_budget_is_rejected_before_creating_files(tmp_path, budget):
    with pytest.raises(SystemExit) as exc:
        runner.main([str(tmp_path / "study"), "--live", "--budget-usd", budget])
    assert exc.value.code == 2
    assert not list(tmp_path.iterdir())
    httpx.Client.assert_not_called()


@pytest.mark.parametrize("key", ["", PRIVATE + " invalid", PRIVATE + "非ASCII"])
def test_invalid_or_missing_key_never_appears_in_output(monkeypatch, tmp_path, capsys, key):
    monkeypatch.setenv("OPENAI_API_KEY", key)
    with pytest.raises(SystemExit) as exc:
        runner.main([str(tmp_path / "study"), "--live", "--budget-usd", "10"])
    assert exc.value.code == 2 and not list(tmp_path.iterdir())
    httpx.Client.assert_not_called()
    check_private(tmp_path, capsys)


@pytest.mark.parametrize("failure", [False, True])
def test_main_writes_auditable_totals_and_omits_incomplete_rows(
    failure, monkeypatch, tmp_path, capsys
):
    folder = tmp_path / "study"
    cases = study.CASES[:1]
    monkeypatch.setattr(runner, "iter_trials", lambda n: study.iter_trials(n, cases))
    monkeypatch.setattr(runner, "manifest", lambda n: study.manifest(n, cases))

    def post(url, json):
        if failure:
            return httpx.Response(
                401, json={"error": {"code": "invalid_api_key", "message": PRIVATE}}
            )
        assert json["store"] is False
        assert json["temperature"] == 0
        assert json["max_completion_tokens"] == runner.COMPLETION_TOKENS
        return receipt("weak" if json["model"] == runner.MODELS["weak"] else "strong")

    client = Mock(post=Mock(side_effect=post))
    httpx.Client.side_effect = None
    httpx.Client.return_value = nullcontext(client)
    code = runner.main([str(folder), "--live", "--budget-usd", "10", "--workers", "1"])
    summary = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    rows = (folder / "rows.jsonl").read_text(encoding="utf-8").splitlines()
    assert code == int(failure)
    calls = ledger(folder)
    assert summary["http_posts"] == client.post.call_count == len(calls)
    assert summary["completed_trials"] == len(rows) == (0 if failure else 4)
    if failure:
        assert summary["stop_reason"] == "http_401_invalid_api_key"
        assert summary["attempts"] == 1 and summary["unresolved_upper_usd"] > 0
    else:
        assert summary["stop_reason"] is None
        assert summary["estimate_usd"] == pytest.approx(sum(r["estimate_usd"] for r in calls))
        assert summary["standard_usd"] == pytest.approx(sum(r["standard_usd"] for r in calls))
        assert summary["attempts"] == sum(json.loads(row)["provider_attempts"] for row in rows)
    check_private(folder, capsys)


def test_client_setup_error_is_sanitized(tmp_path, capsys):
    httpx.Client.side_effect = ValueError(PRIVATE)
    folder = tmp_path / "study"
    assert runner.main([str(folder), "--live", "--budget-usd", "10"]) == 1
    plan = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert plan["stop_reason"] == "client_setup_error" and not plan["completed_trials"]
    check_private(folder, capsys)


def test_rate_limit_exhaustion_is_bounded_and_records_every_post(tmp_path):
    run = runner.Run(tmp_path, RESERVE, Mock(post=Mock(return_value=LIMITED)))
    with pytest.raises(Problem):
        run.request({}, "weak", {})
    assert run.http_posts == run.rate_limited_posts == len(ledger(tmp_path)) == 3
    assert run.attempts == 1 and run.stop == "http_429_rate_limit_exceeded"
    assert runner.time.sleep.call_count == 2


def test_non_live_invocation_cannot_issue_requests(tmp_path):
    with pytest.raises(SystemExit) as exc:
        runner.main([str(tmp_path / "study"), "--budget-usd", "10"])
    assert exc.value.code == 2
    assert not list(tmp_path.iterdir())
    httpx.Client.assert_not_called()
