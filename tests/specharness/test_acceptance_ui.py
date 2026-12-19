"""Use scripted chat events over a loopback-only workbench."""

import os
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from specharness.app import Application, Handler


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
def test_acceptance_ui(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: pytest.fail("provider"))
    app = Application(tmp_path)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.app = app
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            subprocess.run(
                [
                    "node",
                    str(Path(__file__).with_suffix(".cjs")),
                    f"http://127.0.0.1:{server.server_port}",
                ],
                check=True,
                timeout=45,
            )
            assert not app.chats.list()
        finally:
            server.shutdown()
            thread.join()
            for store in app.stores.values():
                store.close()
