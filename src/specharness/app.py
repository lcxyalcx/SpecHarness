"""Local management console and OpenAI-compatible step scheduling API."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
import threading
import time
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from specagent.runtime.gateway import completion_to_sse
from specagent.server import OpenAIBackend

from . import __version__, selective, task_routing
from .chats import Chats
from .config import Settings
from .engine import StepError, run_step
from .processes import open_browser
from .segments import InvalidStep, Segment, json_object
from .store import Store

LOG = logging.getLogger("specharness")
LIMIT = 16 * 1024 * 1024
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/static/style.css": ("style.css", "text/css; charset=utf-8"),
    "/static/literata.woff2": ("literata.woff2", "font/woff2"),
    "/static/noto-serif-sc.woff2": ("noto-serif-sc.woff2", "font/woff2"),
    "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
for asset, mime in {
    "mark.svg": "image/svg+xml",
    "i18n.js": "text/javascript",
    "activity.js": "text/javascript",
    "evaluation.js": "text/javascript",
    "evaluation.css": "text/css",
    "delegated-study.json": "application/json",
    "delegated-study-v3.json": "application/json",
    "trace-filter.js": "text/javascript",
    "workbench.css": "text/css",
    "outputs.js": "text/javascript",
    "templates.js": "text/javascript",
    "templates.css": "text/css",
    "topology.js": "text/javascript",
    "setup.js": "text/javascript",
    "setup.css": "text/css",
    "chat.css": "text/css",
    "chat.js": "text/javascript",
    "tasks.js": "text/javascript",
    "studio.css": "text/css",
    "chat-router.js": "text/javascript",
    "chat-router.css": "text/css",
    "motion.css": "text/css",
}.items():
    STATIC[f"/static/{asset}"] = (asset, mime + "; charset=utf-8")


class Problem(Exception):
    def __init__(self, status, message, *, upstream_status=None):
        super().__init__(message)
        self.status = status
        self.upstream_status = upstream_status


def digest(value):
    encoded = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


@contextmanager
def data_lock(directory):
    """One serving process owns a data directory, including upstream idempotency checks."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "server.lock").open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit(f"Another SpecHarness server uses {directory}.") from exc
        yield


def identity(request, headers):
    for name in (
        "X-SpecHarness-Session-Id",
        "X-SpecAgent-Session-Id",
        "X-Session-Id",
        "X-OpenCode-Session",
        "X-OpenCode-Session-Id",
    ):
        if headers.get(name):
            sid = headers[name]
            if len(sid) > 180 or any(ord(c) < 32 for c in sid):
                raise Problem(400, "Invalid session ID.")
            return sid
    first = next((m for m in request["messages"] if m.get("role") == "user"), None)
    if first is None:
        raise Problem(400, "Include a session header or an initial user message.")
    return "auto-" + digest(first)[:24]


def provider_client(config, session_keys=None, *, timeout=90.0):
    def complete(role, request):
        endpoint = config[role]
        env_name = endpoint["key_env"]
        secret = (session_keys or {}).get(role) or (os.getenv(env_name) if env_name else "")
        if env_name and not secret:
            raise Problem(503, f"{role} 上游缺少环境变量 {env_name}。设置后请重启服务。")
        backend = OpenAIBackend(endpoint["base_url"], secret or "", timeout, max_retries=0)
        try:
            response = backend.complete(request, model=endpoint["model"])
        except (RuntimeError, ValueError, OSError) as exc:
            upstream_status = getattr(exc.__cause__, "code", None)
            status = f" HTTP {upstream_status}" if upstream_status else ""
            raise Problem(
                502,
                f"{role} 上游 {endpoint['model']} 调用失败{status}。请检查端点配置。",
                upstream_status=upstream_status,
            ) from exc
        response.pop("_specagent_transport", None)
        return response

    return complete


