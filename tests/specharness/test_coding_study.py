"""Exercise the three real gateway policies with stubbed process and HTTP boundaries."""

import importlib
import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from specharness.app import Problem

BENCH = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
SECRET = "private-test-token"
REQUEST = {
    "model": "specharness",
    "messages": [{"role": "user", "content": "A coding task"}],
    "stream": True,
    "stream_options": {"include_usage": True},
    "max_tokens": 4096,
    "tools": [
        {
            "type": "function",
            "function": {
                "name": "read",
                "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            },
        }
    ],
    "tool_choice": "auto",
    "parallel_tool_calls": False,
    "stop": ["DONE"],
}


@pytest.fixture
def coding(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    module = importlib.import_module("run_coding_study")
    study = importlib.import_module("run_study")
    trial = importlib.import_module("opencode_trial")
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    client = Mock(headers={})
    monkeypatch.setattr(httpx, "Client", Mock(return_value=client))
    context = threading.local()

    class Server:
        server_port = 7777

        def __init__(self, *_):
            pass

        def __enter__(self):
            context.server = self
            return self

        def __exit__(self, *_):
            pass

        def serve_forever(self, **kwargs):
            pass

        def shutdown(self):
            pass

    def simulate(root, session_id, case_id, arm, **kwargs):
        assert "OPENAI_API_KEY" not in os.environ
        assert "OPENAI_API_KEY" not in trial._environment(root.parent / session_id)
        assert SECRET not in str(kwargs)
        context.server.app.step(REQUEST, session_id)
        return {
            "session_id": session_id,
            "case": case_id,
            "arm": arm,
            "success": True,
            "tests_run": 2,
            "tests_passed": 2,
            "stop_reason": "completed",
            "elapsed_s": 1,
            "wall_elapsed_ms": 1000,
            "extra": SECRET,
        }

    def reply(url, json):
        assert url == module.budget.URL
        assert client.headers["Authorization"] == "Bearer " + SECRET
        assert "stream_options" not in json and json["stream"] is False
        assert json["max_completion_tokens"] == 1024 and "max_tokens" not in json
        content = '{"repairs":[]}' if "response_format" in json else SECRET
        return httpx.Response(
            200,
            json={
                "model": json["model"],
                "choices": [
                    {"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            },
        )

    monkeypatch.setattr(study, "ThreadingHTTPServer", Server)
    monkeypatch.setattr(trial, "run_trial", simulate)
    client.post.side_effect = reply
    return SimpleNamespace(module=module, trial=trial, client=client)


def test_paired_coding_gateway_preserves_tools_and_excludes_private_fields(
    coding, tmp_path, capsys
):
    output = tmp_path / "result"
    assert len(coding.module.CASES) == 40 and len(coding.module.TYPES) == 8
    assert (
        coding.module.main(
            [
                str(output),
                "--live",
                "--budget-usd",
                "10",
                "--cases",
                "clamp-ends",
                "first-key",
            ]
        )
        == 0
    )
    assert {p.name for p in output.iterdir()} == {"plan.json", "runs.jsonl", "ledger.jsonl"}
    assert all(SECRET not in p.read_text(encoding="utf-8") for p in output.iterdir())
    assert SECRET not in capsys.readouterr().out
    plan = json.loads((output / "plan.json").read_text(encoding="utf-8"))
    rows = [json.loads(r) for r in (output / "runs.jsonl").read_text().splitlines()]
    assert len(rows) == plan["completed_trials"] == 6
    assert plan["complete_cases"] == ["clamp-ends", "first-key"]
    assert sum(r["provider_attempts"] for r in rows) == plan["attempts"]
    assert sum(r["provider_estimate_usd"] for r in rows) == pytest.approx(plan["estimate_usd"])
    assert {(r["case"], r["arm"]) for r in rows} == {
        (case, arm) for case in plan["cases"] for arm in coding.module.ARMS
    }
    for row in rows:
        if row["arm"] != "adaptive":
            assert row["detail"]["steps"][0]["route"] == row["arm"].split("_")[0]
    for call in coding.client.post.call_args_list:
        body = call.kwargs["json"]
        if "response_format" not in body:
            for field in ("tools", "tool_choice", "parallel_tool_calls", "stop"):
                assert body[field] == REQUEST[field]


def test_budget_stop_keeps_only_completed_trials(coding, tmp_path):
    root = tmp_path / "output"
    assert (
        coding.module.main(
            [
                str(root),
                "--live",
                "--budget-usd",
                "1",
                "--workers",
                "1",
            ]
        )
        == 1
    )
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    assert plan["stop_reason"] == "budget_exhausted"
    rows = [json.loads(r) for r in (root / "runs.jsonl").read_text().splitlines()]
    assert 1 <= len(rows) == plan["completed_trials"] < 3
    assert plan["complete_cases"] == []
    assert all(row["success"] for row in rows)


def test_coding_call_cap_and_empty_tools(coding, tmp_path, monkeypatch):
    runner = coding.module
    assert runner.prepare({"tools": [], "tool_choice": "auto", "stop": []}) == {}
    monkeypatch.setattr(runner, "MAX_CALLS", 1)
    study = runner.CodingStudy(tmp_path / "scratch", tmp_path, {"clamp-ends": {}}, SECRET, 10**8)
    try:
        for arm in runner.ARMS:
            sid = f"clamp-ends--{arm}"
            study.complete(sid, 1, "weak", REQUEST)
            with pytest.raises(Problem):
                study.complete(sid, 2, "strong", REQUEST)
            assert sid in study.exhausted
        assert coding.client.post.call_count == 3
    finally:
        for store in study.app.stores.values():
            store.close()


def test_runner_exception_is_sanitized(coding, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(coding.trial, "run_trial", Mock(side_effect=RuntimeError(SECRET)))
    output = tmp_path / "stopped"
    assert coding.module.main([str(output), "--live", "--budget-usd", "10"]) == 1
    assert not (output / "runs.jsonl").read_bytes()
    assert SECRET not in capsys.readouterr().out
    assert all(SECRET not in p.read_text(encoding="utf-8") for p in output.iterdir())
    coding.client.post.assert_not_called()


@pytest.mark.skipif(
    os.getenv("SPECHARNESS_OPENCODE_SMOKE") != "1",
    reason="Requires local OpenCode 2.3.2 and Git. Uses only loopback and an injected HTTP stub.",
)
def test_local_cli_edits_and_hidden_tests(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(BENCH))
    module = importlib.import_module("run_coding_study")
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    fixture = module.CASES["clamp-ends"]
    replacement = (
        "def clamp(value, low, high):\n"
        "    if low > high:\n"
        "        raise ValueError('empty range')\n"
        "    return max(low, min(value, high))"
    )

    def post(url, **kwargs):
        payload = kwargs["json"]
        names = {tool["function"]["name"] for tool in payload.get("tools", [])}
        count = sum(m["role"] == "tool" for m in payload["messages"])
        message = {"role": "assistant", "content": "Finished."}
        if payload.get("response_format"):
            message["content"] = '{"repairs":[]}'
        elif "edit" in names and count < 2:
            name = "edit" if count else "read"
            args = {"path": "span.py"}
            if name == "edit":
                args.update(oldString=fixture["files"]["span.py"].strip(), newString=replacement)
            message.update(
                content=None,
                tool_calls=[
                    {
                        "id": "call_" + name,
                        "type": "function",
                        "function": {"name": name, "arguments": json.dumps(args)},
                    }
                ],
            )
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-local",
                "object": "chat.completion",
                "created": 1,
                "model": payload["model"],
                "choices": [
                    {
                        "index": 0,
                        "message": message,
                        "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                    }
                ],
                "usage": {"prompt_tokens": 40, "completion_tokens": 20, "total_tokens": 60},
            },
        )

    client = Mock(headers={}, post=Mock(side_effect=post))
    monkeypatch.setattr(httpx, "Client", Mock(return_value=client))
    monkeypatch.setattr(module, "TIMEOUT", 45)
    output = tmp_path / "offline"
    assert module.main([str(output), "--live", "--budget-usd", "12", "--cases", "clamp-ends"]) == 0
    plan = json.loads((output / "plan.json").read_text(encoding="utf-8"))
    runs = [
        json.loads(line)
        for line in (output / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert plan["completed_trials"] == len(runs) == 3
    assert plan["stop_reason"] is None
    assert {row["arm"] for row in runs} == set(module.ARMS)
    assert all(row["success"] and row["tests_passed"] == row["tests_run"] == 3 for row in runs)
    assert plan["http_posts"] == client.post.call_count
    assert all(SECRET not in p.read_text(encoding="utf-8") for p in output.iterdir())
