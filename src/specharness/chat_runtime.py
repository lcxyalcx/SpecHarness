"""Run isolated background coding turns over the local agent's stdio protocol."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import queue
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .opencode import launch_spec


class RuntimeUnavailable(RuntimeError):
    """The local runtime could not start. No user turn has been dispatched."""


class _Stopped(Exception):
    pass


_TOOL_NAMES = {
    "read": "读取文件",
    "search": "搜索文件",
    "edit": "修改文件",
    "delete": "删除文件",
    "move": "移动文件",
    "execute": "执行命令",
    "fetch": "访问网络",
}
_TOOL_STATUS = {"pending": "准备", "completed": "完成", "failed": "失败"}


def _tool_title(tool):
    action = _TOOL_NAMES.get(tool.get("kind"), "运行工具")
    paths = [p["path"] for p in tool.get("locations", []) if isinstance(p, dict) and p.get("path")]
    args = tool.get("rawInput")
    if not paths and isinstance(args, dict):
        paths = [v for k, v in args.items() if k in ("path", "filePath") and isinstance(v, str)]
    return action + (" · " + "、".join(paths) if paths else "")


def _permission_description(tool):
    lines = [_tool_title(tool)]
    args = tool.get("rawInput")
    if isinstance(args, dict):
        # A command must be shown in full before it can be authorized.
        lines.extend(str(args[k]) for k in ("command", "cmd", "script", "code") if args.get(k))
    for part in tool.get("content", []):
        if part.get("type") == "diff":
            old = (part.get("oldText") or "").splitlines()
            new = (part.get("newText") or "").splitlines()
            lines.extend(
                difflib.unified_diff(old, new, fromfile="修改前", tofile="修改后", n=2, lineterm="")
            )
    if len(lines) == 1 and args:
        lines.append(json.dumps(args, ensure_ascii=False, indent=2))
    return "\n".join(lines)


def _choose_permission(params, ask, stopped):
    tool = params.get("toolCall") or {}
    options = {o.get("kind"): o.get("optionId") for o in params.get("options", [])}
    allow = options.get("allow_once")
    reject = options.get("reject_once")
    choice = reject
    if allow and not stopped.is_set():
        replies = queue.Queue(maxsize=1)

        def decide():
            try:
                replies.put(ask(_permission_description(tool)) is True)
            except Exception:
                replies.put(False)

        # An interrupted prompt never grants permission, even if a late answer arrives.
        worker = threading.Thread(target=decide, name="coding-approval", daemon=True)
        worker.start()
        while not stopped.is_set():
            try:
                choice = allow if replies.get(timeout=0.1) else reject
                break
            except queue.Empty:
                continue
    outcome = (
        {"outcome": "cancelled"}
        if stopped.is_set() or not choice
        else {"outcome": "selected", "optionId": choice}
    )
    return {"outcome": outcome}


class _Connection:
    def __init__(self, child, emit, ask, stopped):
        self.child = child
        self.emit, self.ask, self.stopped = emit, ask, stopped
        self.incoming = queue.Queue()
        self.reader = threading.Thread(target=self._read, name="coding-events", daemon=True)
        self.reader.start()
        self.counter = 0
        self.native = None
        self.tools = {}

    def _read(self):
        try:
            for line in self.child.stdout:
                if line.strip():
                    self.incoming.put(json.loads(line))
        except (OSError, ValueError):
            pass
        finally:
            self.incoming.put(None)

    def send(self, data):
        data = {"jsonrpc": "2.0", **data}
        try:
            self.child.stdin.write(json.dumps(data, ensure_ascii=False).encode("utf-8") + b"\n")
            self.child.stdin.flush()
        except (OSError, ValueError) as exc:
            raise RuntimeError("编码服务的连接已关闭。") from exc

    def request(self, method, params, *, live=False):
        self.counter += 1
        ident = self.counter
        self.send({"id": ident, "method": method, "params": params})
        # Tool activity and a user's approval can take arbitrarily long.
        deadline = None if live else time.monotonic() + 28
        while True:
            if self.stopped.is_set():
                raise _Stopped
            if deadline is not None and time.monotonic() > deadline:
                raise RuntimeError("编码服务建立连接超时。")
            try:
                message = self.incoming.get(timeout=0.15)
            except queue.Empty:
                continue
            if message is None or not isinstance(message, dict):
                raise RuntimeError("编码服务意外断开。")
            verb = message.get("method")
            if verb:
                self._event(verb, message, live)
            elif message.get("id") == ident:
                if "error" in message:
                    raise RuntimeError("编码服务未能完成本次请求。请检查模型连接后重试。")
                return message.get("result") or {}

    def _event(self, method, msg, live):
        body = msg.get("params") or {}
        matches = live and body.get("sessionId") == self.native
        if "id" in msg:
            if method == "session/request_permission":
                result = (
                    _choose_permission(body, self.ask, self.stopped)
                    if matches
                    else {"outcome": {"outcome": "cancelled"}}
                )
                self.send({"id": msg["id"], "result": result})
            else:
                self.send(
                    {"id": msg["id"], "error": {"code": -32601, "message": "Unsupported method"}}
                )
        elif method == "session/update" and matches:
            update = body.get("update") or {}
            tag = update.get("sessionUpdate")
            if tag == "agent_message_chunk":
                content = update.get("content") or {}
                if content.get("type") == "text" and isinstance(content.get("text"), str):
                    self.emit("text", content["text"])
            elif tag in ("tool_call", "tool_call_update"):
                tid = update.get("toolCallId")
                tool = self.tools.setdefault(tid, {})
                tool.update(update)
                stage = _TOOL_STATUS.get(update.get("status"))
                if stage:
                    self.emit("tool", stage + " · " + _tool_title(tool))
            elif tag == "session_info_update":
                retry = (update.get("_meta") or {}).get("opencode/retry")
                if isinstance(retry, dict) and retry.get("attempt", 0) >= 3:
                    raise RuntimeError("模型服务连续未能响应，请检查端点、模型和密钥。")

    def close(self, interrupted):
        child = self.child
        if interrupted and self.native and child.poll() is None:
            try:
                self.send({"method": "session/cancel", "params": {"sessionId": self.native}})
            except RuntimeError:
                pass
        try:
            child.stdin.close()
        except OSError:
            pass
        try:
            child.wait(timeout=0.65 if interrupted else 2)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(child.pid)],
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    check=False,
                )
            else:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
        self.reader.join(timeout=1)
        child.stdout.close()


def _remember(path, project, native):
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, delete=False, encoding="utf-8"
    ) as f:
        draft = Path(f.name)
        json.dump({"project": str(project), "native": native}, f)
    try:
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)


def run_turn(project, session_id, prompt, port, config, emit, ask, stopped, *, state_dir=None):
    """Send one conversational turn and emit text and tool events. Approval is one use only."""
    if stopped.is_set():
        return
    project = Path(project).resolve(strict=True)
    if (
        not project.is_dir()
        or not isinstance(session_id, str)
        or not session_id
        or len(session_id) > 180
        or not session_id.isascii()
        or any(ord(c) < 33 or ord(c) > 126 for c in session_id)
    ):
        raise ValueError("编码项目或会话编号无效。")
    if not isinstance(prompt, str) or not prompt.strip() or "\0" in prompt:
        raise ValueError("请填写本次编码任务。")
    state = Path(state_dir or Path.home() / ".specharness" / "chat-runtime").resolve()
    state.mkdir(parents=True, exist_ok=True)
    mapping = state / (hashlib.sha256(session_id.encode()).hexdigest() + ".json")
    previous = None
    if mapping.exists():
        try:
            record = json.loads(mapping.read_text("utf-8"))
            if (
                record["project"] != str(project)
                or not isinstance(record["native"], str)
                or not record["native"]
            ):
                raise ValueError
            previous = record["native"]
        except (OSError, KeyError, ValueError) as exc:
            raise RuntimeError("无法恢复此项目的历史编码会话。") from exc
    try:
        # ACP sends the task over session/prompt. The CLI prompt limit applies to user
        # input at Chats.send, before the host adds acceptance criteria and diagnostics.
        _, args, _, env = launch_spec(str(project), "acp", port, config)
    except FileNotFoundError as exc:
        if previous:
            raise RuntimeError("此会话使用的本机编码组件暂时不可用。") from exc
        raise RuntimeUnavailable("本机尚未安装后台编码组件。") from exc
    except ValueError as exc:
        raise RuntimeError("无法读取后台编码配置或任务内容。") from exc
    overlay = json.loads(env["OPENCODE_CONFIG_CONTENT"])
    provider = overlay["providers"]["specharness"]
    provider["settings"]["headers"] = {"X-SpecHarness-Session-Id": session_id}
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(
        {
            "model": "specharness/agent",
            "providers": {"specharness": provider},
            "update": "disable",
            "policies": [
                {"action": "provider.use", "resource": "*", "effect": "deny"},
                {"action": "provider.use", "resource": "specharness", "effect": "allow"},
            ],
            "permissions": [{"action": "*", "resource": "*", "effect": "ask"}]
            + [
                {"action": name, "resource": "*", "effect": "allow"}
                for name in ("read", "grep", "glob")
            ],
        }
    )
    # Keep agent session databases and provider settings local to this product instance.
    for key in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        directory = state / key.lower()
        directory.mkdir(exist_ok=True)
        env[key] = str(directory)
    flags = (
        {"creationflags": subprocess.CREATE_NO_WINDOW}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    try:
        child = subprocess.Popen(
            [args[0], "acp"],
            cwd=project,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            **flags,
        )
    except OSError as exc:
        if previous:
            raise RuntimeError("暂时无法重新连接已有的编码会话。") from exc
        raise RuntimeUnavailable("无法启动本机后台编码组件。") from exc
    conn = _Connection(child, emit, ask, stopped)
    completed = False
    try:
        try:
            hello = conn.request(
                "initialize",
                {
                    "protocolVersion": 1,
                    "clientCapabilities": {},
                    "clientInfo": {"name": "SpecHarness", "version": "1"},
                },
            )
            if hello.get("protocolVersion") != 1 or not hello.get("agentCapabilities", {}).get(
                "loadSession"
            ):
                raise RuntimeUnavailable("本机编码组件不支持可恢复的后台会话。")
        except RuntimeError as exc:
            if previous:
                raise RuntimeError("暂时无法重新连接已有的编码会话。") from exc
            raise RuntimeUnavailable("本机编码组件暂时无法建立连接。") from exc
        options = {"cwd": str(project), "mcpServers": []}
        if previous:
            conn.native = previous
            conn.request("session/load", {**options, "sessionId": previous})
        else:
            connected = conn.request("session/new", options)
            conn.native = connected.get("sessionId")
            if not isinstance(conn.native, str) or not conn.native:
                raise RuntimeError("编码服务未返回会话编号。")
            _remember(mapping, project, conn.native)
        result = conn.request(
            "session/prompt",
            {"sessionId": conn.native, "prompt": [{"type": "text", "text": prompt}]},
            live=True,
        )
        if result.get("stopReason") not in ("end_turn", "cancelled"):
            raise RuntimeError("编码服务未正常完成本轮任务。")
        completed = True
        return result.get("stopReason") == "end_turn"
    except _Stopped:
        pass
    finally:
        conn.close(not completed)