class Application:
    def __init__(self, directory):
        self.settings = Settings(directory)
        self.chats = Chats(directory, self)
        self.stores = {scope: Store(directory / f"{scope}.sqlite3") for scope in ("live", "demo")}
        # Serialize a single task's changes without retaining unbounded per-session locks.
        self.locks = [threading.Lock() for _ in range(127)]
        self.workspaces = {}

    def test_provider(self, role):
        config, keys = self.settings.runtime()
        complete = provider_client(config, keys, timeout=15.0)
        request = {
            "messages": [{"role": "user", "content": "Reply with OK."}],
            "max_completion_tokens": 256,
            "spec_harness": {"route": role},
        }
        checks = {}
        phases = ["chat", "review"] if role == "strong" else ["chat"]
        if role == "weak" and config["task_routing"] == "llm":
            phases.append("classify")
        for phase in phases:
            if phase == "classify":
                request = task_routing.classifier_request("Find the project README.")
                request["spec_harness"] = {"route": "weak"}
            elif phase == "review":
                request["messages"] = [{"role": "user", "content": 'Return {"repairs":[]}.'}]
                segment = Segment("text.1", "text", "answer", "OK")
                request["response_format"] = (
                    selective.review_format(
                        [segment], {segment.id}, allow_handoff=config["fallback_on_invalid"]
                    )
                    if config["review_mode"] == "selective"
                    else {"type": "json_object"}
                )
            started = time.monotonic()
            try:
                response, _ = run_step(
                    request, complete=complete, policy=config, session_id="probe", step_index=1
                )
                if phase == "review":
                    message = response["choices"][0]["message"]
                    if json_object(message["content"]) != {"repairs": []}:
                        raise InvalidStep("审核测试未返回要求的 JSON 裁决。")
                elif phase == "classify":
                    task_routing.from_classifier(response["choices"][0]["message"])
            except (StepError, InvalidStep) as exc:
                problem = exc.__cause__
                checks[phase] = {
                    "ok": False,
                    "error": str(problem) if isinstance(problem, Problem) else str(exc),
                }
                break
            checks[phase] = {"ok": True, "elapsed_ms": round((time.monotonic() - started) * 1000)}
        return {"role": role, "checks": checks}

    def step(
        self,
        request,
        session,
        *,
        request_id=None,
        scope="live",
        complete=None,
        config=None,
        workspace=None,
        repair_complete=None,
    ):
        store = self.stores[scope]
        session_keys = {}
        if scope == "live" and session.startswith("sh_"):
            request = self.chats.prepare_step(session, request)
        hints = request.get("spec_harness", {})
        requested_route = hints.get("route", "auto")
        if config is None:
            config, session_keys = self.settings.runtime()
            if scope == "live" and requested_route == "auto" and session.startswith("sh_"):
                preference = self.chats.policy(session)
                if preference == "quality":
                    config = {**config, "review_all": True}
                elif preference == "cost":
                    config = {**config, "sample_rate": 0, "review_long_answers": False}
        prices = {
            r: {"input": config[r]["input_price"], "output": config[r]["output_price"]}
            for r in ("weak", "strong")
        }
        request_hash = digest(request)
        worker = hints.get("worker")
        with self.locks[hash((scope, session)) % len(self.locks)]:
            if scope == "live":
                workspace = workspace or self.workspaces.get(session)
            if request_id:
                match = store.get_cached(session, request_id)
                if match:
                    if match["decision"].get("request_hash") != request_hash:
                        raise Problem(409, "同一个 Idempotency-Key 已用于不同请求。")
                    if match.get("expired") or match.get("response") is None:
                        raise Problem(409, "该请求已处理，原响应已过期。")
                    if (
                        workspace is not None
                        and match["decision"].get("status") != "failed"
                        and not match["response"]["choices"][0]["message"].get("tool_calls")
                        and not workspace.replayable_final()
                    ):
                        raise Problem(409, "当前工作区需重新复检，请使用新请求获取终稿。")
                    return match["response"], match["decision"]
            step_index = store.next_step(session)
            started = time.monotonic()
            checked_calls = []
            upstream = complete or provider_client(config, session_keys)

            def generate(prepared, *, location=None):
                return run_step(
                    prepared,
                    complete=upstream,
                    policy=config,
                    session_id=session,
                    step_index=step_index,
                    location=location,
                )

            try:
                if workspace is not None:
                    request, checked_calls = workspace.prepare(
                        request,
                        repair_complete or upstream,
                        role="weak" if requested_route == "weak" else "strong",
                        step=step_index,
                        adaptive=requested_route == "auto",
                    )
                if workspace is not None and workspace.pending is not None:
                    response, decision = workspace.continue_recovery(
                        request, generate, adaptive=requested_route == "auto"
                    )
                else:
                    location = (
                        workspace.first_edit_location(request)
                        if workspace is not None and requested_route == "auto"
                        else None
                    )
                    response, decision = generate(request, location=location)
            except (StepError, Problem) as exc:
                calls = checked_calls + list(getattr(exc, "calls", []))
                if calls:
                    route = (
                        "review"
                        if any(c.get("phase") in ("review", "verify") for c in calls)
                        else calls[0]["role"]
                    )
                    failure = {
                        "route": getattr(exc, "route", None) or route,
                        "reason": calls[-1].get(
                            "route_reason", calls[0].get("route_reason", "模型调用或验收失败")
                        ),
                        "status": "failed",
                        "requested_route": requested_route,
                        "worker": worker,
                        "task_assessment": getattr(exc, "task_assessment", None),
                        "drafted_segments": 0,
                        "reviewed_segments": 0,
                        "accepted_segments": 0,
                        "repaired_segments": 0,
                        "calls": calls,
                        "segments": [],
                    }
                    store.record(
                        session,
                        step_index,
                        failure,
                        round((time.monotonic() - started) * 1000),
                        prices,
                    )
                if isinstance(exc, Problem):
                    raise
                if isinstance(exc.__cause__, Problem):
                    problem = exc.__cause__
                    raise Problem(problem.status, str(problem)) from exc
                if not calls:
                    raise Problem(400, str(exc)) from exc
                raise Problem(502, f"步骤未通过调度或验收：{str(exc)[:280]}") from exc
            response = dict(response, model="specharness")
            decision["calls"] = checked_calls + decision["calls"]
            if len(decision["calls"]) > 1:
                usage = decision["calls"]
                if all(
                    type(c.get(k)) is int for c in usage for k in ("input_tokens", "output_tokens")
                ):
                    prompt = sum(c["input_tokens"] for c in usage)
                    output = sum(c["output_tokens"] for c in usage)
                    response["usage"] = {
                        "prompt_tokens": prompt,
                        "completion_tokens": output,
                        "total_tokens": prompt + output,
                    }
                else:
                    response.pop("usage", None)
            decision.update(
                index=step_index, request_hash=request_hash, requested_route=requested_route
            )
            if worker == "delegate":
                decision["worker"] = worker
            store.record(
                session,
                step_index,
                decision,
                round((time.monotonic() - started) * 1000),
                prices,
                request_id=request_id,
                response=response,
            )
            return response, decision


