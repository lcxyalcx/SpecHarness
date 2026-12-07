import json
import threading

import pytest

from specharness.app import Application
from specharness.native_chat import DELEGATE_STEPS, DELEGATE_TOOL, delegate_readonly, run_turn

ARGS = {
    "objective": "Find the observed value in answer.txt.",
    "acceptance_criteria": "Give the value and its source path.",
    "complexity": "routine",
}


def completion(content=None, *, action=None, args=None):
    message = {"role": "assistant", "content": content}
    if action:
        message["tool_calls"] = [
            {
                "id": "tool",
                "type": "function",
                "function": {"name": action, "arguments": json.dumps(args)},
            }
        ]
    return {"choices": [{"message": message, "finish_reason": "tool_calls" if action else "stop"}]}


@pytest.mark.parametrize(
    ("complexity", "initial_role"), [("routine", "weak"), ("critical", "strong")]
)
def test_parent_receives_evidence_and_child_calls_share_trace(
    tmp_path, monkeypatch, complexity, initial_role
):
    project = tmp_path / "project"
    project.mkdir()
    (project / "nested").mkdir()
    (project / "answer.txt").write_text("value=42", encoding="utf-8")
    app = Application(tmp_path / "data")
    child_roles = []
    received = []

    def complete(role, request):
        if request.get("response_format"):
            return completion('{"repairs":[]}')
        tools = {tool["function"]["name"] for tool in request["tools"]}
        is_child = "read-only subagent" in request["messages"][0]["content"]
        last = request["messages"][-1]
        if is_child:
            assert tools == {"glob", "read_file"}
            assert request["parallel_tool_calls"] is False
            child_roles.append(role)
            if last["role"] == "tool":
                assert json.loads(last["content"]) == {"ok": True, "output": "value=42"}
                return completion("answer.txt records value=42.")
            assert json.loads(last["content"])["acceptance_criteria"] == ARGS["acceptance_criteria"]
            return completion(action="read_file", args={"path": "answer.txt"})
        assert DELEGATE_TOOL in tools
        if last["role"] == "tool":
            received.append(json.loads(last["content"]))
            return completion("The value in answer.txt is 42.")
        return completion(action=DELEGATE_TOOL, args={**ARGS, "complexity": complexity})

    gateway_step = app.step

    def step(req, sid):
        if "read-only subagent" in req["messages"][0]["content"]:
            assert req["spec_harness"]["worker"] == "delegate"
        return gateway_step(req, sid, complete=complete)

    monkeypatch.setattr(app, "step", step)
    events = []
    try:
        run_turn(
            app,
            {
                "project": str(project / "nested" / ".."),
                "id": "native-delegation",
                "events": [{"kind": "user", "text": "Investigate the project value."}],
            },
            lambda *event: events.append(event),
            lambda _: pytest.fail("A read-only investigation must not request write approval"),
            threading.Event(),
        )
        assert child_roles == [initial_role, "weak"]
        assert received == [
            {
                "ok": True,
                "status": "completed",
                "output": "answer.txt records value=42.",
                "evidence": [{"tool": "read_file", "target": "answer.txt", "result": "value=42"}],
            }
        ]
        assert app.stores["live"].next_step("native-delegation") == 5
        assert events[-1] == ("text", "The value in answer.txt is 42.")
    finally:
        for store in app.stores.values():
            store.close()


def test_mixed_parent_actions_are_reviewed_and_require_write_permission(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    source = project / "answer.txt"
    source.write_text("value=42", encoding="utf-8")
    app = Application(tmp_path / "data")
    timeline = []

    def complete(role, request):
        messages = request["messages"]
        last = messages[-1]
        if request.get("response_format"):
            evidence = json.loads(last["content"])
            tool_targets = {
                seg["value"]["name"] for seg in evidence["segments"] if seg["kind"] == "tool_call"
            }
            if tool_targets:
                assert role == "strong"
                assert tool_targets == {DELEGATE_TOOL, "edit"}
                timeline.append("review")
            return completion('{"repairs":[]}')
        if "read-only subagent" in messages[0]["content"]:
            if last["role"] == "tool":
                return completion("answer.txt records value=42.")
            timeline.append("delegate")
            return completion(action="read_file", args={"path": "answer.txt"})
        if last["role"] == "tool":
            assert json.loads(messages[-2]["content"])["status"] == "completed"
            assert json.loads(last["content"])["declined"]
            return completion("The file remains unchanged.")
        reply = completion(action=DELEGATE_TOOL, args=ARGS)
        write = completion(
            action="edit", args={"path": "answer.txt", "oldString": "value=42", "newString": "new"}
        )
        call = write["choices"][0]["message"]["tool_calls"][0]
        reply["choices"][0]["message"]["tool_calls"].append({**call, "id": "edit"})
        return reply

    gateway_step = app.step
    monkeypatch.setattr(app, "step", lambda req, sid: gateway_step(req, sid, complete=complete))

    def decline(prompt):
        assert "-value=42" in prompt and "+new" in prompt
        assert source.read_text(encoding="utf-8") == "value=42"
        timeline.append("permission")
        return False

    try:
        run_turn(
            app,
            {
                "project": str(project),
                "id": "mixed-actions",
                "events": [{"kind": "user", "text": "Investigate and change the value."}],
            },
            lambda *_: None,
            decline,
            threading.Event(),
        )
        assert timeline == ["review", "delegate", "permission"]
        assert source.read_text(encoding="utf-8") == "value=42"
    finally:
        for store in app.stores.values():
            store.close()


@pytest.mark.parametrize(
    "script",
    [
        [completion("Conclusion without reading.")],
        [completion(action="glob", args={"pattern": "*.txt"}), completion("Imaginary data.")],
        [completion(action="edit", args={"path": "escape.txt", "oldString": "", "newString": "x"})],
        [completion(action=DELEGATE_TOOL, args=ARGS)],
        [completion(action="glob", args={"pattern": "*.txt"})] * DELEGATE_STEPS,
    ],
    ids=["no-evidence", "missing-files", "write", "recursion", "budget"],
)
def test_child_rejects_unchecked_outputs_and_out_of_scope_actions(tmp_path, monkeypatch, script):
    responses = iter(script)
    monkeypatch.setattr("specharness.native_chat.model_step", lambda *_: next(responses))
    outcome = delegate_readonly(None, "sid", tmp_path, ARGS, threading.Event())
    assert outcome["ok"] is False and outcome["status"] == "failed"
    assert "output" not in outcome and "evidence" not in outcome
    assert list(tmp_path.iterdir()) == []


def test_stop_during_child_discards_the_late_result(tmp_path, monkeypatch):
    (tmp_path / "answer.txt").write_text("value=42", encoding="utf-8")
    stopped = threading.Event()

    def step(app, request, sid, cancel):
        if request["messages"][-1]["role"] == "user":
            return completion(action="read_file", args={"path": "answer.txt"})
        cancel.set()
        return completion("answer.txt records value=42.")

    monkeypatch.setattr("specharness.native_chat.model_step", step)
    outcome = delegate_readonly(None, "sid", tmp_path, ARGS, stopped)
    assert outcome["ok"] is False and outcome["status"] == "failed"
    assert "output" not in outcome
