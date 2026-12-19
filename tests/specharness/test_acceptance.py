"""Workbench acceptance with a scripted provider and real, approved file edits and tests."""

import json
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

import pytest

from specharness import acceptance, chat_runtime
from specharness.app import Application, Handler
from specharness.chats import ChatError, Chats


def _await(chats, sid, status):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        chat = chats.detail(sid)
        if chat["status"] == status:
            return chat
        if status == "waiting" and chat["status"] == "idle":
            break
        time.sleep(0.015)
    pytest.fail(str(chat))


@pytest.fixture
def workbench(tmp_path, monkeypatch):
    monkeypatch.setattr("specharness.chats.executable", lambda: None)
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: pytest.fail("live call"))
    project = tmp_path / "project"
    project.mkdir()
    app = Application(tmp_path / "state")
    yield app, project
    for sid in list(app.chats.active):
        app.chats.stop(sid)
        _await(app.chats, sid, "idle")
    for store in app.stores.values():
        store.close()


def _reply(text="", edit=None):
    message = {"role": "assistant", "content": text}
    if edit:
        fn = {"name": "edit", "arguments": json.dumps(edit)}
        message["tool_calls"] = [{"id": "change", "type": "function", "function": fn}]
    return {"choices": [{"message": message, "finish_reason": "tool_calls" if edit else "stop"}]}


def _card(chat):
    cards = [e for e in chat["events"] if e["kind"] == "acceptance"]
    assert len(cards) == 1 and cards[0]["text"] == ""
    return cards[0]["acceptance"]


def _approve(chats, sid, allow=True):
    chat = _await(chats, sid, "waiting")
    event = chat["events"][-1]
    chats.answer(sid, event["permission_id"], allow)
    return event["text"], _card(chat)


