"""Run OpenCode 2.x against the real local gateway and two loopback test models."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

DRAFT = "The file could not be read."
REPAIRED = "SpecHarness CLI smoke complete."


class Upstream(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model = req["model"]
        assert self.path == f"/{model}/v1/chat/completions"
        tools = [t["function"]["name"] for t in req.get("tools", [])]
        if model == "strong":
            evidence = json.loads(req["messages"][-1]["content"])
            repairs = [
                {"id": s["id"], "replacement": REPAIRED, "reason": "File read succeeded"}
                for s in evidence["segments"]
                if s["id"] in evidence["target_ids"] and s["value"] == DRAFT
            ]
            msg = {"role": "assistant", "content": json.dumps({"repairs": repairs})}
        elif "read" in tools and not any(m["role"] == "tool" for m in req["messages"]):
            args = {"path": str(self.server.probe)}
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "read_probe",
                        "type": "function",
                        "function": {"name": "read", "arguments": json.dumps(args)},
                    }
                ],
            }
        else:
            observed = any(
                self.server.marker in str(m.get("content"))
                for m in req["messages"]
                if m["role"] == "tool"
            )
            if observed:
                self.server.observed = True
            msg = {"role": "assistant", "content": DRAFT if observed else "File probe"}
        self.server.calls.append(model)
        body = json.dumps(
            {
                "id": "chatcmpl-smoke",
                "created": 1,
                "object": "chat.completion",
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": msg,
                        "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop",
                    }
                ],
                "usage": {"prompt_tokens": 40, "completion_tokens": 10, "total_tokens": 50},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def isolated_env(root):
    keep = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "LANG", "LC_ALL"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    for key in (
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
        "XDG_CONFIG_HOME",
        "XDG_STATE_HOME",
        "APPDATA",
        "LOCALAPPDATA",
        "TEMP",
        "TMP",
    ):
        path = root / key.lower()
        path.mkdir()
        env[key] = str(path)
    env.update(
        HOME=str(root),
        USERPROFILE=str(root),
        OPENCODE_TEST_HOME=str(root),
        HTTP_PROXY="http://127.0.0.1:9",
        HTTPS_PROXY="http://127.0.0.1:9",
        ALL_PROXY="http://127.0.0.1:9",
        NO_PROXY="127.0.0.1,localhost,::1",
        OPENCODE_DISABLE_AUTOUPDATE="1",
        DO_NOT_TRACK="1",
        NO_COLOR="1",
    )
    return env


def run(root, cli, upstream):
    workspace = root / "project"
    workspace.mkdir()
    upstream.probe = workspace / "probe.txt"
    upstream.marker = uuid.uuid4().hex
    upstream.probe.write_text(upstream.marker, encoding="utf-8")
    env = isolated_env(root)
    repo = Path(__file__).resolve().parents[2]
    env["PYTHONPATH"] = str(repo / "src")
    with subprocess.Popen(
        [sys.executable, "-m", "specharness", "--port", "0", "--data-dir", str(root / "records")],
        cwd=workspace,
        env=env,
        stdout=subprocess.PIPE,
        text=True,
    ) as gateway:
        try:
            line = gateway.stdout.readline()
            if not line.startswith("SpecHarness http://127.0.0.1:"):
                raise RuntimeError(f"Gateway startup failed: {line}")
            url = line.split()[1].rstrip("/")
            opener = build_opener(ProxyHandler({}))

            def api(path, payload=None):
                data = json.dumps(payload).encode() if payload is not None else None
                request = Request(
                    url + path,
                    data,
                    headers={"Content-Type": "application/json"},
                    method="PUT" if data is not None else "GET",
                )
                with opener.open(request, timeout=10) as resp:
                    return json.load(resp)

            settings = api("/api/config")
            for role in ("weak", "strong"):
                settings[role].update(
                    model=role,
                    key_env="",
                    input_price=1,
                    output_price=2,
                    base_url=f"http://127.0.0.1:{upstream.server_port}/{role}/v1",
                )
            settings["sample_rate"] = 0
            settings["review_mode"] = "broad"
            api("/api/config", settings)
            config = {
                "model": "specharness/agent",
                "providers": {
                    "specharness": {
                        "package": "@opencode/ai/providers/openai-compatible",
                        "settings": {"baseURL": url + "/v1", "apiKey": "local-test-only"},
                        "models": {"agent": {"modelID": "specharness"}},
                    }
                },
            }
            cmd = [
                cli,
                "run",
                "--standalone",
                "--format",
                "json",
                "--model",
                "specharness/agent",
                "Read probe.txt using the read tool and confirm completion.",
            ]
            launcher = "--launcher" in sys.argv
            if launcher:
                cmd = [
                    sys.executable,
                    "-m",
                    "specharness",
                    "run",
                    "--headless",
                    "--port",
                    url.rsplit(":", 1)[1],
                    "--project",
                    str(workspace),
                    cmd[-1],
                ]
                env["PYTHONIOENCODING"] = "utf-8"
            else:
                (workspace / "opencode.json").write_text(json.dumps(config), encoding="utf-8")
            cli_run = subprocess.run(
                cmd,
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
                check=False,
            )
            if cli_run.returncode or REPAIRED not in cli_run.stdout:
                raise RuntimeError(
                    f"OpenCode failed ({cli_run.returncode}): "
                    f"{cli_run.stderr[-2400:]}\n{cli_run.stdout[-2400:]}"
                )
            summaries = api("/api/overview")["sessions"]
            sessions = {s["id"]: api("/api/sessions/" + s["id"]) for s in summaries}
            assert {"weak", "strong"} <= set(upstream.calls), upstream.calls
            assert upstream.observed, "OpenCode did not return the file observation"
            events = [
                json.loads(line) for line in cli_run.stdout.splitlines() if line.startswith("{")
            ]
            if launcher:
                session_ids = {word for word in cli_run.stdout.split() if word.startswith("ses_")}
                assert not (workspace / "opencode.json").exists()
            else:
                session_ids = {event.get("sessionID") for event in events}
            assert set(sessions) <= session_ids and sessions, "OpenCode session IDs were lost"
            assert any(
                step["repaired_segments"]
                for session in sessions.values()
                for step in session["steps"]
            ), "The repaired draft was not recorded"
            print(
                json.dumps(
                    {
                        "steps": sum(s["steps"] for s in summaries),
                        "upstream_calls": upstream.calls,
                        "tool_result_observed": upstream.observed,
                        "session_routes": {
                            sid: [s["route"] for s in detail["steps"]]
                            for sid, detail in sessions.items()
                        },
                    }
                )
            )
        finally:
            gateway.terminate()


def main():
    cli = shutil.which("opencode") or shutil.which("opencode.cmd")
    if not cli:
        raise SystemExit("Install OpenCode 2.x to run this opt-in integration check.")
    if os.name == "nt" and cli.lower().endswith((".cmd", ".bat", ".ps1")):
        native = Path(cli).parent / "node_modules/@opencode/cli/bin/opencode.exe"
        cli = str(native) if native.is_file() else cli
    with tempfile.TemporaryDirectory(prefix="specharness-opencode-") as temp:
        with ThreadingHTTPServer(("127.0.0.1", 0), Upstream) as server:
            server.calls = []
            server.observed = False
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                run(Path(temp), cli, server)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
