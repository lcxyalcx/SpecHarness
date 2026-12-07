"""Start the installed OpenCode runtime with a process-scoped SpecHarness provider."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

from .processes import external_environment


def executable():
    directories = [Path(entry) for entry in os.get_exec_path() if Path(entry).is_absolute()]
    if os.name != "nt":
        return shutil.which("opencode", path=os.pathsep.join(map(str, directories)))
    # npm's cmd shim reparses arbitrary prompts in a shell. Start its native binary directly.
    for directory in directories:
        for name in ("opencode.exe", "node_modules/@opencode/cli/bin/opencode.exe"):
            native = directory / name
            if native.is_file():
                return str(native)
    return None


def availability():
    return {"available": executable() is not None, "desktop_launch": os.name == "nt"}


def launch_spec(project, prompt, port, config, *, headless=False):
    if not isinstance(project, str) or not Path(project).is_absolute():
        raise ValueError("请输入项目的绝对路径。")
    directory = Path(project)
    if not directory.is_dir():
        raise ValueError("项目目录不存在。")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 12000 or "\0" in prompt:
        raise ValueError("请输入 1 至 12000 字符的任务。")
    binary = executable()
    if not binary:
        raise FileNotFoundError(
            "未找到 OpenCode。安装 OpenCode v2 并将其加入 PATH 后重新启动 SpecHarness。"
        )
    session_id = "ses_" + uuid4().hex
    provider = {
        "package": "@opencode/ai/providers/openai-compatible",
        "settings": {"baseURL": f"http://127.0.0.1:{port}/v1", "apiKey": "local"},
        "models": {"agent": {"modelID": "specharness"}},
    }
    env = external_environment()
    for role in ("weak", "strong"):
        # Only the gateway needs upstream credentials.
        env.pop(config[role]["key_env"], None)
    try:
        overlay = json.loads(env.get("OPENCODE_CONFIG_CONTENT") or "{}")
        if not isinstance(overlay, dict) or not isinstance(overlay.get("providers", {}), dict):
            raise ValueError
    except ValueError:
        raise ValueError("已有的 OPENCODE_CONFIG_CONTENT 需要是有效的 JSON 配置对象。") from None
    overlay.setdefault("providers", {})["specharness"] = provider
    overlay["model"] = "specharness/agent"
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(overlay, ensure_ascii=False)
    args = [binary]
    if headless:
        args.extend(
            [
                "run",
                "--standalone",
                "--model",
                "specharness/agent",
                "--session",
                session_id,
                "--",
                prompt,
            ]
        )
    else:
        args.extend(["--standalone", "--session", session_id, "--prompt", prompt])
    return session_id, args, directory, env


def launch_desktop(project, prompt, port, config):
    if os.name != "nt":
        raise OSError("当前平台请在本地终端运行 specharness run。")
    session_id, args, cwd, env = launch_spec(project, prompt, port, config)
    subprocess.Popen(args, cwd=cwd, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
    return session_id


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="specharness run", description="在项目中启动 OpenCode 编码任务"
    )
    parser.add_argument("prompt", help="交给 OpenCode 的任务")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="项目目录，默认当前目录")
    parser.add_argument("--port", type=int, default=18765, help="运行中的 SpecHarness 网关端口")
    parser.add_argument(
        "--headless", action="store_true", help="使用 OpenCode run 并在当前终端输出结果"
    )
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("端口必须为 1 至 65535。")
    base = f"http://127.0.0.1:{args.port}"
    try:
        client = build_opener(ProxyHandler({}))
        with client.open(base + "/api/config", timeout=3) as result:
            config = json.load(result)
    except (OSError, URLError, ValueError):
        parser.exit(1, f"无法连接 SpecHarness 网关 {base}。请先启动工作台。\n")
    try:
        sid, command, cwd, env = launch_spec(
            str(args.project.resolve()), args.prompt, args.port, config, headless=args.headless
        )
        print(f"SpecHarness · {sid} · {base}/", flush=True)
        return subprocess.run(command, cwd=cwd, env=env).returncode
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
