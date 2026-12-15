"""Run the optional Chromium integration test with SPECHARNESS_BROWSER=1."""

import os
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

import pytest

from specharness.app import Application, Handler


@pytest.fixture
def template_workbench(tmp_path, monkeypatch):
    monkeypatch.setattr("specharness.chats.executable", lambda: None)
    app = Application(tmp_path / "state")
    existing_chat = app.chats.create("")["id"]
    posts = []

    class AuditedHandler(Handler):
        def do_POST(self):
            posts.append(self.path)
            self.send_error(405)

    with ThreadingHTTPServer(("127.0.0.1", 0), AuditedHandler) as server:
        server.app = app
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", existing_chat, posts
        finally:
            server.shutdown()
            thread.join()
            for store in app.stores.values():
                store.close()


def test_template_resources_are_served_by_the_workbench(template_workbench):
    origin, _, _ = template_workbench
    with urlopen(origin, timeout=3) as response:
        page = response.read().decode()
    assert page.index('src="/static/templates.js"') < page.index('src="/static/chat.js"')
    assert 'href="/static/templates.css"' in page
    for filename, mime in (("templates.js", "text/javascript"), ("templates.css", "text/css")):
        with urlopen(f"{origin}/static/{filename}", timeout=3) as response:
            assert response.headers.get_content_type() == mime
            assert response.read()


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
def test_template_library_and_draft_in_chrome(template_workbench):
    origin, chat, posts = template_workbench
    subprocess.run(
        ["node", str(Path(__file__).with_suffix(".cjs")), origin, chat], check=True, timeout=40
    )
    assert posts == []
