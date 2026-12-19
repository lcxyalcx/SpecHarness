"""Independent test generation through the real routing and accounting path."""

import json
import threading
from unittest.mock import Mock

import pytest

from specharness import independent_agent as agent
from specharness.app import Application

PROMPT = "Preserve empty CSV fields and keep ordinary fields working."
PLAN = [
    {"id": "AC1", "text": "Preserve empty fields", "test": "private_coding_test"},
    {"id": "AC2", "text": "Keep ordinary fields", "evidence": ["private_diagnostic"]},
]
FIX = {
    "id": "AC1",
    "kind": "fix",
    "source": "from csv_fields import parse\nself.assertEqual(parse('a,,b'), ['a', '', 'b'])",
}
REGRESSION = {
    "id": "AC2",
    "kind": "regression",
    "source": (
        "import csv_fields\nactual = csv_fields.parse('a,b')\nself.assertEqual(actual, ['a','b'])"
    ),
}
ERROR = "^独立验收用例生成失败。$"


def _reply(*tests, **extra):
    message = {"role": "assistant", "content": json.dumps({"tests": tests}), **extra}
    finish = "tool_calls" if message.get("tool_calls") else "stop"
    return {
        "choices": [{"message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 34},
    }


def _tool(name, **args):
    function = {"name": name, "arguments": json.dumps(args)}
    call = {"type": "function", "id": "call_" + name, "function": function}
    return _reply(content=None, tool_calls=[call])


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    app = Application(tmp_path / "data")
    config = app.settings.read()
    config["strong"].update(input_price=1.0, output_price=2.0)
    app.settings.save({**config, "task_routing": "llm"})
    provider = Mock()
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: provider)
    try:
        yield root, app, provider
    finally:
        for store in app.stores.values():
            store.close()


def _design(project, **kwargs):
    root, app, _ = project
    return agent.design(app, "session", root, PROMPT, PLAN, threading.Event(), **kwargs)


def test_direct_design_is_independent_ordered_and_metered(project):
    root, app, provider = project
    provider.return_value = _reply(REGRESSION, FIX)
    assert _design(project, compare=True) == [FIX, REGRESSION]
    assert provider.call_count == 1
    role, request = provider.call_args.args
    assert role == "strong"
    assert [m["role"] for m in request["messages"]] == ["system", "user"]
    assert json.loads(request["messages"][1]["content"]) == {
        "task": PROMPT,
        "criteria": [{"id": c["id"], "text": c["text"]} for c in PLAN],
    }
    assert request["response_format"]["json_schema"]["name"] == "independent_tests"
    assert request["response_format"]["json_schema"]["strict"]
    assert {tool["function"]["name"] for tool in request["tools"]} == {"read_file", "glob"}
    assert not list(root.iterdir())
    step = app.stores["live"].session_detail("session")["steps"][0]
    assert step["worker"] == "delegate" and step["requested_route"] == "strong"
    assert step["cost_usd"] == pytest.approx(0.000188)
    assert [c["phase"] for c in step["calls"]] == ["direct"]


def test_reads_do_not_import_or_modify_the_original_project(project):
    root, _, provider = project
    source = "raise RuntimeError('do not import')\n" + "#" * 8100
    path = root / "csv_fields.py"
    path.write_bytes(source.encode())
    provider.side_effect = [
        _tool("glob", pattern="**/*.py"),
        _tool("read_file", path=path.name),
        _reply(FIX, REGRESSION),
    ]
    assert _design(project) == [FIX, REGRESSION]
    assert {call.args[0] for call in provider.call_args_list} == {"strong"}
    history = provider.call_args.args[1]["messages"]
    assert json.loads(history[3]["content"]) == {"files": [path.name]}
    page = json.loads(history[5]["content"])
    assert page["output"] == source[:8000] and page["next_offset"] == 8000
    assert path.read_text() == source and list(root.iterdir()) == [path]


def test_read_limit_forces_final_answer_and_failure_does_not_retry(project):
    _, _, provider = project
    provider.return_value = _tool("glob", pattern="*.py")
    with pytest.raises(ValueError, match=ERROR):
        _design(project)
    assert provider.call_count == agent.MAX_READS + 1
    assert "tools" not in provider.call_args.args[1]


@pytest.mark.parametrize(
    "bad",
    [
        _tool("read_file", path="../private.txt"),
        _tool("glob", pattern="../*"),
        _tool("edit", path="changed.py", oldString="", newString="pass"),
        _tool("run_tests", runner="pytest"),
        _reply(FIX, REGRESSION, refusal="declined"),
        _reply(FIX),
        _reply(FIX, FIX),
        _reply(FIX, {**REGRESSION, "id": "AC3"}),
        _reply(FIX, {**REGRESSION, "kind": "other"}),
        _reply(FIX, {**REGRESSION, "passed": True}),
        _reply(FIX, {**REGRESSION, "source": "x" * (agent.MAX_SOURCE + 1)}),
        _reply(content="{"),
        RuntimeError("provider failed with private details"),
    ],
)
def test_invalid_steps_fail_closed_and_do_not_access_external_files(project, bad):
    root, _, provider = project
    (root.parent / "private.txt").write_text("private contents")
    provider.side_effect = [bad, _reply(FIX, REGRESSION)]
    with pytest.raises(ValueError, match=ERROR):
        _design(project)
    assert provider.call_count == 1 and not list(root.iterdir())


def test_stop_and_regression_only_comparison(project):
    root, app, provider = project
    stopped = threading.Event()
    stopped.set()
    with pytest.raises(ValueError, match=ERROR):
        agent.design(app, "session", root, PROMPT, PLAN, stopped)
    provider.assert_not_called()
    regression = {**FIX, "kind": "regression"}
    provider.return_value = _reply(regression, REGRESSION)
    assert _design(project) == [regression, REGRESSION]
    with pytest.raises(ValueError, match=ERROR):
        _design(project, compare=True)


@pytest.mark.parametrize(
    "source",
    [
        "with self.assertRaises(ValueError):\n    parse(None)",
        "self.assertRaises(TypeError, parse, 1)",
        "self.assertEqual(len(parse('a,b')), 2)",
        "self.assertTrue(parse('a,b')[0] == 'a')",
    ],
)
def test_real_project_checks(project, source):
    _, _, provider = project
    test = {**FIX, "source": "from csv_fields import parse\n" + source}
    provider.return_value = _reply(test, REGRESSION)
    assert _design(project) == [test, REGRESSION]


@pytest.mark.parametrize(
    "body",
    [
        "parse('x')",
        "class Wrapper: pass",
        "def test_base(): self.assertTrue(parse('x'))",
        "self.assertEqual(",
        "if False: self.assertTrue(parse('x'))",
        "self.skipTest('no')\nself.assertTrue(parse('x'))",
        "exit(0)\nself.assertTrue(parse('x'))",
        "self.assertEqual = parse\nself.assertEqual(1, 2)",
        "self.assertTrue(True)",
        "self.assertEqual(parse('a'), parse('a'))",
        "a = parse('a')\nb = a\nself.assertEqual(a, b)",
        "a = 1\nself.assertEqual(a, 1)",
        "self.assertTrue(parse)",
        "self.assertTrue(parse('a') or True)",
        "with self.assertRaises(ValueError):\n    raise ValueError()",
        "with self.assertRaises(Exception):\n    parse(None)",
        "import os\nself.assertEqual(os.system('echo test'), 0)",
    ],
)
def test_nonchecks_and_bypasses_rejected(body):
    with pytest.raises((SyntaxError, ValueError)):
        agent._validate_body("from csv_fields import parse\n" + body)
