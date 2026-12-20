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
from .recovery import POLICIES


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
                raise ValueError(
                    f"HTTP {response.status} - {details.get('message', 'Request failed')}"
                )
            return json.load(response)
    finally:
        connection.close()


def _run_chat(argv):
    parser = argparse.ArgumentParser(
        prog="specharness run", description="Start a chat in the running local workspace."
    )
    parser.add_argument("prompt", help="Message to send.")
    parser.add_argument("--project", type=Path, help="Project folder this chat may access.")
    parser.add_argument(
        "--port", type=int, default=18765, help="Local workspace port (default 18765)."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--headless", action="store_true", help="Wait for the reply and print it in this terminal."
    )
    mode.add_argument(
        "--background",
        action="store_true",
        help="Submit the task and print its chat URL without opening a browser.",
    )
    parser.add_argument(
        "--checks",
        choices=("auto", "standard", "independent", "compare", "coverage", "adaptive"),
        help="Request acceptance checks for a project coding task.",
    )
    parser.add_argument(
        "--recovery",
        choices=POLICIES,
        default="F",
        help="Repair policy for independent checks. F keeps the current retries, G detects "
        "stalls, H adds diagnosis, I adds replanning and approved checkpoint restoration. "
        "J and K add independent pre-delivery checks to F and I respectively. "
        "L targets missing behaviors. M reuses sufficient low-risk evidence. "
        "adaptive selects verification depth from task risk, test evidence and --policy.",
    )
    parser.add_argument(
        "--policy",
        choices=("balanced", "cost", "quality"),
        help="Chat routing and adaptive verification preference (default balanced).",
    )
    parser.add_argument(
        "--use-memory",
        action="store_true",
        help="Include the project's saved notes in this coding turn.",
    )
    args = parser.parse_args(argv)
    if args.recovery != "F" and args.checks in (None, "standard"):
        parser.error("Non-default recovery requires independent checks, e.g. --checks auto.")
    if (args.checks or args.use_memory) and args.project is None:
        parser.error("--checks and --use-memory require --project.")
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    if not args.prompt.strip() or len(args.prompt) > 12000 or "\0" in args.prompt:
        parser.error("Enter a message between 1 and 12,000 characters.")
    payload = {}
    if args.policy:
        payload["policy"] = args.policy
    if args.project is not None:
        try:
            project = args.project.expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            parser.error("Cannot open the project folder. Check the path and permissions.")
        if not project.is_dir():
            parser.error("Choose a project folder.")
        payload["project"] = str(project)
    path = None
    try:
        chat = _local(args.port, "/api/chats", payload)
        cid = quote(chat["id"], safe="")
        path = f"/api/chats/{cid}"
        url = f"http://127.0.0.1:{args.port}/#chat/{cid}"
        message = {"text": args.prompt, "request_id": str(uuid4())}
        if args.checks:
            message.update(acceptance=True, acceptance_mode=args.checks)
            if args.recovery != "F":
                message["recovery_policy"] = args.recovery
        if args.use_memory:
            message["use_memory"] = True
        _local(args.port, path + "/messages", message)
        if not args.headless:
            print(url, flush=True)
            if not args.background:
                open_browser(url)
            return 0
        while True:
            chat = _local(args.port, path)
            events = chat["events"]
            if chat["status"] == "waiting":
                pending = next((e for e in reversed(events) if e.get("permission_id")), None)
                if pending:
                    if not sys.stdin.isatty():
                        print(f"Approval needed. Review the action at {url}", file=sys.stderr)
                        return 2
                    print(pending.get("text", "Project action requested"), file=sys.stderr)
                    question = "Allow this action? [y/N] "
                    if pending.get("scope_offer"):
                        question = (
                            "Allow once [y], rerun this check on changed project code "
                            "for this task [t], or deny [N]? "
                        )
                    answer = input(question).strip().lower()
                    permission = {"allow": answer in ("y", "yes", "是")}
                    if pending.get("scope_offer") and answer == "t":
                        permission = {"allow": True, "scope": "task"}
                    _local(
                        args.port,
                        path + "/permissions/" + quote(pending["permission_id"], safe=""),
                        permission,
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
                print("The chat ended without a reply.", file=sys.stderr)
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
        print(
            f"Chat failed. Check that the SpecHarness workspace is running. {exc}", file=sys.stderr
        )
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
