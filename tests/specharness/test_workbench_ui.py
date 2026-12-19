"""Use temporary chats only. Set SPECHARNESS_BROWSER=1 to run the Chrome smoke test."""

import json
import os
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from specharness import cli
from specharness.app import Application, Handler


@pytest.fixture
def workbench(tmp_path, monkeypatch):
    monkeypatch.setattr("specharness.chats.executable", lambda: None)
    app = Application(tmp_path / "state")
    project = tmp_path / "demo"
    project.mkdir()
    (project / "sample.txt").write_text("old")
    release = threading.Event()

    def step(req, sid):
        prompt = next(m["content"] for m in reversed(req["messages"]) if m["role"] == "user")
        if prompt == "background":
            release.wait(40)
        message = {
            "role": "assistant",
            "content": "已写入 imaginary.py。\n~~~html\n<img src=x>\n~~~",
        }
        if prompt in ("edit", "decline") and req["messages"][-1]["role"] != "tool":
            args = {"path": "sample.txt", "oldString": "old", "newString": "new"}
            call = {"name": "edit", "arguments": json.dumps(args)}
            message = {"role": "assistant", "tool_calls": [{"id": "a", "function": call}]}
        if prompt == "verify":
            message = {"role": "assistant", "content": "tests passed"}
            if not req.get("spec_harness"):
                call = {"name": "run_tests", "arguments": '{"runner":"pytest"}'}
                message = {"role": "assistant", "tool_calls": [{"id": "b", "function": call}]}
        return {"choices": [{"message": message}]}, {}

    monkeypatch.setattr(app, "step", step)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.app = app
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield app.chats, project, str(server.server_port)
        finally:
            release.set()
            for sid in list(app.chats.active):
                app.chats.stop(sid)
                wait_for(app.chats, sid, "idle")
            server.shutdown()
            thread.join()
            for store in app.stores.values():
                store.close()


def wait_for(chats, sid, status):
    until = time.monotonic() + 5
    while time.monotonic() < until:
        if chats.detail(sid)["status"] == status:
            return
        time.sleep(0.02)
    pytest.fail(str(chats.detail(sid)))


def test_queue_summary_does_not_return_event_content(workbench):
    chats, project, _ = workbench
    sid = chats.create(str(project))["id"]
    assert chats.list()[0]["last_kind"] is None
    chats.send(sid, "edit", "first", 0)
    wait_for(chats, sid, "waiting")
    summary = chats.list()[0]
    assert summary["status"] == "waiting" and summary["last_kind"] == "permission"
    assert not {"events", "text", "permission_id"}.intersection(summary)
    chats.stop(sid)
    wait_for(chats, sid, "idle")
    assert chats.list()[0]["last_kind"] == "status"
    assert (project / "sample.txt").read_text() == "old"


def test_unverified_turn_returns_nonzero(workbench, monkeypatch, capsys):
    chats, project, port = workbench
    monkeypatch.setattr(
        "specharness.native_chat.run_tests",
        lambda *args: {
            "ok": False,
            "output": "empty",
            "outcome": "empty",
            "exit_code": 5,
            "tests_run": 0,
            "tests_passed": 0,
            "skipped": 0,
        },
    )
    result = cli.main(["run", "--headless", "--port", port, "--project", str(project), "verify"])
    assert result == 1
    assert chats.list()[0]["last_kind"] == "error"
    output = capsys.readouterr()
    assert "验证未完成" in output.err and "tests passed" not in output.out


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
def test_browser_queue_and_outputs(workbench):
    chats, project, port = workbench
    sid = chats.create(str(project))["id"]
    chats.send(sid, "decline", "decline", 0)
    wait_for(chats, sid, "waiting")
    chats.answer(sid, chats.detail(sid)["events"][-1]["permission_id"], False)
    wait_for(chats, sid, "idle")
    other = project.parent / "demo-background"
    other.mkdir()
    for task, status in [("background", "running"), ("done", "idle"), ("edit", "waiting")]:
        sid = chats.create(str(other if task == "background" else project))["id"]
        chats.send(sid, task, task, 0)
        wait_for(chats, sid, status)
    queued = chats.create(str(project))["id"]
    chats.send(queued, "later", "later", 0)
    assert chats.detail(queued)["queue_reason"] == "project"
    subprocess.run(
        ["node", str(Path(__file__).with_suffix(".cjs")), f"http://127.0.0.1:{port}"],
        check=True,
        timeout=40,
    )
    assert (project / "sample.txt").read_text() == "new"
    assert chats.detail(queued)["events"][-1]["text"] == "已取消排队任务。"
