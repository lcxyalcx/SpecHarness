import http.client
import queue
import threading
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from specharness import app, processes


@pytest.mark.parametrize("previous", [None, "/home/me/libraries"])
def test_external_processes_do_not_inherit_frozen_linux_libraries(monkeypatch, previous):
    monkeypatch.setattr(processes, "sys", SimpleNamespace(platform="linux", frozen=True))
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/_MEI/bundled")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    if previous is not None:
        monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", previous)
    monkeypatch.setattr(processes.shutil, "which", lambda name: "/usr/bin/" + name)
    launched = {}

    def run(command, *, env, **kwargs):
        launched.update(command=command, env=env)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(processes.subprocess, "run", run)
    assert processes.open_browser("http://127.0.0.1:18765/")
    assert launched["command"] == ["/usr/bin/xdg-open", "http://127.0.0.1:18765/"]
    assert launched["env"].get("LD_LIBRARY_PATH") == previous
    assert "LD_LIBRARY_PATH_ORIG" not in launched["env"]
    assert processes.os.environ["LD_LIBRARY_PATH"] == "/tmp/_MEI/bundled"


def test_console_serves_while_browser_launcher_waits(tmp_path, monkeypatch):
    listener = queue.Queue()
    release_browser = threading.Event()
    starting_browser = threading.Event()

    class ControlledServer(ThreadingHTTPServer):
        def serve_forever(self):
            listener.put(self)
            super().serve_forever(poll_interval=0.05)

    def browse(url):
        starting_browser.set()
        release_browser.wait(5)

    monkeypatch.setattr(app, "ThreadingHTTPServer", ControlledServer)
    monkeypatch.setattr(app, "open_browser", browse)
    worker = threading.Thread(
        target=app.main, args=(["--port", "0", "--data-dir", str(tmp_path), "--open-browser"],)
    )
    worker.start()
    server = None
    try:
        assert starting_browser.wait(5)
        server = listener.get(timeout=3)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        try:
            connection.request("GET", "/healthz")
            with connection.getresponse() as response:
                assert response.status == 200
        finally:
            connection.close()
    finally:
        release_browser.set()
        if server is None:
            server = listener.get(timeout=5)
        server.shutdown()
        worker.join(timeout=5)
        for store in server.app.stores.values():
            store.close()
