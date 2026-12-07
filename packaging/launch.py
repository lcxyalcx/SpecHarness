"""Entry point shared by the frozen desktop and terminal executables."""

import http.client
import json
import os
import re
import socket
import sys
import unittest

from specharness import __version__
from specharness.cli import main
from specharness.processes import open_browser


def existing_console(port):
    """Detect a matching dashboard without following redirects from an occupied port."""
    with socket.socket() as probe:
        if os.name == "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(("127.0.0.1", port))
            return "free"
        except OSError:
            pass
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.connect()
        payloads = []
        for path in ("/healthz", "/v1/models", "/api/setup", "/api/chats"):
            connection.request("GET", path)
            with connection.getresponse() as response:
                if response.status != 200:
                    return "occupied"
                if path == "/healthz":
                    product = response.getheader("Server", "").split(" ", 1)[0]
                    if (
                        product != f"SpecHarness/{__version__}"
                        or json.loads(response.read(4096)).get("status") != "ok"
                    ):
                        return "occupied"
                    continue
                if path == "/api/chats":
                    # Only the collection shape is needed; history can exceed the config size.
                    payloads.append(bool(re.match(rb'\s*\{\s*"chats"\s*:\s*\[', response.read(64))))
                else:
                    payloads.append(json.loads(response.read(1024 * 1024)))
        models, setup, chats = payloads
        if (
            any(item.get("id") == "specharness" for item in models["data"])
            and {"weak", "strong"} <= setup["config"].keys()
            and {"weak", "strong"} <= setup["credentials"].keys()
            and chats
        ):
            return "current"
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
        pass
    finally:
        connection.close()
    return "occupied"


def occupied_notice():
    if os.name != "nt":
        print(
            "本机 18765 端口已被占用。可关闭占用它的服务，或另选端口和数据目录。\n"
            "./SpecHarness --port 18766 --data-dir ~/.specharness-preview --open-browser",
            file=sys.stderr,
            flush=True,
        )
        return
    message = (
        "本机 18765 端口已由旧版 SpecHarness 或其他服务使用。\n\n"
        "如要沿用原来的配置和运行记录，请关闭占用该端口的服务，再双击 SpecHarness.exe。\n\n"
        "也可以在终端指定其他端口和独立数据目录，例如\n"
        "SpecHarness.exe --port 18766 --data-dir .\\specharness-preview --open-browser"
    )
    print(message, file=sys.stderr, flush=True)
    import ctypes

    ctypes.windll.user32.MessageBoxW(None, message, "SpecHarness · 端口正在使用", 0x30)


def launch():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--run-demo-tests":
        suite = unittest.TestLoader().discover(args[1], pattern="test_math.py")
        return 0 if unittest.TextTestRunner().run(suite).wasSuccessful() else 1
    if not args:
        state = existing_console(18765)
        if state == "current":
            open_browser("http://127.0.0.1:18765/")
            return 0
        if state == "occupied":
            occupied_notice()
            return 1
        args = ["--open-browser"]
    return main(args)


if __name__ == "__main__":
    raise SystemExit(launch())
