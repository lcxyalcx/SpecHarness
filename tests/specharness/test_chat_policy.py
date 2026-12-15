"""Offline chat preferences, gateway compatibility and recorded user actions."""

import json
import os
import sqlite3
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

import pytest

from specharness.app import Application, Handler
from specharness.chats import ChatError, Chats
from specharness.native_chat import TOOLS


def wait_for(chats, sid, status):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        chat = chats.detail(sid)
        if chat["status"] == status:
            return chat
        time.sleep(0.01)
    pytest.fail(str(chat))


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr("specharness.chats.executable", lambda: None)
    instance = Application(tmp_path / "state")
    yield instance
    for sid in list(instance.chats.active):
        instance.chats.stop(sid)
        wait_for(instance.chats, sid, "idle")
    for store in instance.stores.values():
        store.close()


def provider(text="ok", *, tool=None):
    def complete(role, request):
        assert "policy" not in request and "spec_harness" not in request
        message = {"role": "assistant"}
        if request.get("response_format"):
            assert role == "strong"
            message["content"] = '{"repairs":[]}'
        elif tool and request["messages"][-1]["role"] == "user":
            name, args = tool
            function = {"name": name, "arguments": json.dumps(args)}
            message["tool_calls"] = [{"id": "a", "type": "function", "function": function}]
        else:
            message["content"] = text
        finish = "tool_calls" if "tool_calls" in message else "stop"
        return {"choices": [{"message": message, "finish_reason": finish}]}

    return complete


REQUEST = {"messages": [{"role": "user", "content": "explain"}]}


@pytest.mark.parametrize(
    "policy,short,long",
    [("balanced", "weak", "review"), ("quality", "review", "review"), ("cost", "weak", "weak")],
)
def test_preference_and_overrides(app, policy, short, long):
    original = app.settings.read()
    sid = app.chats.create("", policy)["id"]

    def route(answer="ok", **hints):
        request = {**REQUEST, "spec_harness": hints}
        return app.step(request, sid, complete=provider(answer))[1]["route"]

    assert route() == short
    assert route("a" * 851) == long
    assert route("Tests passed. " + "a" * 851) == "review"
    assert route(risk="medium") == "review"
    assert route(risk="high") == "strong"
    assert route(route="weak") == "weak"
    assert route(route="strong") == "strong"
    assert route(route="review") == "review"
    assert app.step(REQUEST, sid, config=original, complete=provider())[1]["route"] == "weak"
    assert app.step(REQUEST, sid, scope="demo", complete=provider())[1]["route"] == "weak"
    assert app.settings.read() == original


def test_quality_review_rejection_uses_existing_fallback(app):
    sid = app.chats.create("", "quality")["id"]

    def complete(role, request):
        if request.get("response_format"):
            return {
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "invalid"},
                        "finish_reason": "stop",
                    }
                ]
            }
        return provider(role)(role, request)

    response, decision = app.step(REQUEST, sid, complete=complete)
    assert response["choices"][0]["message"]["content"] == "strong"
    assert decision["route"] == "strong"
    assert [call["phase"] for call in decision["calls"]] == ["draft", "review", "fallback"]


def test_broad_sampling_only_and_invalid_preferences(app):
    for invalid in ("weak", "auto", "", True, None, {}):
        with pytest.raises(ChatError) as error:
            app.chats.create("", invalid)
        assert error.value.status == 400
    app.settings.save({**app.settings.read(), "review_mode": "broad", "sample_rate": 1})
    default = app.chats.create("")
    assert default["policy"] == "balanced"
    cost = app.chats.create("", "cost")
    read = provider(tool=("read_file", {"path": "a.txt"}))
    request = {**REQUEST, "tools": TOOLS}
    assert app.step(request, default["id"], complete=read)[1]["route"] == "review"
    assert app.step(request, cost["id"], complete=read)[1]["route"] == "weak"
    assert app.step(REQUEST, cost["id"], complete=provider())[1]["route"] == "review"


