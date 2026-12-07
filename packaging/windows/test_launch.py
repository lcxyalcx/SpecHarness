import json
import socket
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import launch  # noqa: E402


@contextmanager
def listening(pages, version=launch.__version__):
    class Endpoint(BaseHTTPRequestHandler):
        server_version = f"SpecHarness/{version}"

        def log_message(self, *args):
            pass

        def do_GET(self):
            value = pages.get(self.path)
            self.send_response(200 if value is not None else 404)
            self.end_headers()
            self.wfile.write(json.dumps(value).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def test_reuse_requires_setup_and_native_chat_capabilities():
    models = {"/healthz": {"status": "ok"}, "/v1/models": {"data": [{"id": "specharness"}]}}
    with listening(models) as port:
        assert launch.existing_console(port) == "occupied"
    roles = {"weak": {}, "strong": {}}
    pages = {**models, "/api/setup": {"config": roles, "credentials": roles}}
    with listening(pages) as port:
        assert launch.existing_console(port) == "occupied"
    pages["/api/opencode"] = {"available": False, "desktop_launch": True}
    with listening(pages) as port:
        assert launch.existing_console(port) == "occupied"
    pages["/api/chats"] = {"chats": []}
    for released in ("0.2.0", "0.2.1", "0.2.2"):
        with listening(pages, version=released) as port:
            assert launch.existing_console(port) == "occupied"
    with listening(pages) as port:
        assert launch.existing_console(port) == "current"
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        unused_port = reserved.getsockname()[1]
    assert launch.existing_console(unused_port) == "free"


@pytest.mark.parametrize(
    "state, expected", [("occupied", ["notice"]), ("current", ["browser"]), ("free", ["serve"])]
)
def test_no_arg_launch_keeps_existing_process(state, expected, monkeypatch):
    events = []
    monkeypatch.setattr(sys, "argv", ["SpecHarness.exe"])
    monkeypatch.setattr(launch, "existing_console", lambda port: state)
    monkeypatch.setattr(launch, "occupied_notice", lambda: events.append("notice"))
    monkeypatch.setattr(launch, "open_browser", lambda _: events.append("browser"))
    monkeypatch.setattr(launch, "main", lambda _: events.append("serve") or 0)
    assert launch.launch() == (1 if state == "occupied" else 0)
    assert events == expected
