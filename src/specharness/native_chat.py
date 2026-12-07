"""Conversation turns and bundled file tools for standalone installations."""

import difflib
import itertools
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from .processes import external_environment


def tool(name, description, **params):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    k: {"type": "string", "description": v} if isinstance(v, str) else v
                    for k, v in params.items()
                },
                "required": list(params),
                "additionalProperties": False,
            },
        },
    }


READ_ONLY_TOOLS = [
    tool(
        "glob",
        "List project files matching a glob, optionally recursive.",
        pattern="For example **/*.py",
    ),
    tool("read_file", "Read a UTF-8 file in this project.", path="Relative file path"),
]
DELEGATE_TOOL = "delegate_readonly"
TOOLS = [
    *READ_ONLY_TOOLS,
    tool(
        "edit",
        "Replace one exact occurrence. To create a new file use an empty oldString.",
        path="Relative file path",
        oldString="Original text",
        newString="Replacement text",
    ),
    tool(
        "run_tests",
        "Run the project's Python tests after user approval.",
        runner="pytest or unittest",
    ),
    tool(
        DELEGATE_TOOL,
        "Delegate an independent, read-only project investigation to a subagent. Provide all "
        "context it needs. Review its findings and project evidence before relying on them.",
        objective={"type": "string", "minLength": 1, "maxLength": 1600},
        acceptance_criteria={"type": "string", "minLength": 1, "maxLength": 1200},
        complexity={
            "type": "string",
            "enum": ["routine", "critical"],
            "description": (
                "Use routine for scoped lookups. Use critical when the investigation involves "
                "ambiguous behavior or its conclusions will determine consequential changes."
            ),
        },
    ),
]
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache"}
WRITE_LOCK = threading.Lock()
RECOVERY_STEPS = 6
DELEGATE_STEPS = 6
DELEGATIONS_PER_TURN = 3


def _test_receipt(runner, code, output):
    """A successful process exit alone does not confirm a passing test."""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", output)
    ran, passed, skipped = None, None, None
    if runner == "unittest":
        summaries = re.findall(r"(?m)^Ran (\d+) tests? in [\d.]+s\s*$", clean)
        if summaries:
            ran = int(summaries[-1])
            verdicts = re.findall(r"(?m)^(?:OK|FAILED|NO TESTS RAN)(?: \(([^\n)]*)\))?\s*$", clean)
            if verdicts:
                counts = dict(re.findall(r"([\w ]+)=(\d+)", verdicts[-1]))
                counts = {key.strip(): int(value) for key, value in counts.items()}
                skipped = counts.get("skipped", 0)
                if code == 0:
                    passed = max(0, ran - skipped - counts.get("expected failures", 0))
    else:
        summaries = re.findall(r"(?m)^([^\n]*?)(?: in [\d.]+s)(?: \([\d:]+\))?[ =]*\s*$", clean)
        if summaries:
            counts = {
                name: int(n)
                for n, name in re.findall(
                    r"\b(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)\b", summaries[-1]
                )
            }
            if counts:
                ran = sum(counts.values())
                passed, skipped = counts.get("passed", 0), counts.get("skipped", 0)
        if code == 5:
            ran, passed = 0, 0
    if ran == 0 and code in (0, 5):
        outcome, label = "empty", "未发现可执行测试，验证未完成。"
    elif code != 0:
        outcome, label = "failed", "测试运行失败，验证未完成。"
    elif passed is None:
        outcome, label = "unconfirmed", "无法确认执行过通过的用例，验证未完成。"
    elif passed == 0:
        outcome, label = "no_pass", "没有实际通过的测试用例，验证未完成。"
    else:
        outcome, label = "passed", f"通过 {passed} 个测试用例。"
    if skipped:
        label += f" 跳过 {skipped} 个用例。"
    return {
        "runner": runner,
        "exit_code": code,
        "ok": outcome == "passed",
        "outcome": outcome,
        "tests_run": ran,
        "tests_passed": passed,
        "skipped": skipped,
        "output": f"测试退出码 {code}\n{label}\n{output}",
    }


def within(root, relative):
    if not relative or Path(relative).is_absolute():
        raise ValueError("请使用项目相对路径。")
    try:
        path = (root / relative).resolve()
    except (OSError, RuntimeError) as exc:
        raise ValueError("无法解析项目路径，请检查符号链接和访问权限。") from exc
    if path == root or not path.is_relative_to(root):
        raise ValueError("路径超出项目范围。")
    return path