class WorkbenchServer(ThreadingHTTPServer):
    # A cold tab requests styles, scripts and fonts in parallel. The default
    # five pending sockets can drop assets when several task tabs open at once.
    request_queue_size = 64


class Handler(BaseHTTPRequestHandler):
    server_version = f"SpecHarness/{__version__}"

    def log_message(self, fmt, *args):
        LOG.debug(fmt, *args)

    def reply(self, status, data, mime="application/json; charset=utf-8", headers=None):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'",
        )
        for name, value in (headers or {}).items():
            self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        if self.headers.get_content_type() != "application/json":
            raise Problem(415, "Content-Type must be application/json.")
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 <= length <= LIMIT:
            raise Problem(413, "Request exceeds the 16 MiB limit.")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise Problem(400, "Expected a JSON object.")
        return value

    def handle_request(self):
        try:
            host = self.headers.get("Host", "")
            if urlsplit("//" + host).hostname not in ("localhost", "127.0.0.1", "::1"):
                raise Problem(403, "This service accepts loopback requests only.")
            origin = self.headers.get("Origin")
            if origin is not None and origin != f"http://{host}":
                raise Problem(403, "Cross-origin access is disabled.")
            self.dispatch()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except (Problem, ValueError, UnicodeError) as exc:
            self.reply(
                getattr(exc, "status", 400),
                {"error": {"message": str(exc), "type": "request_error"}},
            )
        except Exception:
            LOG.exception("Request failed")
            self.reply(500, {"error": {"message": "Internal server error."}})

    do_GET = do_POST = do_PUT = handle_request

    def dispatch(self):
        app = self.server.app
        parts = urlsplit(self.path)
        path = parts.path
        method = self.command
        scope = parse_qs(parts.query).get("scope", ["live"])[0]
        if scope not in app.stores:
            raise Problem(400, "scope must be live or demo.")
        store = app.stores[scope]
        if method == "GET" and path == "/api/folders":
            from .folders import browse

            self.reply(200, browse(parse_qs(parts.query).get("path", [""])[0]))
            return
        if method == "POST" and path == "/api/project-notes":
            if scope != "live":
                raise Problem(400, "请选择实际对话。")
            self.reply(200, app.chats.project_notes(self.body().get("project")))
            return
        if path == "/api/chats" or path.startswith("/api/chats/"):
            if scope != "live":
                raise Problem(400, "请选择实际对话。")
            if path == "/api/chats":
                if method == "GET":
                    self.reply(200, {"chats": app.chats.list()})
                    return
                if method == "POST":
                    body = self.body()
                    self.reply(
                        201,
                        app.chats.create(body.get("project", ""), body.get("policy", "balanced")),
                    )
                    return
            match = re.fullmatch(
                r"/api/chats/(sh_[0-9a-f]{32})"
                r"(?:/(messages|stop|feedback|memory|revoke|permissions/([0-9a-f]{32})))?",
                path,
            )
            if match:
                sid, action, permission = match.groups()
                if method == "GET" and action is None:
                    self.reply(200, app.chats.detail(sid))
                    return
                if method == "GET" and action == "feedback":
                    self.reply(
                        200,
                        app.chats.feedback_report(sid),
                        headers={
                            "Content-Disposition": 'attachment; filename="chat-feedback.json"'
                        },
                    )
                    return
                if method == "POST" and action:
                    body = self.body()
                    if action == "messages":
                        self.reply(
                            202,
                            app.chats.send(
                                sid,
                                body.get("text"),
                                body.get("request_id"),
                                self.server.server_port,
                                acceptance=body.get("acceptance", False),
                                acceptance_mode=body.get("acceptance_mode", "standard"),
                                recovery_policy=body.get("recovery_policy", "F"),
                                use_memory=body.get("use_memory", False),
                                memory_ids=body.get("memory_ids"),
                            ),
                        )
                    elif action == "feedback":
                        self.reply(200, app.chats.feedback(sid, body))
                    elif action == "memory":
                        self.reply(200, app.chats.memory(sid, body))
                    elif action == "revoke":
                        self.reply(200, app.chats.revoke(sid))
                    elif permission:
                        app.chats.answer(
                            sid, permission, body.get("allow"), scope=body.get("scope", "once")
                        )
                        self.reply(200, {"ok": True})
                    else:
                        app.chats.stop(sid)
                        self.reply(200, {"ok": True})
                    return
            raise Problem(404, "未找到对话接口。")
        if method == "GET":
            if path in STATIC:
                name, mime = STATIC[path]
                self.reply(200, files("specharness").joinpath("static", name).read_bytes(), mime)
                return
            if path == "/healthz":
                self.reply(200, {"status": "ok"})
                return
            if path == "/v1/models":
                self.reply(
                    200,
                    {
                        "object": "list",
                        "data": [
                            {
                                "id": "specharness",
                                "object": "model",
                                "created": 0,
                                "owned_by": "local",
                            }
                        ],
                    },
                )
                return
            if path == "/api/overview":
                self.reply(200, store.overview())
                return
            if path == "/api/config":
                self.reply(200, app.settings.read())
                return
            if path == "/api/setup":
                self.reply(200, app.settings.setup())
                return
            if path == "/api/opencode":
                from .opencode import availability

                self.reply(200, availability())
                return
        if method == "PUT" and path == "/api/setup":
            data = self.body()
            if "config" not in data or data.keys() - {"config", "api_keys"}:
                raise Problem(400, "请提交完整的模型配置。")
            app.settings.save(data["config"], api_keys=data.get("api_keys"))
            self.reply(200, app.settings.setup())
            return
        if method == "POST" and path == "/api/setup/test":
            role = self.body().get("role")
            if role not in ("weak", "strong"):
                raise Problem(400, "请选择小模型或大模型。")
            self.reply(200, app.test_provider(role))
            return
        if method == "POST" and path == "/api/opencode/launch":
            from .opencode import launch_desktop

            if scope != "live":
                raise Problem(400, "请切换到实际任务。")
            data = self.body()
            if data.keys() != {"project", "prompt"}:
                raise Problem(400, "请选择项目并填写任务。")
            try:
                sid = launch_desktop(
                    data["project"], data["prompt"], self.server.server_port, app.settings.read()
                )
            except OSError as exc:
                raise Problem(503, str(exc)) from exc
            store.register_session(sid)
            self.reply(201, {"session_id": sid})
            return
        if method == "PUT" and path == "/api/config":
            self.reply(200, app.settings.save(self.body()))
            return
        match = re.fullmatch(r"/api/sessions/([^/]+)(/outcome)?", path)
        if match:
            session = unquote(match.group(1))
            if method == "POST" and match.group(2):
                data = self.body()
                status = data.get("status")
                if status not in ("open", "success", "failed"):
                    raise Problem(400, "status must be open, success or failed.")
                try:
                    store.set_outcome(session, status, elapsed_ms=data.get("elapsed_ms"))
                except KeyError:
                    raise Problem(404, "任务不存在。") from None
                self.reply(200, {"id": session, "status": status})
                return
            if method == "GET" and not match.group(2):
                detail = store.session_detail(session)
                if detail is None:
                    raise Problem(404, "任务不存在。")
                self.reply(200, detail)
                return
        if method == "POST" and path == "/api/lab/offline":
            from .lab import run

            if parts.query or self.body():
                raise Problem(400, "离线评测只接受空 JSON 对象，不接受参数。")
            self.reply(200, run())
            return
        if method == "POST" and path == "/api/demo":
            from .demo import run_demo

            if int(self.headers.get("Content-Length", "0")):
                self.body()
            self.reply(200, run_demo(app))
            return
        if method == "POST" and path == "/v1/chat/completions":
            request = self.body()
            messages = request.get("messages")
            if (
                not isinstance(messages, list)
                or not messages
                or any(
                    not isinstance(m, dict) or not isinstance(m.get("role"), str) for m in messages
                )
            ):
                raise Problem(400, "messages must contain chat messages.")
            hints = request.get("spec_harness", {})
            route_header = self.headers.get("X-SpecHarness-Route")
            if route_header and isinstance(hints, dict):
                if "route" in hints and hints["route"] != route_header:
                    raise Problem(400, "Conflicting route overrides.")
                request["spec_harness"] = hints = {**hints, "route": route_header}
            if not isinstance(hints, dict) or hints.get("route", "auto") not in (
                "auto",
                "weak",
                "review",
                "strong",
            ):
                raise Problem(400, "Invalid spec_harness.route.")
            if request.get("n", 1) != 1:
                raise Problem(400, "Only a single scheduled choice is supported.")
            request_id = self.headers.get("Idempotency-Key") or None
            if request_id and len(request_id) > 256:
                raise Problem(400, "Idempotency-Key is too long.")
            sid = identity(request, self.headers)
            chats = getattr(app, "chats", None)
            with chats.track_step(sid) if chats is not None else nullcontext():
                response, decision = app.step(request, sid, request_id=request_id)
            headers = {
                "X-SpecHarness-Route": decision["route"],
                "X-SpecHarness-Step": decision["index"],
            }
            if request.get("stream") is True:
                self.reply(
                    200, completion_to_sse(response), "text/event-stream; charset=utf-8", headers
                )
            else:
                self.reply(200, response, headers=headers)
            return
        raise Problem(404, "Unknown endpoint.")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["run"]:
        from .opencode import main as run_opencode

        return run_opencode(argv[1:])
    if argv[:1] == ["postcheck"]:
        from .postcheck import main as postcheck

        return postcheck(argv[1:])
    if argv[:1] == ["compare"]:
        from .compare import main as compare

        return compare(argv[1:])
    if argv[:1] == ["lab"]:
        from .lab import main as lab

        return lab(argv[1:])
    parser = argparse.ArgumentParser(
        description="SpecHarness local coding-agent step scheduler",
        epilog="Use 'specharness run --help' to start a conversation.",
    )
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--data-dir", type=Path, default=Path.home() / ".specharness")
    parser.add_argument(
        "--workspace-checks", type=Path, help="Trusted local task check configuration"
    )
    parser.add_argument(
        "--open-browser", action="store_true", help="Open the console after startup"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    # Upstream errors can include provider payloads; the API returns a bounded diagnostic.
    logging.getLogger("specagent.server").setLevel(logging.CRITICAL)
    with data_lock(args.data_dir), WorkbenchServer(("127.0.0.1", args.port), Handler) as server:
        server.app = Application(args.data_dir)
        if args.workspace_checks:
            from .workspace_checks import load_workspace_checks

            session, hook = load_workspace_checks(args.workspace_checks)
            server.app.workspaces[session] = hook
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"SpecHarness {url}", flush=True)
        if args.open_browser:
            threading.Thread(
                target=open_browser, args=(url,), name="specharness-browser", daemon=True
            ).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
