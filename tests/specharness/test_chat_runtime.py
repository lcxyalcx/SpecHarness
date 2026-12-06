"""The background chat adapter uses the installed runtime with loopback-only models."""

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from specharness import chat_runtime
from specharness.app import Application, Handler
from specharness.opencode import executable


def test_permission_answers_once_and_exposes_the_change():
    approve = {"optionId": "one", "kind": "allow_once"}
    forever = {"optionId": "all", "kind": "allow_always"}
    reject = {"optionId": "no", "kind": "reject_once"}
    tool = {
        "kind": "edit",
        "locations": [{"path": "a.py"}],
        "content": [{"type": "diff", "oldText": "a=1", "newText": "a=2"}],
    }
    seen = []

    def ask(description):
        seen.append(description)
        return True

    resp = chat_runtime._choose_permission(
        {"options": [forever, approve, reject], "toolCall": tool}, ask, threading.Event()
    )
    assert resp["outcome"] == {"outcome": "selected", "optionId": "one"}
    assert "a.py" in seen[0] and "-a=1" in seen[0] and "+a=2" in seen[0]
    resp = chat_runtime._choose_permission(
        {"options": [forever, reject], "toolCall": tool}, ask, threading.Event()
    )
    assert resp["outcome"]["optionId"] == "no" and len(seen) == 1


class Models(BaseHTTPRequestHandler):
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.path == "/" + req["model"] + "/v1/chat/completions"
        msg = {"role": "assistant", "content": "Local coding task"}
        if req.get("response_format"):
            msg["content"] = json.dumps({"repairs": []})
        elif req.get("tools"):
            msgs = req["messages"]
            i = max(i for i, m in enumerate(msgs) if m.get("role") == "user")
            user = str(msgs[i].get("content"))
            if "remember-first" in user:
                msg["content"] = "Prior reply with example-AB37."
            else:
                # The previous assistant reply is loaded from the native conversation database.
                assert any(
                    "example-AB37" in str(m.get("content"))
                    for m in msgs[:i]
                    if m.get("role") == "assistant"
                ), "Earlier assistant turn was lost"
                self.server.recalled = True
                if any(m["role"] == "tool" for m in msgs[i + 1 :]):
                    msg["content"] = "Local write processed."
                else:
                    filename = "approved.txt" if "allow-write" in user else "rejected.txt"
                    func = "write"
                    args = {"path": filename, "content": "local test"}
                    if "cancel-command" in user:
                        func = "shell"
                        cmd = (
                            'powershell.exe -NoProfile -Command "Set-Content started.txt go; '
                            'Start-Sleep -Seconds 4; Set-Content late.txt late"'
                            if os.name == "nt"
                            else "sh -c 'touch started.txt; sleep 4; touch late.txt'"
                        )
                        args = {"command": cmd}
                    msg = {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "c" + str(i),
                                "type": "function",
                                "function": {"name": func, "arguments": json.dumps(args)},
                            }
                        ],
                    }
        reply = {
            "id": "test-completion",
            "created": 1,
            "object": "chat.completion",
            "model": req["model"],
            "choices": [
                {
                    "index": 0,
                    "message": msg,
                    "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop",
                }
            ],
            "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6},
        }
        self.server.models.append(req["model"])
        body = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.mark.skipif(not executable(), reason="Requires installed coding runtime")