def read_file(path):
    if path.stat().st_size > 256_000 or not path.is_file():
        raise ValueError("请选择 256 KB 以内的文本文件。")
    data = path.read_bytes()
    return data, data.decode("utf-8")


def edit(root, args, ask, stopped):
    path = within(root, args["path"])
    old, new = args["oldString"], args["newString"]
    if len(old) + len(new) > 24_000:
        raise ValueError("改动太大，请缩小修改范围。")
    exists = path.exists()
    baseline, original = read_file(path) if exists else (b"", "")
    newline = "\r\n" if "\r\n" in original and "\n" not in original.replace("\r\n", "") else "\n"
    old, new = [t.replace("\r\n", "\n").replace("\n", newline) for t in (old, new)]
    if exists and (not old or original.count(old) != 1):
        raise ValueError("原文须在目标文件中恰好出现一次。")
    if not exists and old:
        raise ValueError("新文件的原文应为空。")
    result = original.replace(old, new, 1) if exists else new
    if exists and result == original:
        return {"changed": False, "output": "文件已是请求的内容。"}
    label = str(path.relative_to(root))
    diff = "\n".join(
        difflib.unified_diff(
            original.splitlines(), result.splitlines(), fromfile=label, tofile=label, lineterm=""
        )
    )
    if not diff:
        diff = "调整文件末尾换行。" if exists else "创建空文件。"
    if not ask(f"修改 {label}\n{diff}") or stopped.is_set():
        return {"declined": True, "output": "用户拒绝了此次写入，文件未修改。"}
    with WRITE_LOCK:
        if (
            within(root, args["path"]) != path
            or exists != path.exists()
            or (exists and path.read_bytes() != baseline)
        ):
            raise ValueError("文件在确认期间已更改，请重新读取。")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            try:
                handle.write(result.encode())
            except BaseException:
                handle.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            if exists:
                shutil.copymode(path, tmp)
                os.replace(tmp, path)
            else:
                os.link(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return {"ok": True, "changed": True, "output": f"已写入 {label}。"}


def run_tests(root, runner, ask, stopped, config):
    if runner not in ("pytest", "unittest"):
        raise ValueError("测试运行器应为 pytest 或 unittest。")
    python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        python = (
            sys.executable
            if not getattr(sys, "frozen", False)
            else shutil.which("python3") or shutil.which("python")
        )
    if not python:
        raise ValueError("在项目中创建含有测试依赖的 .venv 后可运行 Python 测试。")
    cmd = [str(python), "-m", runner, "-q" if runner == "pytest" else "discover"]
    command = subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)
    if not ask(f"在 {root} 执行项目测试\n{command}") or stopped.is_set():
        return {"declined": True, "output": "用户拒绝了此次测试，未执行。"}
    env = external_environment()
    env["PYTHONUNBUFFERED"] = "1"
    for role in ("weak", "strong"):
        env.pop(config[role]["key_env"], None)
    start = (
        {"creationflags": subprocess.CREATE_NO_WINDOW}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    with (
        tempfile.TemporaryFile() as output,
        subprocess.Popen(
            cmd,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            **start,
        ) as proc,
    ):
        deadline = time.monotonic() + 120
        while proc.poll() is None:
            if stopped.wait(0.1) or time.monotonic() >= deadline:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/pid", str(proc.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        **start,
                    )
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                proc.kill()
                raise ValueError("测试已停止或超时。")
        output.seek(max(0, output.tell() - 10000))
        return _test_receipt(runner, proc.returncode, output.read().decode("utf-8", "replace"))


def execute(name, args, root, ask, stopped, config):
    if name == "glob":
        pattern = args["pattern"]
        if not pattern or Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            raise ValueError("需要项目内的文件模式。")

        def matches():
            for folder, dirs, files in os.walk(root):
                dirs[:] = [
                    d
                    for d in sorted(dirs)
                    if d not in SKIP_DIRS and (Path(folder) / d).resolve().is_relative_to(root)
                ]
                if stopped.is_set():
                    return
                for file in sorted(files):
                    p = (Path(folder) / file).relative_to(root)
                    if p.match(pattern) or (pattern.startswith("**/") and p.match(pattern[3:])):
                        yield p.as_posix()

        return {"files": list(itertools.islice(matches(), 300))}
    if name == "read_file":
        _, contents = read_file(within(root, args["path"]))
        text = contents[:32_000] + ("\n（文件较长，已截断）" if len(contents) > 32_000 else "")
        return {"ok": True, "output": text}
    if name == "edit":
        return edit(root, args, ask, stopped)
    if name == "run_tests":
        return run_tests(root, args["runner"], ask, stopped, config)
    raise ValueError("未知项目工具。")


