import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from specharness.app import Application, Problem
from specharness.workspace_checks import load_workspace_checks

SESSION = "local-patch-proof"
TOOL = {
    "type": "function",
    "function": {
        "name": "edit",
        "parameters": {
            "type": "object",
            "properties": {k: {"type": "string"} for k in ("path", "oldString", "newString")},
            "required": ["path", "oldString", "newString"],
        },
    },
}


def trusted_project(directory, python):
    project = directory / "project"
    package = project / "src" / "rounding"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    target = package / "maths.py"
    target.write_text("value = 1\n", encoding="utf-8")
    observations = directory / "public-runs.jsonl"
    public = directory / "public_rounding.py"
    public.write_text(
        "import json, sys\nfrom pathlib import Path\nfrom rounding import maths\n"
        f"with Path({str(observations)!r}).open('a', encoding='utf-8') as log:\n"
        "    print(json.dumps([sys.executable, str(maths.__file__), maths.value]), file=log)\n"
        "assert sys.flags.isolated\n"
        "assert Path(maths.__file__).resolve() == Path('src/rounding/maths.py').resolve()\n"
        "assert maths.value == 7, 'public requirement expects seven'\n",
        encoding="utf-8",
    )
    policy = directory / "trusted.json"
    policy.write_text(
        json.dumps(
            {
                "trusted": True,
                "project": str(project),
                "session": SESSION,
                "watch": ["src"],
                "python": str(python),
                "import_roots": ["src"],
                "check_paths": ["src/rounding/maths.py"],
                "public_scripts": [str(public)],
                "max_repairs": 2,
                "repair_limit": 4,
                "task": "Set the public rounding result to seven.",
            }
        ),
        encoding="utf-8",
    )
    return policy, target, observations