def test_real_background_conversation_approval_and_cancellation(tmp_path, monkeypatch):
    for name, value in list(os.environ.items()):
        # Windows can drop an inherited empty variable when pytest restores it.
        # Empty values contain no credentials and can be required by later Git commands.
        if not value:
            continue
        if name.upper() not in {
            "PATH",
            "SYSTEMROOT",
            "COMSPEC",
            "WINDIR",
            "PATHEXT",
            "TEMP",
            "TMP",
            "LANG",
            "LC_ALL",
        }:
            monkeypatch.delenv(name, raising=False)
    for name in (
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
        "XDG_CACHE_HOME",
        "APPDATA",
        "LOCALAPPDATA",
    ):
        folder = tmp_path / name.lower()
        folder.mkdir()
        monkeypatch.setenv(name, str(folder))
    for name in ("HOME", "USERPROFILE", "OPENCODE_TEST_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("OPENCODE_DISABLE_AUTOUPDATE", "1")
    project = tmp_path / "project"
    project.mkdir()
    # An existing project's permissive default must not bypass the chat approval.
    (project / "opencode.json").write_text(
        json.dumps({"permissions": [{"action": "*", "resource": "*", "effect": "allow"}]}), "utf-8"
    )
    sid = "chat_stable_local"
    emitted = []
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Models) as model,
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as gateway,
    ):
        model.recalled = False
        model.models = []
        gateway.app = Application(tmp_path / "records")
        cfg = gateway.app.settings.read()
        for role in ("weak", "strong"):
            cfg[role].update(
                model=role, key_env="", base_url=f"http://127.0.0.1:{model.server_port}/{role}/v1"
            )
        cfg.update(sample_rate=0, review_mode="broad")
        gateway.app.settings.save(cfg)
        workers = [threading.Thread(target=s.serve_forever, daemon=True) for s in (model, gateway)]
        for w in workers:
            w.start()

        def turn(prompt, ask, stopped=None):
            chat_runtime.run_turn(
                project,
                sid,
                prompt,
                gateway.server_port,
                cfg,
                lambda kind, msg: emitted.append((kind, msg)),
                ask,
                stopped or threading.Event(),
                state_dir=tmp_path / "runtime",
            )

        requests = []

        def approve(description):
            requests.append(description)
            assert not (project / "approved.txt").exists()
            return True

        try:
            turn("remember-first", lambda _x: False)
            assert "example-AB37" in "".join(m for k, m in emitted if k == "text")
            emitted.clear()
            turn("allow-write", approve)
            assert model.recalled and (project / "approved.txt").read_text() == "local test"
            assert len(requests) == 1 and "approved.txt" in requests[0]
            assert "example-AB37" not in "".join(m for k, m in emitted if k == "text")
            assert any(k == "tool" for k, _ in emitted)
            turn("deny-write", lambda description: requests.append(description) or False)
            assert len(requests) == 2 and not (project / "rejected.txt").exists()
            signal = threading.Event()
            asked = threading.Event()
            errors = []

            def waiting(description):
                asked.set()
                signal.wait(10)
                return True

            def run():
                try:
                    turn("cancel-write", waiting, signal)
                except Exception as exc:
                    errors.append(exc)

            w = threading.Thread(target=run, daemon=True)
            w.start()
            try:
                assert asked.wait(15)
            finally:
                signal.set()
                w.join(8)
            assert not w.is_alive() and not errors and not (project / "rejected.txt").exists()
            running = threading.Event()

            def cancel_command():
                try:
                    turn("cancel-command", lambda desc: requests.append(desc) or True, running)
                except Exception as exc:
                    errors.append(exc)

            action = threading.Thread(target=cancel_command, daemon=True)
            action.start()
            try:
                wait_until = time.monotonic() + 14
                while not (project / "started.txt").exists() and time.monotonic() < wait_until:
                    time.sleep(0.05)
                assert (project / "started.txt").is_file()
            finally:
                running.set()
                action.join(8)
            assert not action.is_alive() and not errors
            time.sleep(4)
            assert not (project / "late.txt").exists(), (
                "Approved shell continued after cancellation"
            )
            sessions = gateway.app.stores["live"].overview()["sessions"]
            assert [row["id"] for row in sessions] == [sid]
            assert {"weak", "strong"} <= set(model.models)
        finally:
            for s in (gateway, model):
                s.shutdown()
            for w in workers:
                w.join()
            for store in gateway.app.stores.values():
                store.close()
