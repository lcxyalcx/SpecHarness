"""Verify the offline provider separately from the optional OpenCode runtime."""

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from specharness.task_routing import classifier_request, from_classifier

BENCH = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"


@pytest.fixture
def complete(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    return importlib.import_module("scripted_routing").scripted_completion


@pytest.mark.parametrize("kind", ["design", "migration", "refactor", "implement", "repair"])
def test_scripted_assessments_depend_only_on_fixture_type(complete, kind):
    payload = {"model": "weak", **classifier_request("Read the README.")}
    result = complete("example", {"task_type": kind}, payload)
    assessment = from_classifier(result["choices"][0]["message"])
    expected = "weak" if kind in {"repair", "implement"} else "strong"
    assert assessment["initial_route"] == expected
    assert result["usage"]["completion_tokens"] <= payload["max_completion_tokens"]


def test_scripted_review_accepts_unchanged_drafts(complete):
    payload = {"model": "strong", "response_format": {"type": "json_object"}}
    choice = complete("example", {}, payload)["choices"][0]
    assert choice["finish_reason"] == "stop"
    assert json.loads(choice["message"]["content"]) == {"repairs": []}


def _replay(complete, cid, case):
    files = dict(case["files"])
    payload = {
        "model": "weak",
        "messages": [{"role": "user", "content": case["prompt"]}],
        "tools": [{"function": {"name": name}} for name in ("read", "edit")],
    }
    seen = set()
    for index in range(2 * len(files) + 1):
        result = complete(cid, case, payload)
        assert result == complete(cid, case, payload)
        usage = result["usage"]
        assert 0 < usage["completion_tokens"] <= 1024
        assert usage["total_tokens"] == usage["completion_tokens"] + usage["prompt_tokens"]
        choice = result["choices"][0]
        if choice["finish_reason"] == "stop":
            assert index % 2 == 0
            return files
        (call,) = choice["message"]["tool_calls"]
        assert call["id"] not in seen
        seen.add(call["id"])
        action = call["function"]
        args = json.loads(action["arguments"])
        if index % 2 == 0:
            assert action["name"] == "read"
            path = args["path"]
        else:
            assert action["name"] == "edit" and args["path"] == path
            assert files[path].strip() == args["oldString"]
            files[path] = files[path].replace(args["oldString"], args["newString"])
        payload["messages"].append(choice["message"])
        payload["messages"].append({"role": "tool", "tool_call_id": call["id"], "content": "ok"})
    pytest.fail("script did not stop after the final edit")


def test_scripted_multifile_replay_skips_unchanged_files(complete, monkeypatch):
    solution = {"a.py": "x = 2", "b.py": "y = 3", "c.py": "z = 4"}
    monkeypatch.setitem(sys.modules, "complex_tasks", SimpleNamespace(SOLUTIONS={"ex": solution}))
    case = {"prompt": "Change x and z.", "files": {**solution, "a.py": "x = 1", "c.py": "z = 1"}}
    assert _replay(complete, "ex", case) == solution


@pytest.mark.parametrize("cid", ["clamp-ends", "running-balance", "page-window"])
def test_scripted_controls_pass_external_tests(complete, cid, tmp_path):
    trial = importlib.import_module("opencode_trial")
    case = importlib.import_module("task_types").CASES[cid]
    project = tmp_path / "project"
    project.mkdir()
    trial._populate(project, {"files": _replay(complete, cid, case)})
    env = trial._environment(tmp_path / "home")
    counts, passed, _ = trial._grade_submission(case, project, tmp_path, env)
    assert passed and counts["tests_passed"] == counts["tests_run"] == 3
