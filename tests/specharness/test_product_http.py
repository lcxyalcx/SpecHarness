import json
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from specharness.app import Application, Handler


@contextmanager
def serving(handler, app=None):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        server.app = app
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(2)
            if app:
                for store in app.stores.values():
                    store.close()


def http(base, path, body=None, *, method=None, headers=None):
    req = urllib.request.Request(
        base + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        response = opener.open(req, timeout=10)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        data = response.read()
        if response.headers.get_content_type() == "application/json":
            data = json.loads(data)
        return response.status, dict(response.headers), data


def test_two_upstreams_sdk_wire_and_replay(tmp_path, monkeypatch):
    seen = []

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((payload["model"], self.headers.get("Authorization"), payload))
            assert self.path == "/v1/chat/completions" and payload["stream"] is False
            text = "6" if payload["model"] == "mini" else '{"repairs":[]}'
            data = json.dumps(
                {
                    "id": "chatcmpl-1",
                    "created": 1,
                    "model": payload["model"],
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": text},
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("TEST_SMALL_KEY", "first-test-value")
    monkeypatch.setenv("TEST_LARGE_KEY", "second-test-value")
    with (
        serving(Upstream) as small,
        serving(Upstream) as large,
        serving(Handler, Application(tmp_path)) as product,
    ):
        config = http(product, "/api/config")[2]
        assert config["review_mode"] == "selective"
        config["review_mode"] = "broad"
        config["weak"].update(
            base_url=small + "/v1",
            model="mini",
            key_env="TEST_SMALL_KEY",
            input_price=1,
            output_price=2,
        )
        config["strong"].update(
            base_url=large + "/v1",
            model="large",
            key_env="TEST_LARGE_KEY",
            input_price=2,
            output_price=4,
        )
        assert http(product, "/api/config", config, method="PUT")[0] == 200
        headers = {"X-SpecHarness-Session-Id": "trial", "Idempotency-Key": "step-1"}
        req = {"model": "specharness", "messages": [{"role": "user", "content": "2*3?"}]}
        status, hdr, answer = http(product, "/v1/chat/completions", req, headers=headers)
        assert status == 200 and hdr["X-SpecHarness-Route"] == "review"
        assert answer["choices"][0]["message"]["content"] == "6"
        assert answer["usage"]["total_tokens"] == 24
        assert http(product, "/v1/chat/completions", req, headers=headers)[2] == answer
        assert (
            http(product, "/v1/chat/completions", dict(req, stream=True), headers=headers)[0] == 409
        )
        assert [(m, k) for m, k, _ in seen] == [
            ("mini", "Bearer first-test-value"),
            ("large", "Bearer second-test-value"),
        ]
        status, hdr, events = http(
            product,
            "/v1/chat/completions",
            dict(req, stream=True),
            headers={"X-SpecHarness-Session-Id": "trial", "X-SpecHarness-Route": "strong"},
        )
        assert status == 200 and hdr["X-SpecHarness-Route"] == "strong"
        assert events.endswith(b"data: [DONE]\n\n") and len(seen) == 3
        assert http(product, "/api/sessions/trial/outcome", {"status": "success"})[0] == 200
        metrics = http(product, "/api/overview")[2]["metrics"]
        assert metrics["steps"] == 2 and metrics["task_success_rate"] == 1
        assert metrics["acceptance_rate"] == 1 and metrics["avg_step_cost_usd"] > 0
        assert http(product, "/api/overview?scope=demo")[2]["metrics"]["steps"] == 0


def test_llm_task_routing_wire_usage_and_replay(tmp_path, monkeypatch):
    requests = []

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            content = "Ready"
            if body["model"] == "mini":
                content = json.dumps(
                    dict(kind="design", complexity="high", estimated_steps="6+", signals=[])
                )
            data = json.dumps(
                {
                    "model": body["model"],
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": content},
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 2},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    app = Application(tmp_path)
    with serving(Upstream) as server, serving(Handler, app) as product:
        cfg = http(product, "/api/config")[2]
        cfg["task_routing"] = "llm"
        for role, name, price in (("weak", "mini", 1), ("strong", "large", 3)):
            cfg[role].update(
                base_url=server + "/v1",
                model=name,
                key_env="",
                input_price=price,
                output_price=price,
            )
        assert http(product, "/api/config", cfg, method="PUT")[0] == 200
        headers = {"X-SpecHarness-Session-Id": "routed", "Idempotency-Key": "first"}
        req = {"model": "specharness", "messages": [{"role": "user", "content": "Plan the move"}]}
        status, hdr, answer = http(product, "/v1/chat/completions", req, headers=headers)
        assert status == 200 and hdr["X-SpecHarness-Route"] == "strong"
        assert answer["choices"][0]["message"]["content"] == "Ready"
        assert answer["usage"]["total_tokens"] == 24
        assert http(product, "/v1/chat/completions", req, headers=headers)[2] == answer
        assert [r["model"] for r in requests] == ["mini", "large"]
        assert requests[0]["response_format"]["json_schema"]["name"] == "task_assessment"
        assert requests[1]["messages"] == req["messages"]
        step = http(product, "/api/sessions/routed")[2]["steps"][0]
        assert step["task_assessment"]["source"] == "llm"
        assert [c["phase"] for c in step["calls"]] == ["classify", "direct"]
        assert round(step["cost_usd"], 8) == 0.000048
        requests.clear()
        probe = http(product, "/api/setup/test", {"role": "weak"})[2]
        assert probe["checks"]["classify"]["ok"]
        assert [r["model"] for r in requests] == ["mini", "mini"]
        assert "response_format" not in requests[0]
        assert requests[1]["response_format"]["json_schema"]["name"] == "task_assessment"


def test_anonymous_upstreams_receive_no_authorization_header(tmp_path, monkeypatch):
    received = []

    class AnonymousOnly(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.headers.get("Authorization") is not None:
                self.send_error(401, "This endpoint expects anonymous requests")
                return
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append(request["model"])
            response = json.dumps(
                {
                    "model": request["model"],
                    "choices": [
                        {"message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}
                    ],
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with (
        serving(AnonymousOnly) as upstream,
        serving(Handler, Application(tmp_path)) as product,
    ):
        config = http(product, "/api/setup")[2]["config"]
        for role in ("weak", "strong"):
            config[role].update(base_url=upstream + "/v1", model=role, key_env="")
        assert http(product, "/api/setup", {"config": config}, method="PUT")[0] == 200
        for role in ("weak", "strong"):
            status, _, value = http(
                product,
                "/v1/chat/completions",
                {"model": "specharness", "messages": [{"role": "user", "content": "Hello"}]},
                headers={"X-SpecHarness-Route": role, "X-SpecHarness-Session-Id": role},
            )
            assert status == 200, value
            assert value["choices"][0]["message"]["content"] == "OK"
        assert received == ["weak", "strong"]


def test_provider_probes_and_adaptive_fallback_on_review_rejection(tmp_path, monkeypatch):
    seen = []
    reject_schema = False

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            structured = "response_format" in request
            seen.append((request["model"], structured))
            if structured and reject_schema:
                self.send_error(400, "json_schema unavailable")
                return
            if structured:
                assert request["response_format"]["json_schema"]["strict"]
            content = (
                '{"repairs":[]}'
                if structured
                else "I fixed the bug."
                if request["model"] == "weak"
                else "Reviewed directly."
            )
            body = json.dumps(
                {
                    "model": request["model"],
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": content},
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 2},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with serving(Upstream) as upstream, serving(Handler, Application(tmp_path)) as product:
        config = http(product, "/api/setup")[2]["config"]
        for role in ("weak", "strong"):
            config[role].update(
                base_url=upstream + "/v1", model=role, key_env="", input_price=1, output_price=1
            )
        assert http(product, "/api/setup", {"config": config}, method="PUT")[0] == 200
        for role in ("weak", "strong"):
            status, _, probe = http(product, "/api/setup/test", {"role": role})
            assert status == 200
            expected = {"chat", "review"} if role == "strong" else {"chat"}
            assert set(probe["checks"]) == expected
            assert all(check["ok"] for check in probe["checks"].values())
        reject_schema = True
        status, _, probe = http(product, "/api/setup/test", {"role": "strong"})
        assert status == 200 and probe["checks"]["chat"]["ok"]
        assert not probe["checks"]["review"]["ok"]
        assert "HTTP 400" in probe["checks"]["review"]["error"]
        config["task_routing"] = "llm"
        assert http(product, "/api/config", config, method="PUT")[0] == 200
        probe = http(product, "/api/setup/test", {"role": "weak"})[2]
        assert probe["checks"]["chat"]["ok"]
        assert not probe["checks"]["classify"]["ok"]
        assert "HTTP 400" in probe["checks"]["classify"]["error"]
        config["task_routing"] = "local"
        assert http(product, "/api/config", config, method="PUT")[0] == 200
        assert http(product, "/api/overview")[2]["sessions"] == []

        seen.clear()
        request = {"messages": [{"role": "user", "content": "Fix the bug."}]}
        headers = {"X-SpecHarness-Session-Id": "fallback", "Idempotency-Key": "step"}
        status, result_headers, result = http(
            product, "/v1/chat/completions", request, headers=headers
        )
        assert status == 200 and result_headers["X-SpecHarness-Route"] == "strong"
        assert result["choices"][0]["message"]["content"] == "Reviewed directly."
        assert http(product, "/v1/chat/completions", request, headers=headers)[2] == result
        assert seen == [("weak", False), ("strong", True), ("strong", False)]
        step = http(product, "/api/sessions/fallback")[2]["steps"][0]
        assert step["requested_route"] == "auto"
        assert [c["phase"] for c in step["calls"]] == ["draft", "review", "fallback"]
        assert step["cost_usd"] is None
        assert step["known_cost_usd"] > 0


def test_outcome_timing_migrates_existing_database(tmp_path):
    with sqlite3.connect(tmp_path / "live.sqlite3") as db:
        db.executescript("""
            CREATE TABLE sessions (id TEXT PRIMARY KEY, status TEXT NOT NULL,
                                   created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            INSERT INTO sessions VALUES ('previous', 'success', 'created', 'updated');
        """)
    with serving(Handler, Application(tmp_path)) as product:
        path = "/api/sessions/previous"
        old = http(product, path)[2]
        assert old["elapsed_ms"] is None and old["status"] == "success"
        for elapsed in (0, -5, True, "1000"):
            assert (
                http(product, path + "/outcome", {"status": "failed", "elapsed_ms": elapsed})[0]
                == 400
            )
        outcome = {"status": "success", "elapsed_ms": 2500.5}
        assert http(product, path + "/outcome", outcome)[0] == 200
        assert http(product, path)[2]["elapsed_ms"] == 2500.5
        assert http(product, path + "/outcome", {"status": "open"})[0] == 200
        assert http(product, path)[2]["elapsed_ms"] is None


def test_demo_is_isolated_and_uses_real_tools(tmp_path):
    app = Application(tmp_path)
    with serving(Handler, app) as base:
        status, _, index = http(base, "/")
        assert status == 200
        assets = set()

        class Assets(HTMLParser):
            def handle_starttag(self, tag, attrs):
                for name, value in attrs:
                    if name in ("src", "href") and value and value.startswith("/static/"):
                        assets.add(value)

        parser = Assets()
        parser.feed(index.decode("utf-8"))
        parser.close()
        assert {
            "/static/style.css",
            "/static/i18n.js",
            "/static/literata.woff2",
            "/static/app.js",
            "/static/workbench.css",
            "/static/trace-filter.js",
            "/static/outputs.js",
            "/static/templates.js",
            "/static/templates.css",
            "/static/evaluation.js",
            "/static/evaluation.css",
        } <= assets
        types = {
            "css": "text/css",
            "js": "text/javascript",
            "svg": "image/svg+xml",
            "woff2": "font/woff2",
        }
        for path in sorted(assets | {"/static/noto-serif-sc.woff2"}):
            status, headers, body = http(base, path)
            assert status == 200 and body, path
            suffix = urllib.parse.urlsplit(path).path.rsplit(".", 1)[-1]
            if suffix == "woff2":
                assert body.startswith(b"wOF2"), path
            if suffix in types:
                assert headers["Content-Type"].split(";")[0] == types[suffix], path
        for path in ("/healthz", "/v1/models"):
            assert http(base, path)[0] == 200
        assert http(base, "/api/demo", {}, headers={"Origin": "http://unrelated.invalid"})[0] == 403
        status, _, demo = http(base, "/api/demo", {})
        assert status == 200 and demo["status"] == "success"
        assert demo["routes"] == ["weak", "review", "weak", "weak", "strong", "weak", "review"]
        assert len(demo["frames"]) == len(demo["routes"])
        double, triple = demo["frames"][1]
        assert double["draft"] == double["written"]
        assert triple["draft"].endswith("return n * 2\n")
        assert triple["written"].endswith("return n * 3\n")
        assert demo["frames"][4] == [{"tool": "run_tests", "passed": True}]
        assert "output" not in json.dumps(demo["frames"])
        path = "/api/sessions/" + demo["session_id"]
        assert http(base, path)[0] == 404
        detail = http(base, path + "?scope=demo")[2]
        assert [s["status"] for s in detail["steps"][1]["segments"]] == ["accepted", "repaired"]
        assert http(base, "/api/overview")[2]["sessions"] == []
        activity = http(base, "/api/overview?scope=demo")[2]["activity"]
        assert sum(b["steps"] for b in activity) == 7
        assert {b["route"] for b in activity} == {"weak", "review", "strong"}


def test_setup_session_credentials_and_legacy_config(tmp_path, monkeypatch):
    app = Application(tmp_path)
    monkeypatch.setenv("MODEL_TEST_TOKEN", "test-env-value")
    with serving(Handler, app) as base:
        cfg = http(base, "/api/config")[2]
        cfg["weak"].update(key_env="MODEL_TEST_TOKEN", base_url="http://localhost:1234/v1")
        update = {"config": cfg, "api_keys": {"weak": "test-process-only"}}
        status, _, setup = http(base, "/api/setup", update, method="PUT")
        assert status == 200 and setup["credentials"]["weak"] == {
            "session_key_set": True,
            "env_key_set": True,
        }
        assert "test-process-only" not in str(setup)
        assert "test-process-only" not in app.settings.path.read_text()
        assert app.settings.runtime()[1] == {"weak": "test-process-only"}
        assert http(base, "/api/config", cfg, method="PUT")[2] == cfg
        assert app.settings.runtime()[1] == {"weak": "test-process-only"}
        assert (
            http(base, "/api/setup", dict(config=cfg, api_keys={"weak": None}), method="PUT")[0]
            == 200
        )
        assert not app.settings.runtime()[1]
        assert http(base, "/api/setup", update, method="PUT")[0] == 200
        cfg["weak"]["base_url"] = "http://localhost:5678/v1"
        assert http(base, "/api/config", cfg, method="PUT")[0] == 200
        assert app.settings.runtime()[1] == {}
        assert (
            http(
                base, "/api/setup", update, method="PUT", headers={"Origin": "http://other.invalid"}
            )[0]
            == 403
        )


def test_launch_registers_real_session_and_rejects_foreign_origins(tmp_path, monkeypatch):
    from specharness import opencode

    app = Application(tmp_path)
    launched = []

    def native(directory, prompt, port, config):
        launched.append((directory, prompt, port))
        return "ses_testlaunch"

    monkeypatch.setattr(opencode, "launch_desktop", native)
    with serving(Handler, app) as base:
        data = {"project": str(tmp_path), "prompt": "测试默认参数"}
        path = "/api/opencode/launch"
        assert http(base, path, data, headers={"Origin": "http://other.invalid"})[0] == 403
        assert http(base, path + "?scope=demo", data)[0] == 400
        status, _, result = http(base, path, data)
        assert status == 201 and result == {"session_id": "ses_testlaunch"}
        assert len(launched) == 1
        task = http(base, "/api/sessions/ses_testlaunch")[2]
        assert task["status"] == "open" and not task["steps"]