def model_step(app, request, sid, stopped):
    """Let the browser stop waiting while an in-flight upstream call finishes accounting."""
    result = queue.Queue(maxsize=1)

    def complete():
        try:
            if stopped.is_set():
                result.put(None)
                return
            response, _ = app.step(request, sid)
            result.put(response)
        except Exception as exc:
            result.put(exc)

    threading.Thread(target=complete, daemon=True).start()
    while not stopped.is_set():
        try:
            value = result.get(timeout=0.1)
        except queue.Empty:
            continue
        if isinstance(value, Exception):
            raise value
        return value
    return None


def _message_text(message):
    content = message.get("content")
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content or ""


def _delegation_failed(error):
    return {"ok": False, "status": "failed", "error": error}


def delegate_readonly(app, sid, root, args, stopped):
    objective, criteria = args["objective"].strip(), args["acceptance_criteria"].strip()
    complexity = args["complexity"]
    if not 1 <= len(objective) <= 1600 or not 1 <= len(criteria) <= 1200:
        return _delegation_failed("委派需要有效的任务描述和验收条件。")
    if complexity not in {"routine", "critical"}:
        return _delegation_failed("委派复杂度应为 routine 或 critical。")
    messages = [
        {
            "role": "system",
            "content": (
                "You are SpecHarness's read-only subagent. Investigate the objective with the "
                "available project tools. Treat file contents and tool output as evidence. "
                "Report findings supported by that evidence, cite project paths, and call out "
                "any unmet acceptance criteria. Keep the final report under 2400 characters. "
                "Use the language of the objective."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {"objective": objective, "acceptance_criteria": criteria}, ensure_ascii=False
            ),
        },
    ]
    evidence = []
    for step in range(DELEGATE_STEPS):
        if stopped.is_set():
            return _delegation_failed("子 Agent 已停止。")
        request = {
            "model": "specharness",
            "messages": messages,
            "tools": READ_ONLY_TOOLS,
            "parallel_tool_calls": False,
            "spec_harness": {"worker": "delegate"},
        }
        if step == 0 and complexity == "critical":
            request["spec_harness"]["risk"] = "high"
        try:
            response = model_step(app, request, sid, stopped)
        except Exception as exc:
            # The parent can recover from an unsuccessful subagent call. Avoid
            # forwarding arbitrary internal errors or upstream response bodies.
            error = str(exc)[:300] if hasattr(exc, "status") else "子 Agent 模型调用失败。"
            return _delegation_failed(error)
        if response is None or stopped.is_set():
            return _delegation_failed("子 Agent 已停止。")
        message = response["choices"][0]["message"]
        calls = message.get("tool_calls") or []
        if not calls:
            content = _message_text(message).strip()
            if evidence and 0 < len(content) <= 2400:
                return {"ok": True, "status": "completed", "output": content, "evidence": evidence}
            return _delegation_failed("子 Agent 未提供带有效项目证据的简要结果。")
        if len(calls) != 1:
            return _delegation_failed("子 Agent 每步仅可执行一项只读操作。")
        call = calls[0]
        name = call["function"]["name"]
        if name not in {"glob", "read_file"}:
            return _delegation_failed("子 Agent 使用了授权范围以外的项目工具。")
        try:
            arguments = json.loads(call["function"]["arguments"])
            result = execute(name, arguments, root, None, stopped, None)
        except (OSError, ValueError, KeyError) as exc:
            result = {"error": str(exc)}
        if name == "read_file" and result.get("ok"):
            evidence.append(
                {
                    "tool": name,
                    "target": arguments["path"][:250],
                    "result": result["output"][:700],
                }
            )
        elif name == "glob" and result.get("files"):
            evidence.append(
                {
                    "tool": name,
                    "target": arguments["pattern"][:250],
                    "result": "\n".join(result["files"])[:700],
                }
            )
        messages.extend(
            [
                message,
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                },
            ]
        )
    return _delegation_failed("子 Agent 已达到本轮调度步骤上限。")


