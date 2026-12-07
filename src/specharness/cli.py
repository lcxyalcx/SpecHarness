"""Command-line entry point shared by the wheel and Windows application."""

import argparse
import http.client
import json
import sys
import time
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from . import __version__
from .processes import open_browser


def _local(port, path, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(
            "GET" if body is None else "POST",
            path,
            body=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        with connection.getresponse() as response:
            if response.status >= 400:
                details = json.loads(response.read(16000)).get("error", {})
                raise ValueError(f"HTTP {response.status} · {details.get('message', '请求失败')}")
            return json.load(response)
    finally:
        connection.close()


def _run_chat(argv):
    parser = argparse.ArgumentParser(prog="specharness run", description="在本机工作台创建对话。")
    parser.add_argument("prompt", help="要发送的消息")
    parser.add_argument("--project", type=Path, help="允许本次对话访问的项目目录")
    parser.add_argument("--port", type=int, default=18765, help="已启动的本机工作台端口")
    parser.add_argument("--headless", action="store_true", help="在当前终端等待并输出回复")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("端口须介于 1 和 65535 之间。")
    if not args.prompt.strip() or len(args.prompt) > 12000 or "\0" in args.prompt:
        parser.error("请输入 1 至 12000 字符的消息。")
    payload = {}
    if args.project is not None:
        try:
            project = args.project.expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            parser.error("无法读取项目目录，请检查路径和访问权限。")
        if not project.is_dir():
            parser.error("项目目录不存在。")
        payload["project"] = str(project)
    path = None
    try:
        chat = _local(args.port, "/api/chats", payload)
        cid = quote(chat["id"], safe="")
        path = f"/api/chats/{cid}"
        url = f"http://127.0.0.1:{args.port}/#chat/{cid}"
        _local(args.port, path + "/messages", {"text": args.prompt, "request_id": str(uuid4())})
        if not args.headless:
            print(url, flush=True)
            open_browser(url)
            return 0
        while True:
            chat = _local(args.port, path)
            events = chat["events"]
            if chat["status"] == "waiting":
                pending = next((e for e in reversed(events) if e.get("permission_id")), None)
                if pending:
                    if not sys.stdin.isatty():
                        print(f"操作等待确认，请打开 {url}", file=sys.stderr)
                        return 2
                    print(pending.get("text", "请求项目操作"), file=sys.stderr)
                    answer = input("允许本次操作？ [y/N] ").strip().lower()
                    _local(
                        args.port,
                        path + "/permissions/" + quote(pending["permission_id"], safe=""),
                        {"allow": answer in ("y", "yes", "是")},
                    )
            if chat["status"] == "idle":
                last = next(
                    (e for e in reversed(events) if e["kind"] in ("assistant", "error", "status")),
                    None,
                )
                if last:
                    failed = last["kind"] != "assistant"
                    print(last["text"], file=sys.stderr if failed else sys.stdout, flush=True)
                    return int(failed)
                print("对话已结束，未收到回复。", file=sys.stderr)
                return 1
            time.sleep(0.35)
    except KeyboardInterrupt:
        if path:
            try:
                _local(args.port, path + "/stop", {})
            except (OSError, ValueError, http.client.HTTPException):
                pass
        return 130
    except (OSError, ValueError, KeyError, http.client.HTTPException) as exc:
        print(f"无法完成对话，请确认 SpecHarness 工作台已启动。{exc}", file=sys.stderr)
        return 1


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ["--version"]:
        print(f"SpecHarness {__version__}")
        return 0
    if args[:1] == ["run"]:
        return _run_chat(args[1:])

    from .app import main as application

    return application(args or ["--open-browser"])