def test_permissions_and_interruptions(app, tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    path = project / "a.txt"
    path.write_text("old")
    chat = app.chats.create(str(project), "cost")
    sid = chat["id"]
    assert chat["interventions"]["confirmation_ms"] is None
    edit = provider(tool=("edit", {"path": "a.txt", "oldString": "old", "newString": "new"}))
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: edit)
    for action in ("interrupted", "denied", "allowed"):
        app.chats.send(sid, "change", action, 0)
        pending = wait_for(app.chats, sid, "waiting")
        with pytest.raises(ChatError):
            app.chats.feedback(sid, {"updated_at": pending["updated_at"], "outcome": "partial"})
        with pytest.raises(ChatError):
            app.chats.feedback_report(sid)
        assert pending["recent_routes"][-1]["route"] == "review"
        pid = pending["events"][-1]["permission_id"]
        if action == "interrupted":
            app.chats.stop(sid)
            app.chats.stop(sid)
        else:
            time.sleep(0.02)
            app.chats.answer(sid, pid, action == "allowed")
        done = wait_for(app.chats, sid, "idle")
        assert path.read_text() == ("new" if action == "allowed" else "old")
        with pytest.raises(ChatError):
            app.chats.answer(sid, pid, True)
        assert done["interventions"][action] == 1
    restored = Chats(app.chats.directory, app)
    assert restored.list()[0]["policy"] == "cost"
    detail = restored.detail(sid)
    actions = [e for e in detail["events"] if "intervention" in e]
    assert [e["intervention"] for e in actions] == ["interrupted", "denied", "allowed"]
    assert "confirmation_ms" not in actions[0]
    assert all(e["confirmation_ms"] >= 15 for e in actions[1:])
    assert detail["interventions"] == {
        "allowed": 1,
        "denied": 1,
        "interrupted": 1,
        "complete": True,
        "confirmation_ms": sum(e["confirmation_ms"] for e in actions[1:]),
    }


def test_feedback_lifecycle_and_export_allowlist(app, tmp_path, monkeypatch):
    chats = app.chats
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: provider("private reply"))
    chat = chats.create(str(tmp_path), "quality")
    sid = chat["id"]

    def feedback(snapshot, outcome, reason=None):
        return chats.feedback(
            sid, {"updated_at": snapshot["updated_at"], "outcome": outcome, "reason": reason}
        )

    with pytest.raises(ChatError):
        feedback(chat, "resolved")
    chats.send(sid, "private title", "once", 0)
    done = wait_for(chats, sid, "idle")
    assert done["feedback"] is None
    for invalid in (("secret", None), ("resolved", "raw path"), (None, "cost")):
        with pytest.raises(ChatError):
            feedback(done, *invalid)
    rated = feedback(done, "partial", "manual_check")
    with pytest.raises(ChatError):
        feedback(done, "unresolved")
    assert Chats(chats.directory, app).detail(sid)["feedback"] == rated["feedback"]
    assert chats.feedback_report(sid) == {
        "policy": "quality",
        "user_outcome": "partial",
        "user_reason": "manual_check",
        "interventions": {
            "allowed": 0,
            "denied": 0,
            "interrupted": 0,
            "confirmation_ms": None,
            "complete": True,
        },
        "steps": 1,
        "priced_steps": 0,
        "accounting_pending": False,
        "cost_usd": None,
    }
    revised = feedback(rated, "unresolved", "cost")
    cleared = feedback(revised, None)
    assert cleared["feedback"] is None
    rated = feedback(cleared, "resolved")
    assert chats.send(sid, "private title", "once", 0)["feedback"] == rated["feedback"]
    chats.send(sid, "next", "twice", 0)
    assert wait_for(chats, sid, "idle")["feedback"] is None


@pytest.mark.parametrize("failed", [False, True])
def test_feedback_after_stop_waits_for_accounting_without_blocking(app, monkeypatch, failed):
    entered, release = threading.Event(), threading.Event()
    config = app.settings.read()
    config["weak"].update(input_price=10, output_price=10)
    app.settings.save(config)

    def complete(role, request):
        if request["messages"][-1]["content"] == "second":
            entered.set()
            assert release.wait(8)
            if failed:
                raise RuntimeError("provider unavailable")
        return {
            **provider()(role, request),
            "usage": {"prompt_tokens": 100, "completion_tokens": 5},
        }

    monkeypatch.setattr("specharness.app.provider_client", lambda *_: complete)
    chats = app.chats
    sid = chats.create("")["id"]
    other = chats.create("")["id"]
    chats.send(sid, "first", "one", 0)
    wait_for(chats, sid, "idle")
    assert chats.feedback_report(sid)["cost_usd"] == pytest.approx(0.00105)
    chats.send(sid, "second", "two", 0)
    try:
        assert entered.wait(2)
        chats.stop(sid)
        done = wait_for(chats, sid, "idle")
        assert done["accounting_pending"] is True
        assert chats.detail(other)["accounting_pending"] is False
        chats.feedback(sid, {"updated_at": done["updated_at"], "outcome": "partial"})
        pending = chats.feedback_report(sid)
        assert pending["accounting_pending"] is True
        assert pending["cost_usd"] is None
        assert pending["steps"] == pending["priced_steps"] == 1
    finally:
        release.set()
    end = time.monotonic() + 3
    while chats.detail(sid)["accounting_pending"] and time.monotonic() < end:
        time.sleep(0.01)
    settled = chats.feedback_report(sid)
    assert settled["accounting_pending"] is False
    assert settled["steps"] == 2
    assert settled["user_outcome"] == "partial"
    if failed:
        assert settled["cost_usd"] is None
        assert settled["priced_steps"] == 1
    else:
        assert settled["cost_usd"] == pytest.approx(0.0021)
        assert settled["priced_steps"] == 2