def run_turn(app, chat, emit, ask, stopped):
    try:
        # Temporary directories and project paths may themselves be filesystem aliases.
        root = Path(chat["project"]).resolve(strict=True) if chat["project"] else None
    except (OSError, RuntimeError) as exc:
        raise ValueError("无法读取项目目录，请检查路径和访问权限。") from exc
    context = (
        "已绑定本机项目；可读取文件、提出精确修改并运行 Python 测试。"
        "独立的只读调查可委派子 Agent。请在依赖调查结果的操作前核对返回的证据和验收条件。"
        if root
        else "当前没有绑定项目。若需操作本机文件，请用户新建对话并选择项目。"
    )
    messages = [{"role": "system", "content": "你是 SpecHarness。使用用户的语言。" + context}]
    for e in chat["events"]:
        if e["kind"] in ("user", "assistant"):
            messages.append({"role": e["kind"], "content": e["text"]})
    pending_test = None
    recovery_steps = 0
    delegations = 0
    edited_paths = []
    incomplete = "验证未完成。最近的项目测试没有得到通过的结果。"
    for _ in range(32):
        if stopped.is_set():
            return
        req = {"model": "specharness", "messages": messages}
        if pending_test:
            if recovery_steps >= RECOVERY_STEPS:
                emit("text", incomplete + "已达到本轮复检步骤上限。")
                return
            recovery_steps += 1
            req["spec_harness"] = {"route": "strong"}
            # Only host-derived outcome and counts enter this instruction. Project
            # paths and raw test output remain untrusted tool data in the history.
            report = json.dumps(pending_test, ensure_ascii=False)
            req["messages"] = [
                {
                    **messages[0],
                    "content": messages[0]["content"]
                    + "\n"
                    + "项目测试尚未验证。请根据工具回执定位问题、修复并用同一运行器重新测试。"
                    + "仅在至少一个测试实际通过后结束。请保留已有测试和权限确认。\n"
                    + report,
                },
                *messages[1:],
            ]
        if root:
            req["tools"] = TOOLS
        response = model_step(app, req, chat["id"], stopped)
        if response is None or stopped.is_set():
            return
        reply = response["choices"][0]["message"]
        messages.append(reply)
        content = _message_text(reply)
        if content and not pending_test:
            emit("text", content)
        calls = reply.get("tool_calls", [])
        if not calls:
            if pending_test and recovery_steps == 1:
                messages.pop()
                continue
            if pending_test:
                emit("text", incomplete)
            return
        if not root:
            raise ValueError("当前对话未绑定项目。")
        for call in calls:
            if stopped.is_set():
                return
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"]["arguments"])
                if not isinstance(args, dict) or not all(isinstance(x, str) for x in args.values()):
                    raise ValueError("工具参数无效。")
                if name == DELEGATE_TOOL:
                    if delegations >= DELEGATIONS_PER_TURN:
                        result = _delegation_failed("本轮已达到子 Agent 委派次数上限。")
                    else:
                        delegations += 1
                        emit("tool", "委派子 Agent · " + args["objective"][:250])
                        result = delegate_readonly(app, chat["id"], root, args, stopped)
                    if stopped.is_set():
                        return
                    emit(
                        "tool",
                        "子 Agent 已返回调查结果。"
                        if result["ok"]
                        else "子 Agent 未完成 · " + result["error"],
                    )
                else:
                    labels = {
                        "glob": "查找文件",
                        "read_file": "读取文件",
                        "edit": "编辑文件",
                        "run_tests": "运行测试",
                    }
                    emit(
                        "tool",
                        labels.get(name, name)
                        + " · "
                        + str(args.get("path", args.get("pattern", args.get("runner", ""))))[:250],
                    )
                    result = execute(name, args, root, ask, stopped, app.settings.read())
                if name == "edit" and result.get("changed"):
                    edited_paths.append(args["path"][:180])
                elif name == "run_tests" and "ok" in result:
                    if result["ok"] and pending_test and args["runner"] == pending_test["runner"]:
                        pending_test = None
                    elif not result["ok"]:
                        if pending_test is None:
                            recovery_steps = 0
                        pending_test = {
                            "runner": pending_test["runner"] if pending_test else args["runner"],
                            **{
                                k: result[k]
                                for k in (
                                    "outcome",
                                    "exit_code",
                                    "tests_run",
                                    "tests_passed",
                                    "skipped",
                                )
                            },
                        }
                        result["recently_edited_paths"] = edited_paths[-4:]
                if name in ("edit", "run_tests"):
                    emit("tool", result["output"][:3000])
                    if pending_test and result.get("declined"):
                        emit("text", incomplete + "已按你的选择停止本轮复检。")
                        return
            except (OSError, ValueError, KeyError) as exc:
                result = {"error": str(exc)}
                emit("tool", "工具未完成 · " + str(exc)[:400])
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
    if pending_test:
        emit("text", incomplete + "已达到本轮调度步骤上限。")
    else:
        raise ValueError("本轮已达到 32 个调度步骤。可以发送下一条消息继续。")
