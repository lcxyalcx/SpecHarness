"""Exercise turn-level routing through the real gateway and SQLite replay store."""

import json
from unittest.mock import Mock

import pytest

from specharness.app import Application
from specharness.native_chat import READ_ONLY_TOOLS, TOOLS

REFACTOR_ZH = "帮我重构整个项目的分布式调度架构"
REFACTOR_EN = "Refactor the distributed scheduling architecture across the entire repository."


@pytest.fixture
def app(tmp_path):
    instance = Application(tmp_path)
    try:
        yield instance
    finally:
        for store in instance.stores.values():
            store.close()


def tool_reply(name, **arguments):
    function = {"name": name, "arguments": json.dumps(arguments)}
    call = {"id": f"call_{name}", "type": "function", "function": function}
    message = {"role": "assistant", "content": None, "tool_calls": [call]}
    return {"choices": [{"message": message, "finish_reason": "tool_calls"}]}


@pytest.mark.parametrize("prompt", [REFACTOR_ZH, REFACTOR_EN], ids=["zh", "en"])
def test_local_refactor_starts_strong_once_and_resumes_readonly_routing(app, prompt):
    upstream = Mock(
        side_effect=[
            tool_reply("glob", pattern="**/*.py"),
            tool_reply("read_file", path="scheduler.py"),
        ]
    )
    request = {"messages": [{"role": "user", "content": prompt}], "tools": TOOLS}
    response, first = app.step(request, "project", request_id="start", complete=upstream)
    assert first["requested_route"] == "auto"
    assert first["route"] == "strong"
    assert [(c["role"], c["phase"]) for c in first["calls"]] == [("strong", "direct")]
    assessment = first["task_assessment"]
    assert assessment["source"] == "local"
    assert assessment["kind"] == "refactor"
    assert assessment["complexity"] == "high"
    assert assessment["estimated_steps"] == "6+"
    assert assessment["initial_route"] == "strong"
    assert isinstance(assessment["signals"], list) and assessment["signals"]

    replay = app.step(request, "project", request_id="start", complete=upstream)
    assert replay == (response, first)
    upstream.assert_called_once()

    receipt = {
        "role": "tool",
        "tool_call_id": "call_glob",
        "content": '{"files":["scheduler.py"]}',
    }
    history = [*request["messages"], response["choices"][0]["message"], receipt]
    _, second = app.step({**request, "messages": history}, "project", complete=upstream)
    assert second["route"] == "weak"
    assert [call.args[0] for call in upstream.call_args_list] == ["strong", "weak"]
    steps = app.stores["live"].session_detail("project")["steps"]
    assert [step["route"] for step in steps] == ["strong", "weak"]
    assert steps[0]["task_assessment"] == assessment
    assert not steps[1].get("task_assessment")


def test_new_user_turn_is_assessed_from_the_latest_request(app):
    reply = {"role": "assistant", "content": "Which scheduler should I inspect first?"}
    upstream = Mock(return_value={"choices": [{"message": reply, "finish_reason": "stop"}]})
    history = []
    for prompt in (REFACTOR_ZH, "What does FIFO mean?", REFACTOR_EN):
        history = [*history, {"role": "user", "content": prompt}]
        response, _ = app.step({"messages": history, "tools": TOOLS}, "turns", complete=upstream)
        history = [*history, response["choices"][0]["message"]]
    assert [call.args[0] for call in upstream.call_args_list] == ["strong", "weak", "strong"]
    steps = app.stores["live"].session_detail("turns")["steps"]
    assert steps[-1]["task_assessment"]["kind"] == "refactor"


@pytest.mark.parametrize(
    "mode,hints",
    [
        ("off", {}),
        ("local", {"route": "weak"}),
        ("local", {"worker": "delegate"}),
    ],
    ids=["disabled", "explicit-weak", "readonly-delegate"],
)
def test_task_routing_leaves_other_paths_alone(app, mode, hints):
    app.settings.save({**app.settings.read(), "task_routing": mode})
    upstream = Mock(return_value=tool_reply("glob", pattern="**/*.py"))
    request = {
        "messages": [{"role": "user", "content": REFACTOR_ZH}],
        "tools": READ_ONLY_TOOLS if hints.get("worker") == "delegate" else TOOLS,
        "spec_harness": hints,
    }
    _, decision = app.step(request, "override", complete=upstream)
    assert decision["route"] == "weak"
    assert not decision.get("task_assessment")
    upstream.assert_called_once()
    assert upstream.call_args.args[0] == "weak"
