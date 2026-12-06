import json
import threading
import time

import pytest

from specharness.app import Application
from specharness.chats import ChatError, Chats
from specharness.native_chat import edit, run_tests, run_turn, within


def wait_for(chats, sid, status):
    end = time.monotonic() + 4
    while time.monotonic() < end:
        data = chats.detail(sid)
        if data["status"] == status:
            return data
        time.sleep(0.015)
    raise AssertionError(chats.detail(sid))


def test_turns_keep_context_and_deduplicate(tmp_path, monkeypatch):
    app = Application(tmp_path)
    seen = []

    def step(req, sid):
        assert "tools" not in req
        seen.append([m["content"] for m in req["messages"][1:]])
        return {"choices": [{"message": {"role": "assistant", "content": "saved"}}]}, {}

    monkeypatch.setattr(app, "step", step)
    sid = app.chats.create("")["id"]
    for i, text in enumerate(["remember", "recall"]):
        app.chats.send(sid, text, str(i), 0)
        wait_for(app.chats, sid, "idle")
        app.chats.send(sid, text, str(i), 0)
    assert seen == [["remember"], ["remember", "saved", "recall"]]
    with pytest.raises(ChatError):
        app.chats.send(sid, "other", "1", 0)
    restored = Chats(tmp_path, app)
    assert [e["kind"] for e in restored.detail(sid)["events"]] == ["user", "assistant"] * 2
    assert restored.list()[0]["title"] == "remember"


@pytest.mark.parametrize("action", ["allow", "deny", "stop"])
def test_native_project_approval(tmp_path, monkeypatch, action):
    app = Application(tmp_path)
    monkeypatch.setattr("specharness.chats.executable", lambda: None)
    project = tmp_path / "work"
    project.mkdir()
    (project / "example.py").write_text("old", encoding="utf-8")

    def step(req, sid):
        if req["messages"][-1]["role"] == "tool":
            receipt = json.loads(req["messages"][-1]["content"])
            if action == "allow":
                assert receipt["changed"] and receipt["ok"]
            else:
                assert receipt["declined"] and not receipt.get("changed")
            message = {"role": "assistant", "content": "done"}
        else:
            message = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "a",
                        "type": "function",
                        "function": {
                            "name": "edit",
                            "arguments": (
                                '{"path":"example.py","oldString":"old","newString":"new"}'
                            ),
                        },
                    }
                ],
            }
        return {"choices": [{"message": message}]}, {}

    monkeypatch.setattr(app, "step", step)
    sid = app.chats.create(str(project))["id"]
    app.chats.send(sid, "change the file", "req", 0)
    pending = wait_for(app.chats, sid, "waiting")["events"][-1]
    assert (
        pending["kind"] == "permission" and "-old" in pending["text"] and "+new" in pending["text"]
    )
    assert (project / "example.py").read_text() == "old"
    with pytest.raises(ChatError):
        app.chats.send(sid, "race", "req-2", 0)
    if action == "stop":
        app.chats.stop(sid)
    else:
        app.chats.answer(sid, pending["permission_id"], action == "allow")
    data = wait_for(app.chats, sid, "idle")
    assert not any(e["kind"] == "error" for e in data["events"])
    assert not any("permission_id" in e for e in data["events"])
    assert (project / "example.py").read_text() == ("new" if action == "allow" else "old")
    with pytest.raises(ChatError):
        app.chats.answer(sid, pending["permission_id"], True)


def test_native_tool_results_drive_escalation_and_recovery(tmp_path, monkeypatch):
    app = Application(tmp_path)
    project = tmp_path / "work"
    project.mkdir()
    source = project / "answer.txt"
    source.write_text("old")
    (project / "test_answer.py").write_text(
        "import unittest\nfrom pathlib import Path\n"
        "class Check(unittest.TestCase):\n"
        "    def test_file(self):\n"
        "        self.assertEqual(Path('answer.txt').read_text(), 'new')\n"
    )
    read = ("read_file", {"path": "answer.txt"})
    test = ("run_tests", {"runner": "unittest"})
    actions = [
        ("glob", {"pattern": "absent-a"}),
        ("glob", {"pattern": "absent-b"}),
        read,
        test,
        test,
        read,
        ("edit", {"path": "answer.txt", "oldString": "old", "newString": "new"}),
        test,
    ]
    decisions = []

    def complete(role, req):
        if req.get("response_format"):
            message = {"role": "assistant", "content": '{"repairs":[]}'}
        else:
            n = sum(m["role"] == "tool" for m in req["messages"])
            if n == len(actions):
                message = {"role": "assistant", "content": "Fixed. Tests passed."}
            else:
                name, args = actions[n]
                message = {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": f"c{n}",
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ],
                }
        finish = "tool_calls" if message.get("tool_calls") else "stop"
        return {"choices": [{"message": message, "finish_reason": finish}]}

    real_step = app.step

    def step(req, sid):
        response, decision = real_step(req, sid, complete=complete)
        decisions.append(decision["route"])
        return response, decision

    monkeypatch.setattr(app, "step", step)
    chat = {
        "id": "native",
        "project": str(project),
        "events": [
            {"kind": "user", "text": "Fix answer.txt and run the project tests."},
        ],
    }
    events = []
    try:
        run_turn(
            app,
            chat,
            lambda kind, text: events.append((kind, text)),
            lambda prompt: True,
            threading.Event(),
        )
        assert decisions == [
            "weak",
            "weak",
            "strong",
            "review",
            "strong",
            "strong",
            "strong",
            "strong",
            "weak",
        ]
        assert source.read_text() == "new"
        assert any(text.startswith("测试退出码 0") for kind, text in events if kind == "tool")
        assert events[-1] == ("text", "Fixed. Tests passed.")
    finally:
        for store in app.stores.values():
            store.close()