def test_workbench_extracts_tests_repairs_and_persists(workbench, monkeypatch):
    app, root = workbench
    (root / "parse.py").write_text("def parse(s): return [p for p in s.split(',') if p]\n")
    sid = app.chats.create(str(root))["id"]
    prompt = "修复 parse，保留中间空字段，也要支持普通逗号分隔。"
    criteria = ["保留中间空字段", "支持普通逗号分隔"]
    plans, requests = [], []

    def complete(role, req):
        if schema := req.get("response_format"):
            if schema["json_schema"]["name"] == "acceptance_plan":
                plans.append(role)
                return _reply(json.dumps({"criteria": criteria}))
            return _reply('{"repairs":[]}')
        assert all(t["function"]["name"] != "run_tests" for t in req["tools"])
        if req["messages"][-1]["role"] == "tool":
            return _reply("Added tests." if len(requests) == 1 else "Fixed parse.")
        task = req["messages"][-1]["content"]
        assert task.startswith(prompt)
        data = json.loads(task.split("\n")[-1])
        requests.append(data)
        if data["diagnostics"]:
            return _reply(edit={"path": "parse.py", "oldString": " if p", "newString": ""})
        a, b = data["checks"]
        tests = (
            "import unittest\nfrom parse import parse\n"
            "class Parser(unittest.TestCase):\n"
            f"    def {a['test']}(self): self.assertEqual(parse('a,,b'), ['a', '', 'b'])\n"
            f"    def {b['test']}(self): self.assertEqual(parse('a,b'), ['a', 'b'])\n"
        )
        return _reply(edit={"path": "test_parse.py", "oldString": "", "newString": tests})

    monkeypatch.setattr("specharness.app.provider_client", lambda *_: complete)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.app = app
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            req = Request(
                f"http://127.0.0.1:{server.server_port}/api/chats/{sid}/messages",
                data=json.dumps({"text": prompt, "request_id": "r", "acceptance": True}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(req, timeout=5) as response:
                assert response.status == 202
        finally:
            server.shutdown()
            thread.join()
    approval, plan = _approve(app.chats, sid)
    assert "test_parse.py" in approval
    assert plan["phase"] == "implementing"
    assert plan["source"] == "model" and [i["text"] for i in plan["items"]] == criteria
    assert "unittest" in _approve(app.chats, sid)[0]
    approval, retry = _approve(app.chats, sid)
    assert "修改 parse.py" in approval and retry["phase"] == "repairing"
    assert [i["status"] for i in retry["items"]] == ["failed", "pending"]
    assert "unittest" in _approve(app.chats, sid)[0]
    chat = _await(app.chats, sid, "idle")
    assert plans == ["weak"] and len(requests) == 2
    assert requests[0]["checks"] == requests[1]["checks"]
    problems = requests[1]["diagnostics"]["outstanding"]
    assert [p["id"] for p in problems] == ["AC1"]
    assert "AssertionError" in problems[0]["examples"][0]["detail"]
    card = _card(chat)
    assert card["phase"] == "complete" and card["suite"] == "passed" and card["repairs"] == 1
    assert [i["status"] for i in card["items"]] == ["passed", "passed"]
    for i, item in enumerate(card["items"]):
        first, second = item["evidence"]
        assert (first["status"], first["attempt"]) == ("failed" if i == 0 else "passed", 0)
        assert (second["status"], second["attempt"]) == ("passed", 1)
        assert second["test"] == "test_parse.Parser." + item["test"]
    assert chat["interventions"]["allowed"] == 4
    assert [e["text"] for e in chat["events"] if e["kind"] in ("user", "assistant")] == [
        prompt,
        "Fixed parse.",
    ]
    assert " if p" not in (root / "parse.py").read_text()
    assert app.chats.send(sid, prompt, "r", 0, acceptance=True)["events"] == chat["events"]
    assert _card(Chats(app.chats.directory, app).detail(sid)) == card
    assert "test_parse" not in json.dumps(app.chats.feedback_report(sid))


def _script(app, monkeypatch):
    tasks = []

    def scripted(req, sid):
        if "response_format" in req:
            return _reply("invalid JSON"), {}
        tasks.append(req)
        return _reply("All tests passed."), {}

    monkeypatch.setattr(app, "step", scripted)
    return tasks


def test_unrelated_green_suite_cannot_satisfy_missing_check(workbench, monkeypatch):
    app, root = workbench
    tasks = _script(app, monkeypatch)
    (root / "test_other.py").write_text(
        "import unittest\nclass Other(unittest.TestCase):\n"
        "    def test_target_extra(self): print('test_target ... ok')\n"
    )
    sid = app.chats.create(str(root))["id"]
    app.chats.send(sid, "Fix test_target", "r", 0, acceptance=True)
    for attempt in range(3):
        assert _approve(app.chats, sid)[1]["repairs"] == attempt
    chat = _await(app.chats, sid, "idle")
    card = _card(chat)
    assert len(tasks) == 3 and tasks[1]["spec_harness"]["risk"] == "high"
    assert card["phase"] == "incomplete" and card["suite"] == "passed"
    assert card["source"] == "local"
    item = card["items"][0]
    assert item["reason"] == "missing" and item["status"] == "unverified"
    assert item["evidence"] == []
    assert chat["events"][-1]["text"] == acceptance.INCOMPLETE
    assert not any(e["kind"] == "assistant" for e in chat["events"])


@pytest.mark.parametrize("action", ["stop", "deny"])
def test_approval_is_required_every_time(workbench, monkeypatch, action):
    app, root = workbench
    tasks = _script(app, monkeypatch)
    (root / "test_old.py").write_text(
        "import unittest\nclass Old(unittest.TestCase):\n"
        "    def test_primary(self): pass\n    def test_regression(self): self.fail('other')\n"
    )
    sid = app.chats.create(str(root))["id"]
    app.chats.send(sid, "Fix test_primary", "r", 0, acceptance=True)
    _approve(app.chats, sid)
    pending = _await(app.chats, sid, "waiting")
    assert _card(pending)["items"][0]["status"] == "pending"
    if action == "stop":
        app.chats.stop(sid)
    else:
        _approve(app.chats, sid, False)
    chat = _await(app.chats, sid, "idle")
    card = _card(chat)
    assert card["phase"] == ("stopped" if action == "stop" else "incomplete")
    item = card["items"][0]
    assert item["status"] == "unverified"
    assert item["reason"] == ("stopped" if action == "stop" else "declined")
    assert item["evidence"][0]["status"] == "passed" and len(tasks) == 2
    assert chat["interventions"]["allowed"] == 1


def test_opencode_shares_the_same_checks_and_stops_on_rejected_edit(workbench, monkeypatch):
    app, root = workbench
    tasks = _script(app, monkeypatch)
    monkeypatch.setattr("specharness.chats.executable", lambda: "opencode")
    prompts = []

    def agent(project, sid, prompt, port, config, emit, ask, stopped, **kwargs):
        prompts.append(prompt)
        emit("text", "unverified")
        assert not ask("edit test_file.py")
        assert not ask("edit again")

    monkeypatch.setattr(chat_runtime, "run_turn", agent)
    sid = app.chats.create(str(root))["id"]
    app.chats.send(sid, "Implement parsing using pytest", "r", 0, acceptance=True)
    _, card = _approve(app.chats, sid, False)
    chat = _await(app.chats, sid, "idle")
    assert len(prompts) == 1 and card["items"][0]["test"] in prompts[0]
    assert not tasks and card["runner"] == "pytest"
    assert _card(chat)["phase"] == "incomplete"
    assert chat["interventions"]["denied"] == 1
    assert not any(e["kind"] == "assistant" for e in chat["events"])


def test_no_workflow_for_opt_out_readonly_or_unbound(workbench, monkeypatch):
    app, root = workbench
    tasks = _script(app, monkeypatch)
    for folder, prompt, option in [
        ("", "Implement a parser", True),
        (str(root), "Implement a parser", False),
        (str(root), "Explain the parser.", True),
    ]:
        sid = app.chats.create(folder)["id"]
        app.chats.send(sid, prompt, "r", 0, acceptance=option)
        chat = _await(app.chats, sid, "idle")
        assert [e["kind"] for e in chat["events"]] == ["user", "assistant"]
        assert tasks[-1]["messages"][-2]["content"] == prompt
    with pytest.raises(ChatError):
        app.chats.send(sid, "Fix parsing", "r2", 0, acceptance="false")


@pytest.mark.parametrize(
    ("statuses", "suite", "status", "reason"),
    [
        (["passed", "failed"], "failed", "failed", None),
        (["passed", "skipped"], "passed", "unverified", "skipped"),
        (["passed", "error"], "failed", "failed", None),
        (["passed", "passed"], "passed", "passed", None),
        (["passed"], "failed", "passed", None),
        ([], "empty", "unverified", "missing"),
        ([], "unconfirmed", "unverified", "error"),
    ],
)
def test_all_instances_and_the_suite_must_pass(statuses, suite, status, reason):
    item = {"test": "test_value", "id": "AC1", "evidence": []}
    state = {"items": [item], "runner": "pytest", "repairs": 0}
    cases = [
        {"test": f"tests/test_p.py::TestParser::test_value[{i}]", "status": s, "detail": ""}
        for i, s in enumerate(statuses)
    ]
    passed = acceptance._check(state, {"cases": cases, "outcome": suite}, {})
    assert passed == (status == "passed" and suite == "passed")
    assert (item["status"], item["reason"]) == (status, reason)
    assert len(item["evidence"]) == len(statuses)


@pytest.mark.parametrize(
    ("target", "unrelated", "matching"),
    [
        ("test_a.py::test_v", "test_b.py::test_v", "test_a.py::test_v[first]"),
        ("test_v[ab]", "test_a.py::test_v[a]", "test_a.py::test_v[ab]"),
        ("test_a.A.test_v", "test_a.B.test_v", "test_a.A.test_v"),
    ],
)
def test_named_targets_cannot_be_substituted(target, unrelated, matching):
    item = {"id": "AC1", "test": "test_v", "target": target, "evidence": []}
    state = {"items": [item], "runner": "pytest", "repairs": 0}
    receipt = {"outcome": "passed", "cases": [{"test": unrelated, "status": "passed"}]}
    expected = {}
    assert not acceptance._check(state, receipt, expected)
    assert item["reason"] == "missing" and not item["evidence"]
    receipt["cases"].append({"test": matching, "status": "passed"})
    assert acceptance._check(state, receipt, expected)
    assert item["evidence"][0]["test"] == matching


def test_repair_cannot_drop_a_case_outside_the_display_sample():
    item = {"id": "AC1", "test": "test_v", "evidence": []}
    state = {"items": [item], "runner": "pytest", "repairs": 0}
    cases = [{"test": f"test_a.py::test_v[{i}]", "status": "failed"} for i in range(15)]
    expected = {}
    assert not acceptance._check(state, {"outcome": "failed", "cases": cases}, expected)
    assert len(item["evidence"]) == 12
    state["repairs"] = 1
    for case in cases:
        case["status"] = "passed"
    assert not acceptance._check(state, {"outcome": "passed", "cases": cases[:-1]}, expected)
    assert item["reason"] == "missing"
    state["repairs"] = 2
    assert acceptance._check(state, {"outcome": "passed", "cases": cases}, expected)


@pytest.mark.parametrize("other", ["test_p.py::test_regression[a]", "test_p.T.test_regression"])
@pytest.mark.parametrize("retry", ["skipped", "missing"])
def test_repair_requires_fresh_pass_for_unrelated_failed_tests(other, retry):
    item = {"id": "AC1", "test": "test_v", "evidence": []}
    state = {"items": [item], "runner": "pytest", "repairs": 0}
    expected = {}
    primary = {"test": "test_p.py::test_v", "status": "passed"}

    def check(status):
        cases = [primary]
        if status != "missing":
            cases.append({"test": other, "status": status})
        outcome = "failed" if status == "failed" else "passed"
        return acceptance._check(state, {"outcome": outcome, "cases": cases}, expected)

    assert not check("failed")
    assert not check(retry)
    assert item["status"] == "passed" and state["suite"] == "unverified"
    assert state["unverified_tests"] == [other]
    assert check("passed") and not state["unverified_tests"]


@pytest.mark.parametrize("module", ["test_p.py", "unittest.loader._FailedTest.test_v"])
def test_fixed_import_errors_do_not_need_synthetic_cases_to_pass(module):
    item = {"id": "AC1", "test": "test_v", "evidence": []}
    state = {"items": [item], "runner": "pytest", "repairs": 0}
    expected = {}
    error = {"test": module, "status": "error"}
    assert not acceptance._check(state, {"outcome": "failed", "cases": [error]}, expected)
    passed = {"test": "test_p.py::test_v", "status": "passed"}
    assert acceptance._check(state, {"outcome": "passed", "cases": [passed]}, expected)


def test_runner_recognizes_simple_pytest_projects(tmp_path):
    assert acceptance._runner(tmp_path, "Fix parser", []) == "unittest"
    assert acceptance._runner(tmp_path, "", [{"target": "test_a.py::test_empty"}]) == "pytest"
    (tmp_path / "test_a.py").write_text("def test_empty(): pass\n")
    assert acceptance._runner(tmp_path, "Fix parser", []) == "pytest"
    assert acceptance._runner(tmp_path, "Fix parser with unittest", []) == "unittest"


def test_restart_only_marks_unfinished_checks_stopped(workbench):
    app, root = workbench
    sid = app.chats.create(str(root))["id"]
    with app.chats.db() as db:
        db.execute("UPDATE chats SET status='running' WHERE id=?", (sid,))
        for phase, status in [("complete", "passed"), ("repairing", "pending")]:
            state = {"phase": phase, "items": [{"status": status}]}
            state["delivery"] = {"elapsed_ms": 25 if phase == "complete" else 0, "files": []}
            db.execute(
                "INSERT INTO events(chat,kind,text) VALUES (?,'acceptance',?)",
                (sid, json.dumps(state)),
            )
    chat = Chats(app.chats.directory, app).detail(sid)
    before, latest = [e["acceptance"] for e in chat["events"] if e["kind"] == "acceptance"]
    assert before["phase"] == "complete" and before["items"][0]["status"] == "passed"
    assert latest["phase"] == "stopped" and latest["items"][0]["reason"] == "stopped"
    assert before["delivery"]["elapsed_ms"] == 25 and "delivery" not in latest