def completion(role, payload):
    if (
        payload.get("response_format", {}).get("json_schema", {}).get("name")
        == "postcheck_local_edits"
    ):
        data = json.loads(payload["messages"][1]["content"])
        (hunk,) = data["hunks"]
        assert role == "strong" and hunk["path"] == "src/rounding/maths.py"
        assert "value = 2" in hunk["text"]
        content = json.dumps(
            {"edits": [{"id": hunk["id"], "old": "value = 2", "new": "value = 7"}]}
        )
        msg = {"role": "assistant", "content": content}
    elif any(m["role"] == "tool" for m in payload["messages"]):
        assert any(
            "Postcheck repaired" in str(m["content"])
            for m in payload["messages"]
            if m["role"] == "system"
        )
        msg = {"role": "assistant", "content": "The public test passed."}
    else:
        msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "land-first-edit",
                    "type": "function",
                    "function": {
                        "name": "edit",
                        "arguments": json.dumps(
                            {
                                "path": "src/rounding/maths.py",
                                "oldString": "value = 1",
                                "newString": "value = 2",
                            }
                        ),
                    },
                }
            ],
        }
    return {
        "id": "local-test",
        "object": "chat.completion",
        "created": 1,
        "model": role,
        "choices": [
            {
                "index": 0,
                "message": msg,
                "finish_reason": "tool_calls" if "tool_calls" in msg else "stop",
            }
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
    }


def edit_and_replay(send, target, observations):
    first = {
        "model": "specharness",
        "tools": [TOOL],
        "messages": [{"role": "user", "content": "Fix the rounding result."}],
        "spec_harness": {"route": "weak"},
    }
    response = send(first, "act-1")
    message = response["choices"][0]["message"]
    (tool,) = message["tool_calls"]
    args = json.loads(tool["function"]["arguments"])
    assert target.as_posix().endswith(args["path"]) and not observations.exists()
    target.write_text(
        target.read_text().replace(args["oldString"], args["newString"]), encoding="utf-8"
    )
    second = {
        **first,
        "spec_harness": {"route": "strong"},
        "messages": [
            *first["messages"],
            message,
            {"role": "tool", "tool_call_id": tool["id"], "content": "Edited src/rounding/maths.py"},
        ],
    }
    response = send(second, "act-2")
    assert response["choices"][0]["message"]["content"] == "The public test passed."
    assert response["usage"]["total_tokens"] == 16
    assert target.read_text() == "value = 7\n"
    recorded = [json.loads(r) for r in observations.read_text(encoding="utf-8").splitlines()]
    assert [row[2] for row in recorded] == [2, 7]
    assert send(second, "act-2") == response
    assert observations.read_text(encoding="utf-8").count("\n") == 2
    return second, recorded


def test_application_materialized_tool_repair_replay_and_isolation(tmp_path):
    policy, target, observations = trusted_project(tmp_path, sys.executable)
    session, hook = load_workspace_checks(policy)
    app = Application(tmp_path / "data")
    app.workspaces[session] = hook
    recorded = []
    events = []
    hook.on_event = lambda *args: events.append(args)
    cfg = app.settings.read()
    for role in ["weak", "strong"]:
        cfg[role].update(input_price=2, output_price=4)

    def model(role, request):
        recorded.append(role)
        return completion(role, request)

    def send(request, key):
        return app.step(request, session, request_id=key, complete=model, config=cfg)[0]

    try:
        second, runs = edit_and_replay(send, target, observations)
        assert recorded == ["weak", "strong", "strong"] and hook.remaining == 3
        assert all(Path(r[0]).samefile(sys.executable) for r in runs)
        assert len(events) == 1 and events[0][1:2] == ("after_patch",)
        with pytest.raises(Problem) as error:
            send({**second, "stream": True}, "act-2")
        assert error.value.status == 409 and len(recorded) == 3
        detail = app.stores["live"].session_detail(session)
        assert len(detail["steps"]) == 2
        phases = [call["phase"] for step in detail["steps"] for call in step["calls"]]
        assert phases.count("postcheck_repair") == 1
        assert detail["cost_usd"] == pytest.approx(3 * (5 * 2 + 3 * 4) / 1e6)
    finally:
        for store in app.stores.values():
            store.close()


def assistant_reply(role, content=None, tool=None):
    msg = {"role": "assistant", "content": content}
    if tool:
        name, args = tool
        msg["tool_calls"] = [
            {
                "id": "next-action",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ]
    return {
        "id": "fixture",
        "object": "chat.completion",
        "created": 1,
        "model": role,
        "choices": [
            {"index": 0, "message": msg, "finish_reason": "tool_calls" if tool else "stop"}
        ],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
    }


@pytest.mark.parametrize("repeats_forwarder", [False, True])
def test_adaptive_first_edit_localization_preserves_tools_and_blocks_forwarder(
    tmp_path, monkeypatch, repeats_forwarder
):
    policy, target, _ = trusted_project(tmp_path, sys.executable)
    session, hook = load_workspace_checks(policy)
    app = Application(tmp_path / "data")
    hint = "The trusted initial snapshot identifies where the behavior is implemented."
    seen = []
    lookups = []
    task = "Fix the rounding result."
    path = "src/rounding/maths.py"
    edit = ("edit", {"path": path, "oldString": "value = 1", "newString": "value = 5"})
    read = ("read_file", {"path": path})
    request = {
        "messages": [{"role": "user", "content": task}],
        "tools": [TOOL, {"type": "function", "function": {"name": "read_file"}}],
        "tool_choice": "auto",
        "response_format": {"type": "json_object"},
    }

    def locate(user_task, files):
        lookups.append(user_task)
        assert user_task == task and files == hook.initial["files"] and path in files
        return SimpleNamespace(
            prompt=hint,
            wrong_layer=lambda parts: any(
                part.kind == "tool_call" and part.value["name"] == "edit" for part in parts
            ),
        )

    def model(role, body):
        seen.append((role, body))
        assert body["tools"] == request["tools"]
        assert body["tool_choice"] == request["tool_choice"]
        assert body["response_format"] == request["response_format"]
        action = edit if len(seen) == 1 or repeats_forwarder else read
        return assistant_reply(role, tool=action)

    monkeypatch.setattr("specharness.workspace_checks.locate_first_edit", locate)
    try:
        if repeats_forwarder:
            with pytest.raises(Problem, match="first edit targets a forwarding method"):
                app.step(request, session, workspace=hook, complete=model)
            assert [role for role, _ in seen] == ["weak", "strong"]
            detail = app.stores["live"].session_detail(session)
            assert detail["steps"][0]["route"] == "strong"
            assert [c["status"] for c in detail["steps"][0]["calls"]] == ["invalid", "invalid"]
        else:
            response, decision = app.step(request, session, workspace=hook, complete=model)
            assert (
                response["choices"][0]["message"]["tool_calls"][0]["function"]["name"]
                == "read_file"
            )
            assert decision["reason"] == "first edit targets a forwarding method"
            assert [role for role, _ in seen] == ["weak", "strong"]

        assert all(body["messages"][0] == {"role": "system", "content": hint} for _, body in seen)
        assert (
            "discarded draft targeted a forwarding method" in seen[1][1]["messages"][1]["content"]
        )
        assert target.read_text() == "value = 1\n"
        if not repeats_forwarder:
            app.step(request, session, workspace=hook, complete=model)
            assert seen[-1][1]["messages"][0]["content"] == hint
            app.step(
                {**request, "spec_harness": {"route": "strong"}},
                session,
                workspace=hook,
                complete=model,
            )
            assert seen[-1][1]["messages"] == request["messages"]
            target.write_text("value = 7\n", encoding="utf-8")
            app.step(request, session, workspace=hook, complete=model)
            assert all(message["content"] != hint for message in seen[-1][1]["messages"])
        assert lookups == [task]
    finally:
        for store in app.stores.values():
            store.close()


@pytest.mark.parametrize(
    "hint,expected_role", [("auto", "strong"), ("weak", "weak"), ("strong", "strong")]
)
def test_failed_patch_hands_off_only_to_assigned_model_and_holds_final(
    tmp_path, hint, expected_role
):
    from specharness.workspace_checks import RECOVERY_RETRY

    policy, target, observations = trusted_project(tmp_path, sys.executable)
    other = target.with_name("unrelated.py")
    other.write_text("private_test_marker = 7765432\n", encoding="utf-8")
    session, hook = load_workspace_checks(policy)
    hook.remaining = 1
    app = Application(tmp_path / "data")
    app.workspaces[session] = hook
    request = {
        "model": "specharness",
        "messages": [{"role": "user", "content": "Which value should rounding use?"}],
        "tools": [TOOL],
        "spec_harness": {"route": hint},
    }
    trace = []
    action = None

    def model(role, body):
        trace.append((role, body))
        if body.get("response_format"):
            return assistant_reply(role, "{}")  # Unusable local repair.
        if action is not None:
            return assistant_reply(role, tool=action)
        return assistant_reply(role, "All checks pass." if hook.pending else "The value is seven.")

    def send(body, key):
        return app.step(
            body,
            session,
            request_id=key,
            complete=model,
            config={**app.settings.read(), "sample_rate": 0},
        )

    try:
        send(request, "pre-edit")
        target.write_text("value = 2\n", encoding="utf-8")
        failed, details = send(request, "false-final")
        assert failed["choices"][0]["message"]["content"].startswith("补丁未通过")
        assert "All checks pass" not in str(failed)
        assert failed["usage"]["total_tokens"] == 30
        assert details["status"] == "failed" and details["requested_route"] == hint
        assert (
            details["route"] == expected_role
            and details["reason"] == "workspace postcheck recovery"
        )
        repair, continued, retried = details["calls"]
        assert (repair["phase"], repair["role"], repair["status"]) == (
            "postcheck_repair",
            expected_role,
            "invalid",
        )
        assert (continued["role"], continued["route_reason"]) == (expected_role, details["reason"])
        assert (retried["role"], retried["route_reason"]) == (expected_role, details["reason"])
        assert RECOVERY_RETRY in trace[-1][1]["messages"][0]["content"]
        evidence = trace[-2][1]["messages"][0]["content"]
        assert evidence in (m["content"] for m in trace[-1][1]["messages"])
        assert all(
            s in evidence for s in ("public requirement expects seven", "value = 2", "value = 1")
        )
        assert "7765432" not in evidence and len(evidence) < 9500
        count = len(trace)
        assert send(request, "false-final")[0] == failed and len(trace) == count
        with pytest.raises(Problem, match="重新复检"):
            send(request, "pre-edit")
        no_tools = {k: v for k, v in request.items() if k != "tools"}
        assert send(no_tools, "without-tools")[1]["status"] == "failed" and len(trace) == count
        assert observations.read_text(encoding="utf-8").count("\n") == 1

        # Even a full rollback to the initial, failing workspace must earn a fresh pass.
        target.write_text("value = 1\n", encoding="utf-8")
        action = (
            "edit",
            {"path": "src/rounding/maths.py", "oldString": "value = 1", "newString": "value = 7"},
        )
        recovery, details = send(request, "actual-repair")
        assert recovery["choices"][0]["finish_reason"] == "tool_calls"
        assert [c["role"] for c in details["calls"]] == [expected_role]
        assert hook.pending and hook.remaining == 0
        (tool,) = recovery["choices"][0]["message"]["tool_calls"]
        args = json.loads(tool["function"]["arguments"])
        target.write_text(
            target.read_text().replace(args["oldString"], args["newString"]), encoding="utf-8"
        )
        action = None
        passed, details = send(request, "verified-final")
        assert passed["choices"][0]["message"]["content"] == "The value is seven."
        assert details["route"] == ("weak" if hint == "auto" else hint)
        assert hook.pending is None and hook.recovery_turns == 0
        assert [
            json.loads(row)[2] for row in observations.read_text(encoding="utf-8").splitlines()
        ] == [2, 1, 7]
        steps = app.stores["live"].session_detail(session)["steps"]
        assert [s["status"] for s in steps] == [
            "completed",
            "failed",
            "failed",
            "completed",
            "completed",
        ]
    finally:
        for store in app.stores.values():
            store.close()


def test_recovery_bound_and_restart_recheck(tmp_path):
    from specharness.workspace_checks import MAX_RECOVERY_TURNS

    policy, target, _ = trusted_project(tmp_path, sys.executable)
    session, hook = load_workspace_checks(policy)
    hook.remaining = 0
    app = Application(tmp_path / "state")
    app.workspaces[session] = hook
    read = {
        "type": "function",
        "function": {"name": "read", "parameters": {"type": "object", "properties": {}}},
    }
    request = {"messages": [{"role": "user", "content": "Fix."}], "tools": [read]}
    seen = []

    def model(role, body):
        seen.append(role)
        return assistant_reply(role, tool=("read", {}))

    try:
        target.write_text("value = 2\n", encoding="utf-8")
        for _ in range(MAX_RECOVERY_TURNS):
            reply, decision = app.step(request, session, complete=model)
            assert reply["choices"][0]["finish_reason"] == "tool_calls"
            assert decision["route"] == "strong"
        reply, decision = app.step(request, session, complete=model)
        assert decision["status"] == "failed" and not decision["calls"]
        assert seen == ["strong"] * MAX_RECOVERY_TURNS
        assert hook.pending is not None
        # The file and its failing contents are now the new listener's initial snapshot.
        _, restarted = load_workspace_checks(policy)
        app.workspaces[session] = restarted
        reply, decision = app.step(request, session, complete=model)
        assert restarted.pending and decision["reason"] == "workspace postcheck recovery"
        assert decision["route"] == "strong" and seen[-1] == "strong"
    finally:
        for store in app.stores.values():
            store.close()


def test_opening_recovery_stop_gets_one_tool_request(tmp_path):
    from specharness.workspace_checks import RECOVERY_RETRY

    policy, target, _ = trusted_project(tmp_path, sys.executable)
    session, hook = load_workspace_checks(policy)
    hook.remaining = 0
    app = Application(tmp_path / "state")
    app.workspaces[session] = hook
    read = {
        "type": "function",
        "function": {"name": "read", "parameters": {"type": "object", "properties": {}}},
    }
    request = {"messages": [{"role": "user", "content": "Fix."}], "tools": [read]}
    bodies = []

    def model(role, body):
        bodies.append(body)
        if len(bodies) == 1:
            return assistant_reply(role, content="Done. The public check passes.")
        return assistant_reply(role, tool=("read", {"path": "src/rounding/maths.py"}))

    try:
        target.write_text("value = 2\n", encoding="utf-8")
        reply, decision = app.step(request, session, complete=model)
        assert reply["choices"][0]["finish_reason"] == "tool_calls"
        assert "Done. The public check passes." not in json.dumps(reply)
        assert bodies[0]["tool_choice"] == "required"
        assert "tool_choice" not in bodies[1]
        assert bodies[1]["messages"][0]["content"] == RECOVERY_RETRY
        assert hook.recovery_turns == 2 and len(decision["calls"]) == 2
        assert [call["status"] for call in decision["calls"]] == ["invalid", "ok"]
        assert {call["route_reason"] for call in decision["calls"]} == {
            "workspace postcheck recovery"
        }

        later = []

        def continue_after_work(role, body):
            later.append(body)
            return assistant_reply(role, tool=("read", {"path": "src/rounding/maths.py"}))

        reply, decision = app.step(request, session, complete=continue_after_work)
        assert reply["choices"][0]["finish_reason"] == "tool_calls"
        assert later[0]["tool_choice"] == "required" and len(later) == 1
        assert hook.recovery_turns == 3 and len(decision["calls"]) == 1
    finally:
        for store in app.stores.values():
            store.close()


def test_second_opening_stop_still_fails_closed(tmp_path):
    policy, target, _ = trusted_project(tmp_path, sys.executable)
    session, hook = load_workspace_checks(policy)
    hook.remaining = 0
    app = Application(tmp_path / "state")
    app.workspaces[session] = hook
    read = {
        "type": "function",
        "function": {"name": "read", "parameters": {"type": "object", "properties": {}}},
    }
    request = {"messages": [{"role": "user", "content": "Fix."}], "tools": [read]}
    seen = []

    def model(role, _body):
        seen.append(role)
        return assistant_reply(role, content="Already done.")

    try:
        target.write_text("value = 2\n", encoding="utf-8")
        reply, decision = app.step(request, session, complete=model)
        assert seen == ["strong", "strong"] and decision["status"] == "failed"
        assert hook.recovery_turns == 2
        assert "Already done." not in reply["choices"][0]["message"]["content"]
        assert reply["choices"][0]["message"]["content"].startswith("补丁未通过本地复检")
    finally:
        for store in app.stores.values():
            store.close()


@pytest.mark.parametrize("upstream_status", [400, 422, 503])
def test_recovery_retries_injected_tool_choice_only_on_request_rejections(
    tmp_path, upstream_status
):
    policy, target, _ = trusted_project(tmp_path, sys.executable)
    session, hook = load_workspace_checks(policy)
    hook.remaining = 0
    app = Application(tmp_path / "state")
    app.workspaces[session] = hook
    request = {
        "messages": [{"role": "user", "content": "Fix."}],
        "tool_choice": "auto",
        "tools": [TOOL],
    }
    choices = []

    def model(role, body):
        assert role == "strong"
        choices.append(body["tool_choice"])
        if len(choices) == 1:
            raise Problem(502, "provider rejected request", upstream_status=upstream_status)
        return assistant_reply(
            role,
            tool=("edit", {"path": "src/rounding/maths.py", "oldString": "2", "newString": "7"}),
        )

    try:
        target.write_text("value = 2\n", encoding="utf-8")
        if upstream_status == 503:
            with pytest.raises(Problem, match="provider rejected request"):
                app.step(request, session, complete=model)
            assert choices == ["required"]
        else:
            reply, decision = app.step(request, session, complete=model)
            assert reply["choices"][0]["finish_reason"] == "tool_calls"
            assert choices == ["required", "auto"]
            assert [call["status"] for call in decision["calls"]] == ["error", "ok"]
        assert hook.recovery_turns == len(choices)
    finally:
        for store in app.stores.values():
            store.close()


def test_recovery_separates_candidate_diagnostics_from_working_tree(tmp_path):
    policy, target, _ = trusted_project(tmp_path, sys.executable)
    public = tmp_path / "public_rounding.py"
    public.write_text(
        public.read_text(encoding="utf-8").replace(
            "'public requirement expects seven'", "f'Unexpected value {maths.value}'"
        ),
        encoding="utf-8",
    )
    session, hook = load_workspace_checks(policy)
    hook.remaining = 1
    app = Application(tmp_path / "state")
    app.workspaces[session] = hook
    request = {"messages": [{"role": "user", "content": "Fix."}], "tools": [TOOL]}

    def model(role, body):
        if body.get("response_format"):
            (hunk,) = json.loads(body["messages"][1]["content"])["hunks"]
            return assistant_reply(
                role,
                content=json.dumps(
                    {"edits": [{"id": hunk["id"], "old": "value = 2", "new": "value = 3"}]}
                ),
            )
        feedback = body["messages"][0]["content"]
        assert "Unexpected value 2" in feedback
        assert "isolated_candidate_diagnostics" in feedback and "Unexpected value 3" in feedback
        assert target.read_text(encoding="utf-8") == "value = 2\n"
        return assistant_reply(
            role,
            tool=("edit", {"path": "src/rounding/maths.py", "oldString": "2", "newString": "7"}),
        )

    try:
        target.write_text("value = 2\n", encoding="utf-8")
        reply, decision = app.step(request, session, complete=model)
        assert reply["choices"][0]["finish_reason"] == "tool_calls"
        assert [call["phase"] for call in decision["calls"]] == ["postcheck_repair", "direct"]
    finally:
        for store in app.stores.values():
            store.close()