@pytest.mark.parametrize("runner", ["unittest", "pytest"])
def test_real_native_test_counts(tmp_path, monkeypatch, runner):
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    cfg = {"weak": {"key_env": ""}, "strong": {"key_env": ""}}

    def run():
        return run_tests(tmp_path, runner, lambda _: True, threading.Event(), cfg)

    empty = run()
    assert not empty["ok"] and empty["outcome"] == "empty" and empty["tests_run"] == 0
    assert "验证未完成" in empty["output"]
    if runner == "pytest":
        assert empty["exit_code"] == 5
    suite = tmp_path / "test_native.py"
    skipped = (
        "import unittest\nclass Check(unittest.TestCase):\n"
        "    @unittest.skip('not configured')\n    def test_fixture(self): pass\n"
    )
    suite.write_text(skipped, encoding="utf-8")
    result = run()
    assert result["exit_code"] == 0 and not result["ok"]
    assert result["outcome"] == "no_pass" and result["skipped"] == 1
    suite.write_text(
        skipped + "    def test_good(self): self.assertEqual(1, 1)\n", encoding="utf-8"
    )
    good = run()
    assert good["ok"] and good["tests_run"] == 2 and good["tests_passed"] == good["skipped"] == 1


@pytest.mark.parametrize("finish", ["claim", "limit", "denied"])
def test_empty_suite_requires_retest_before_final(tmp_path, monkeypatch, finish):
    from specharness.native_chat import RECOVERY_STEPS

    app = Application(tmp_path / "data")
    project = tmp_path / "project"
    project.mkdir()
    (project / "readme").write_text("Sample")
    approvals = []
    requests = []
    events = []

    def approve(prompt):
        approvals.append(prompt)
        return len(approvals) == 1 or finish != "denied"

    def step(req, sid):
        requests.append(req.get("spec_harness", {}).get("route", "auto"))
        if len(requests) > 1:
            assert req["spec_harness"]["route"] == "strong"
            assert "项目测试尚未验证" in req["messages"][0]["content"]
            failed = json.loads(next(m["content"] for m in req["messages"] if m["role"] == "tool"))
            assert not failed["ok"] and failed["outcome"] == "empty"
        message = {"role": "assistant", "content": "All tests passed."}
        if len(requests) == 1 or finish == "denied":
            action, args = "run_tests", {"runner": "unittest"}
        elif finish == "limit":
            action, args = "read_file", {"path": "readme"}
        else:
            action = None
        if action:
            message["tool_calls"] = [
                {
                    "id": str(len(requests)),
                    "type": "function",
                    "function": {"name": action, "arguments": json.dumps(args)},
                }
            ]
            if len(requests) == 1:
                message["content"] = None
        return {"choices": [{"message": message}]}, {}

    monkeypatch.setattr(app, "step", step)
    try:
        run_turn(
            app,
            {
                "project": str(project),
                "id": "empty",
                "events": [{"kind": "user", "text": "Run tests."}],
            },
            lambda *e: events.append(e),
            approve,
            threading.Event(),
        )
        extra = RECOVERY_STEPS if finish == "limit" else 2 if finish == "claim" else 1
        assert requests == ["auto"] + ["strong"] * extra
        assert len(approvals) == (2 if finish == "denied" else 1)
        assert events[-1][0] == "text" and "验证未完成" in events[-1][1]
        assert all("All tests passed." not in text for kind, text in events)
    finally:
        for store in app.stores.values():
            store.close()


def test_edit_checks_path_and_concurrent_changes(tmp_path):
    with pytest.raises(ValueError):
        within(tmp_path, "../elsewhere")
    path = tmp_path / "a"
    path.write_text("old")

    def approve(_):
        path.write_text("newer")
        return True

    with pytest.raises(ValueError):
        edit(
            tmp_path,
            {"path": "a", "oldString": "old", "newString": "new"},
            approve,
            threading.Event(),
        )
    assert path.read_text() == "newer"


def test_stop_during_model_call_returns_without_delivering_late_reply(tmp_path, monkeypatch):
    app = Application(tmp_path)
    entered, release = threading.Event(), threading.Event()

    def slow(req, sid):
        entered.set()
        release.wait(3)
        return {"choices": [{"message": {"role": "assistant", "content": "late"}}]}, {}

    monkeypatch.setattr(app, "step", slow)
    sid = app.chats.create("")["id"]
    app.chats.send(sid, "wait", "req", 0)
    try:
        assert entered.wait(2)
        app.chats.stop(sid)
        assert wait_for(app.chats, sid, "idle")["events"][-1]["kind"] == "status"
    finally:
        release.set()
    assert not any(e["text"] == "late" for e in app.chats.detail(sid)["events"])
