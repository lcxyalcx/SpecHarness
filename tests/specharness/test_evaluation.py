"""Exercise the local fixture boundary and the optional browser viewer."""

import json
import os
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from specharness import delegation_study, lab, study_report
from specharness.app import Application, Handler
from specharness.config import DEFAULT, validate


@pytest.fixture
def server(tmp_path, monkeypatch):
    app = Application(tmp_path)
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: pytest.fail("provider"))
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        httpd.app = app
        thread = threading.Thread(target=httpd.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield f"http://127.0.0.1:{httpd.server_port}", app
        finally:
            httpd.shutdown()
            thread.join()
            for store in app.stores.values():
                store.close()


def request(base, *, path="/api/lab/offline", body=b"{}", origin=None, mime="application/json"):
    headers = {"Content-Type": mime, "Origin": origin or base}
    with urlopen(Request(base + path, data=body, headers=headers), timeout=10) as response:
        return json.load(response)


def test_isolated_lab(server):
    base, app = server
    report = request(base)
    assert report["scope"] == "demo" and report["source"] == "scripted_local_fixtures"
    assert report["case_count"] == 5
    assert set(report["groups"]) == {"weak_only", "adaptive", "strong_only"}
    assert report["lab_targets"]["status"] == "not_applicable"
    assert report["paired_vs_strong"]["adaptive"]["cost_pairs"] == 5
    for store in app.stores.values():
        assert store.overview()["sessions"] == []
    for asset in ("evaluation.js", "evaluation.css"):
        with urlopen(f"{base}/static/{asset}") as response:
            assert response.status == 200


@pytest.mark.parametrize(
    "options,code",
    [
        ({"body": None}, 404),
        ({"body": b'{"live":false}'}, 400),
        ({"body": b'{"model":"x","config":{},"tasks":[]}'}, 400),
        ({"body": b"[]"}, 400),
        ({"path": "/api/lab/offline?live=1"}, 400),
        ({"path": "/api/lab/live"}, 404),
        ({"origin": "http://example.invalid"}, 403),
        ({"mime": "text/plain"}, 415),
    ],
)
def test_lab_refuses_parameters(server, monkeypatch, options, code):
    monkeypatch.setattr(lab, "run", lambda: pytest.fail("must not run"))
    with pytest.raises(HTTPError) as error:
        request(server[0], **options)
    assert error.value.code == code


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
def test_evaluation_panel(server, tmp_path):
    case = delegation_study.CASES[0]
    config = validate(DEFAULT)
    config["sample_rate"] = 0
    for role in ("weak", "strong"):
        config[role].update(input_price=1, output_price=1)

    def provider(_role, req):
        content = '{"repairs":[]}' if req.get("response_format") else "not json"
        return {
            "choices": [{"message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
        }

    rows = [
        delegation_study.run_trial(case, arm, config, provider)
        for arm in ("fixed_agent", "adaptive")
    ]
    report = study_report.build_report(
        {
            **delegation_study.manifest(rounds=2),
            "stop_reason": "budget_exhausted",
            "source": "openai_chat_completions",
        },
        rows,
        scope="demo",
    )
    fixture_report = tmp_path / "study.json"
    fixture_report.write_text(json.dumps(report), encoding="utf-8")
    subprocess.run(
        ["node", str(Path(__file__).with_suffix(".cjs")), server[0], str(fixture_report)],
        check=True,
        timeout=45,
    )
