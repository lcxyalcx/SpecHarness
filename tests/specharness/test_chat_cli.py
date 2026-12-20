import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import UUID

import pytest

from specharness import cli


@pytest.mark.parametrize(
    ("command", "label"),
    [
        (["run"], "Project folder"),
        (["lab"], "scripted model responses"),
        (["lab", "--live"], "API charges"),
        (["compare"], "JSON file"),
    ],
)
def test_cli_help_in_english(command, label, capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main([*command, "--help"])
    assert exit_info.value.code == 0
    help_text = capsys.readouterr().out
    assert label in " ".join(help_text.split())
    assert all(not "\u4e00" <= char <= "\u9fff" for char in help_text)


@contextmanager
def server(status, events):
    requests = []

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, req))
            if self.path == "/api/chats":
                self.send_response(201)
                obj = {"id": "demo-123"}
            else:
                self.send_response(202)
                obj = {"id": "demo-123", "status": "running"}
            self.end_headers()
            self.wfile.write(json.dumps(obj).encode())

        def do_GET(self):
            assert self.path == "/api/chats/demo-123"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"status": status, "events": events}).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as http:
        listener = threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.01})
        listener.start()
        try:
            yield str(http.server_port), requests
        finally:
            http.shutdown()
            listener.join()


def test_run_opens_native_chat_with_message(monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(cli, "open_browser", opened.append)
    with server("idle", []) as (port, requests):
        assert cli.main(["run", "--port", port, "Hello!"]) == 0
    assert opened == [f"http://127.0.0.1:{port}/#chat/demo-123"]
    assert capsys.readouterr().out.strip() == opened[0]
    assert requests[0] == ("/api/chats", {})
    path, message = requests[1]
    assert path == "/api/chats/demo-123/messages" and message["text"] == "Hello!"
    assert UUID(message["request_id"]).version == 4


def test_headless_project_and_permission_requires_interactive_confirmation(tmp_path, capsys):
    last = {"id": 1, "kind": "assistant", "text": "native reply"}
    with server("idle", [last]) as (port, requests):
        assert (
            cli.main(["run", "--headless", "--project", str(tmp_path), "--port", port, "Hi"]) == 0
        )
    assert requests[0][1] == {"project": str(tmp_path.resolve())}
    assert capsys.readouterr().out.strip() == "native reply"
    pending = {"id": 2, "kind": "permission", "permission_id": "edit1", "text": "edit the project"}
    with server("waiting", [pending]) as (port, requests):
        assert cli.main(["run", "--headless", "--port", port, "Fix"]) == 2
    assert len(requests) == 2
    assert f"http://127.0.0.1:{port}/#chat/demo-123" in capsys.readouterr().err


def test_stopped_headless_conversation_exits_and_reports_status(capsys):
    with server("idle", [{"kind": "status", "text": "已停止回复。"}]) as (port, _):
        assert cli.main(["run", "--headless", "--port", port, "Hi"]) == 1
    assert "已停止回复。" in capsys.readouterr().err


@pytest.mark.parametrize("policy", ["I", "J", "K", "L", "M", "adaptive"])
def test_background_submission_is_noninteractive(tmp_path, capsys, monkeypatch, policy):
    monkeypatch.setattr(cli, "open_browser", lambda *_: pytest.fail("browser opened"))
    with server("queued", []) as (port, requests):
        assert (
            cli.main(
                [
                    "run",
                    "--project",
                    str(tmp_path),
                    "--port",
                    port,
                    "--background",
                    "--checks",
                    "adaptive",
                    "--recovery",
                    policy,
                    "--policy",
                    "quality",
                    "--use-memory",
                    "Fix the CSV parser",
                ]
            )
            == 0
        )
    assert len(requests) == 2 and capsys.readouterr().out.strip().endswith("/#chat/demo-123")
    assert requests[0][1]["policy"] == "quality"
    payload = requests[-1][1]
    assert payload["acceptance"] and payload["acceptance_mode"] == "adaptive"
    assert payload["use_memory"] is True
    assert payload["recovery_policy"] == policy


@pytest.mark.parametrize(
    "option",
    [
        ["--checks", "auto"],
        ["--use-memory"],
        ["--headless", "--background"],
        ["--recovery", "H"],
        ["--checks", "standard", "--recovery", "G"],
    ],
)
def test_background_options_are_validated(option):
    with pytest.raises(SystemExit, match="2"):
        cli.main(["run", *option, "Hello"])