def test_migration_does_not_infer_denial_or_wait_time(app, tmp_path):
    with sqlite3.connect(tmp_path / "chats.sqlite3") as db:
        db.executescript("""
        CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,project TEXT,runtime TEXT,
                           status TEXT,updated_at TEXT);
        CREATE TABLE events(id INTEGER PRIMARY KEY,chat TEXT,kind TEXT,text TEXT,
                            permission TEXT,decision TEXT,request TEXT,UNIQUE(chat,request));
        INSERT INTO chats VALUES ('legacy','old','','builtin','waiting','yesterday');
        INSERT INTO events VALUES (1,'legacy','permission','old','a','denied',NULL);
        INSERT INTO events VALUES (2,'legacy','permission','restart','b',NULL,NULL);
        """)
    db.close()
    for _ in range(2):
        chats = Chats(tmp_path, app)
        detail = chats.detail("legacy")
        assert detail["policy"] == "balanced" and detail["interventions"] is None
        assert detail["events"][1]["decision"] == "denied"
        assert len(detail["events"]) == 3


@pytest.fixture
def server(app, monkeypatch):
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: provider())
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        http.app = app
        thread = threading.Thread(target=http.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}"
        finally:
            http.shutdown()
            thread.join()


def test_gateway_respects_opencode_session_header(app, server, monkeypatch):
    sid = app.chats.create("", "quality")["id"]
    observed = []

    def complete(role, request):
        observed.append(app.chats.detail(sid)["accounting_pending"])
        return provider()(role, request)

    monkeypatch.setattr("specharness.app.provider_client", lambda *_: complete)
    req = Request(
        server + "/v1/chat/completions",
        data=json.dumps(REQUEST).encode(),
        headers={"Content-Type": "application/json", "X-SpecHarness-Session-Id": sid},
    )
    with urlopen(req, timeout=5) as res:
        assert res.headers["X-SpecHarness-Route"] == "review"
    assert observed == [True, True]
    assert app.chats.detail(sid)["accounting_pending"] is False
    req.add_header("X-SpecHarness-Route", "weak")
    # Completing one step must not clear another outstanding request in the same chat.
    with app.chats.track_step(sid):
        with urlopen(req, timeout=5) as res:
            assert res.headers["X-SpecHarness-Route"] == "weak"
        assert app.chats.detail(sid)["accounting_pending"] is True
    assert app.chats.detail(sid)["accounting_pending"] is False


def test_gateway_supports_standalone_endpoint_without_chats(app, server, monkeypatch):
    # The OpenCode benchmark uses the HTTP handler without a workbench chat database.
    req = Request(
        server + "/v1/chat/completions",
        data=json.dumps(REQUEST).encode(),
        headers={"Content-Type": "application/json", "X-SpecHarness-Session-Id": "fixture"},
    )
    with monkeypatch.context() as patch:
        patch.delattr(app, "chats")
        with urlopen(req, timeout=5) as res:
            assert res.headers["X-SpecHarness-Route"] == "weak"


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
def test_policy_in_browser(app, server, tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.txt").write_text("old")
    edit = provider(tool=("edit", {"path": "a.txt", "oldString": "old", "newString": "new"}))
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: edit)
    subprocess.run(
        ["node", str(Path(__file__).with_suffix(".cjs")), server, str(project)],
        check=True,
        timeout=40,
    )
    chat = app.chats.detail(app.chats.list()[0]["id"])
    assert chat["policy"] == "quality"
    assert chat["interventions"]["denied"] == 1
    assert (project / "a.txt").read_text() == "old"
