"""Opening model selection, classifier failure handling and request isolation."""

import json
from unittest.mock import Mock

import pytest

from specharness.app import Application, Problem
from specharness.config import DEFAULT, Settings, validate
from specharness.engine import run_step
from specharness.task_routing import MAX_TASK_CHARS, local_assessment

HIGH = {
    "kind": "design",
    "complexity": "high",
    "estimated_steps": "6+",
    "signals": ["architecture", "compatibility"],
}
LOW = {"kind": "lookup", "complexity": "low", "estimated_steps": "1-2", "signals": []}
TASK = {"role": "user", "content": "重构整个项目的调度架构"}
POLICY = {**DEFAULT, "task_routing": "llm"}


def reply(content="OK"):
    return {
        "choices": [
            {"finish_reason": "stop", "message": {"role": "assistant", "content": content}}
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3},
    }


def step(request, provider, **options):
    return run_step(
        request, complete=provider, policy=POLICY, session_id="test", step_index=9, **options
    )[1]


def test_upgrade_preserves_settings_and_rejects_invalid_modes(tmp_path):
    original = {**DEFAULT, "escalate_after": 4}
    del original["task_routing"]
    (tmp_path / "config.json").write_text(json.dumps(original), encoding="utf-8")
    settings = Settings(tmp_path)
    assert settings.read() == {**original, "task_routing": "local"}
    for mode in ("llm", "off", "local"):
        settings.save({**original, "task_routing": mode})
        assert Settings(tmp_path).read()["task_routing"] == mode
    for value in (True, [], "invalid"):
        with pytest.raises(ValueError):
            validate({**original, "task_routing": value})


@pytest.mark.parametrize(
    "text,kind,level,route",
    [
        ("Explain the architecture of the distributed system.", "lookup", "low", "weak"),
        ("请帮我查找重构整个项目的设计文档", "lookup", "low", "weak"),
        ("Refactor a local helper function", "refactor", "medium", "weak"),
        ("修改一处拼写错误", "change", "medium", "weak"),
        ("Design a distributed job scheduler", "design", "high", "strong"),
        ("Migrate all services with zero downtime", "migration", "high", "strong"),
        ("排查跨服务故障，然后验证", "diagnosis", "high", "strong"),
    ],
)
def test_local_cues(text, kind, level, route):
    result = local_assessment(text)
    assert (result["kind"], result["complexity"], result["initial_route"]) == (kind, level, route)


@pytest.mark.parametrize(
    "value,route",
    [
        (HIGH, "strong"),
        ({**HIGH, "complexity": "medium"}, "strong"),
        ({**HIGH, "complexity": "medium", "estimated_steps": "3-5"}, "weak"),
        (LOW, "weak"),
    ],
)
def test_llm_chooses_only_first_executor_and_receives_bounded_user_text(value, route):
    provider = Mock(side_effect=[reply(json.dumps(value)), reply()])
    content = [
        {"type": "text", "text": "x" * (MAX_TASK_CHARS + 1)},
        {"type": "image_url", "image_url": {"url": "private-file"}},
    ]
    request = {
        "messages": [
            {"role": "system", "content": "internal instructions"},
            TASK,
            {"role": "assistant", "content": "previous reply"},
            {"role": "user", "content": content},
        ],
        "tools": [{"type": "function", "function": {"name": "project_tool"}}],
        "spec_harness": {"route": "auto"},
    }
    decision = step(request, provider)
    assert decision["task_assessment"] == {**value, "initial_route": route, "source": "llm"}
    assert decision["route"] == route
    assert [c["role"] for c in decision["calls"]] == ["weak", route]
    classify, execute = [call.args[1] for call in provider.call_args_list]
    assert "tools" not in classify and "spec_harness" not in classify
    assert len(classify["messages"]) == 2
    assert json.loads(classify["messages"][-1]["content"]) == {"task": "x" * MAX_TASK_CHARS}
    assert classify["response_format"]["json_schema"]["strict"] is True
    assert execute == {"messages": request["messages"], "tools": request["tools"]}


@pytest.mark.parametrize(
    "response,status",
    [
        (TimeoutError(), "error"),
        (reply("not JSON"), "invalid"),
        (reply(json.dumps({**LOW, "route": "weak"})), "invalid"),
        (reply(json.dumps({**LOW, "signals": ["user-supplied text"]})), "invalid"),
        (reply(json.dumps({**LOW, "signals": ["architecture"] * 2})), "invalid"),
        ({"choices": []}, "invalid"),
    ],
)
def test_bad_classifier_uses_local_rules_and_preserves_attempt(response, status):
    provider = Mock(side_effect=[response, reply()])
    result = step({"messages": [TASK]}, provider)
    assert result["route"] == "strong"
    assert result["task_assessment"]["source"] == "fallback"
    assert [(c["phase"], c["status"]) for c in result["calls"]] == [
        ("classify", status),
        ("direct", "ok"),
    ]


@pytest.mark.parametrize(
    "hints,expected",
    [
        ({"route": "weak"}, ["draft"]),
        ({"route": "strong"}, ["direct"]),
        ({"route": "review"}, ["draft", "review"]),
        ({"worker": "delegate"}, ["draft"]),
        ({"risk": "medium"}, ["draft", "review"]),
        ({"risk": "high"}, ["direct"]),
    ],
)
def test_hints_and_delegates_skip_llm(hints, expected):
    provider = Mock(side_effect=[reply(), reply('{"repairs":[]}')])
    result = step({"messages": [TASK], "spec_harness": hints}, provider)
    assert [call["phase"] for call in result["calls"]] == expected
    assert "task_assessment" not in result


def test_auxiliary_followups_and_failure_recovery_skip_classifier():
    for messages, failures, route in [
        ([{"role": "system", "content": "You are a title generator."}, TASK], 0, "weak"),
        ([TASK, {"role": "tool", "content": "success"}], 0, "weak"),
        ([TASK], 2, "strong"),
    ]:
        provider = Mock(return_value=reply())
        result = step({"messages": messages}, provider, failure_streak=failures)
        assert result["route"] == route
        assert "task_assessment" not in result
        provider.assert_called_once()


def test_failed_executor_accounting_keeps_classification_and_actual_route(tmp_path):
    app = Application(tmp_path)
    provider = Mock(side_effect=[reply(json.dumps(HIGH)), TimeoutError()])
    try:
        with pytest.raises(Problem):
            app.step({"messages": [TASK]}, "case", config=POLICY, complete=provider)
        saved = app.stores["live"].session_detail("case")["steps"][0]
        assert saved["status"] == "failed" and saved["route"] == "strong"
        assert saved["task_assessment"]["source"] == "llm"
        assert [c["phase"] for c in saved["calls"]] == ["classify", "direct"]
        assert saved["cost_usd"] is None
        assert TASK["content"] not in json.dumps(saved, ensure_ascii=False)
    finally:
        for store in app.stores.values():
            store.close()
