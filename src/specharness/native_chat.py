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
from contextlib import nullcontext
from contextvars import ContextVar
from pathlib import Path

from .processes import external_environment
from .test_receipts import case_command, read_cases
from .verification import Verification


def tool(name, description, *, optional=(), **params):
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
                "required": [key for key in params if key not in optional],
                "additionalProperties": False,
            },
        },
    }


READ_PAGE_CHARS = 32_000
READ_ONLY_TOOLS = [
    tool(
        "glob",
        "List project files matching a glob, optionally recursive.",
        pattern="For example **/*.py",
    ),
    tool(
        "read_file",
        "Read a UTF-8 project file. If next_offset is present, continue at that offset.",
        path="Relative file path",
        optional=("offset",),
        offset={
            "type": "integer",
            "minimum": 0,
            "description": "Zero-based character index, defaults to 0.",
        },
    ),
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
        runner={"type": "string", "enum": ["pytest", "unittest"]},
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
# Bound only while a coding tool is executing. Never share rollback state across chats.
EDIT_OBSERVER = ContextVar("specharness_edit_observer", default=None)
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
    return _test_outcome(runner, code, output, ran, passed, skipped)


def _test_outcome(runner, code, output, ran, passed, skipped, *, failures=False):
    if ran == 0 and code in (0, 5):
        outcome, label = "empty", "未发现可执行测试，验证未完成。"
    elif code != 0 or failures:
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
    outcome = _write_text(root, args["path"], path, exists, baseline, result, ask, stopped)
    observer = EDIT_OBSERVER.get()
    if observer and outcome.get("changed"):
        observer(path, baseline if exists else None, result.encode())
    return outcome


def _write_text(root, relative, path, exists, baseline, result, ask, stopped, *, restore=False):
    original = baseline.decode("utf-8")
    label = str(path.relative_to(root))
    diff = "\n".join(
        difflib.unified_diff(
            original.splitlines(), result.splitlines(), fromfile=label, tofile=label, lineterm=""
        )
    )
    if not diff:
        diff = "调整文件末尾换行。" if exists else "创建空文件。"
    action = "恢复检查点" if restore else "修改"
    if not ask(f"{action} {label}\n{diff}") or stopped.is_set():
        return {"declined": True, "output": "用户拒绝了此次写入，文件未修改。"}
    with WRITE_LOCK:
        if (
            stopped.is_set()
            or within(root, relative) != path
            or exists != path.exists()
            or (exists and path.read_bytes() != baseline)
            or (restore and (path.is_symlink() or path.stat().st_nlink != 1))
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


def run_tests(
    root,
    runner,
    ask,
    stopped,
    config,
    *,
    collect_cases=False,
    independent=None,
    baseline=False,
    challenge=False,
):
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
    with tempfile.TemporaryDirectory(prefix="specharness-pyc-") as cache:
        prompt = f"在 {root} 执行项目测试\n"
        if independent is not None:
            if runner != "unittest" or not collect_cases or not independent.strip():
                raise ValueError("未能获取有效的独立验收回执。")
            test_path = Path(cache) / "test_specharness_delivery.py"
            cmd.extend(["-s", cache, "-p", test_path.name])
        if collect_cases:
            cmd, path = case_command(cmd, Path(cache))
            if independent is not None and challenge:
                prompt += "运行交付前独立反例。\n"
            elif independent is not None:
                prompt += "修改前运行独立验收用例。\n" if baseline else "修改后运行独立验收用例。\n"
            else:
                prompt += "运行全部测试并记录每个用例的结果，用于逐项验收。\n"
        command = subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)
        preview = prompt + command
        if independent is not None:
            preview += "\n\n" + independent
        if collect_cases:
            preview = Verification(
                preview, root=root, runner=runner, python=python, script=cmd[1], source=independent
            )
        if not ask(preview) or stopped.is_set():
            result = {"declined": True, "output": "用户拒绝了此次测试，未执行。"}
            if collect_cases:
                result["cases"] = []
            return result
        if collect_cases and preview.identity() != preview.key:
            raise ValueError("测试范围已变化，请重新确认。")
        if independent is not None:
            # The coder never receives a writable copy of the verifier. Materialize exactly
            # the reviewed source outside the checkout for this single approved run.
            with test_path.open("x", encoding="utf-8", newline="\n") as file:
                file.write(independent)
        code, output = _run_test_process(root, cmd, stopped, config, cache)
        if not collect_cases:
            return _test_receipt(runner, code, output)
        cases = read_cases(path)
        if cases is None:
            return {**_test_outcome(runner, code, output, None, None, None), "cases": []}
        if code not in (0, 1):
            cases = [case for case in cases if case["status"] != "passed"]
        states = [case["status"] for case in cases]
        result = _test_outcome(
            runner,
            code,
            output,
            len(states),
            states.count("passed"),
            states.count("skipped"),
            failures="failed" in states or "error" in states,
        )
        return {**result, "cases": cases}


def _run_test_process(root, cmd, stopped, config, cache):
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
        # Disabling writes alone still permits stale reads after a same-second, same-size edit.
        tempfile.TemporaryFile() as output,
        subprocess.Popen(
            cmd,
            cwd=root,
            env={**env, "PYTHONPYCACHEPREFIX": cache, "PYTHONDONTWRITEBYTECODE": "1"},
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
        return proc.returncode, output.read().decode("utf-8", "replace")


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
        offset = args.get("offset", 0)
        if type(offset) is not int or offset < 0 or (offset and offset >= len(contents)):
            raise ValueError("读取偏移量应为文件范围内的非负整数字符位置。")
        end = offset + READ_PAGE_CHARS
        page = {"ok": True, "output": contents[offset:end]}
        if offset:
            page["offset"] = offset
        if end < len(contents):
            page["next_offset"] = end
        return page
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
            # Register before checking stop so an idle chat cannot miss a late request.
            # Standalone lab trials have no chat history.
            chats = getattr(app, "chats", None)
            with chats.track_step(sid) if chats is not None else nullcontext():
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
                "any unmet acceptance criteria. Only the first 700 characters of each read "
                "are forwarded. Re-read at an offset near relevant text if needed. "
                "Keep the final report under 2400 characters. "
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
    for step in range(DELEGATE_STEPS + 1):
        summary_only = step == DELEGATE_STEPS
        if stopped.is_set():
            return _delegation_failed("子 Agent 已停止。")
        request = {
            "model": "specharness",
            "messages": messages,
            "spec_harness": {"worker": "delegate"},
        }
        if summary_only:
            # Keep the same history and routing. Only the final summary has no tools.
            request["messages"] = [
                {
                    "role": "system",
                    "content": messages[0]["content"]
                    + (
                        "\nInvestigation is over. Do not call tools. Summarize only the evidence "
                        "collected, cite its paths, and state any unmet acceptance criteria."
                    ),
                },
                *messages[1:],
            ]
        else:
            request.update(tools=READ_ONLY_TOOLS, parallel_tool_calls=False)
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
        if summary_only:
            return _delegation_failed("子 Agent 在总结阶段不能继续调用工具。")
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
        previous_count = len(evidence)
        if name == "read_file" and result.get("ok") and result["output"][:700].strip():
            evidence.append(
                {
                    "tool": name,
                    "target": arguments["path"],
                    "result": result["output"][:700],
                    **({"offset": result["offset"]} if "offset" in result else {}),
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
        if step == DELEGATE_STEPS - 1 and (
            len(evidence) == previous_count or not any(e["tool"] == "read_file" for e in evidence)
        ):
            break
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


def run_turn(app, chat, emit, ask, stopped, *, incomplete_kind="text"):
    accepting = "acceptance_attempt" in chat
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
    if accepting:
        context += "验收测试由工作台在你完成修改后执行，请勿自行运行或预判测试结果。"
    messages = [{"role": "system", "content": "你是 SpecHarness。使用用户的语言。" + context}]
    for e in chat["events"]:
        if e["kind"] in ("user", "assistant") and not e.get("cancelled"):
            messages.append({"role": e["kind"], "content": e["text"]})
    pending_tests = {}
    verified_runners = set()
    last_failed_runner = None
    recovery_steps = 0
    delegations = 0
    edited_paths = []
    incomplete = "验证未完成。当前项目仍有测试未确认通过。"
    for step in range(32):
        if stopped.is_set():
            return
        req = {"model": "specharness", "messages": messages}
        if (
            chat.get("acceptance_attempt")
            and step == 0
            and (chat.get("recovery") or {}).get("route") != "auto"
        ):
            req["spec_harness"] = {"risk": "high"}
        if pending_tests:
            if recovery_steps >= RECOVERY_STEPS:
                emit(incomplete_kind, incomplete + "已达到本轮复检步骤上限。")
                return
            recovery_steps += 1
            # Host-driven recovery is still adaptive. Explicit model baselines take precedence.
            req["spec_harness"] = {"risk": "high"}
            # Only host-derived outcome and counts enter this instruction. Project
            # paths and raw test output remain untrusted tool data in the history.
            report = json.dumps(list(pending_tests.values()), ensure_ascii=False)
            req["messages"] = [
                {
                    **messages[0],
                    "content": messages[0]["content"]
                    + "\n"
                    + "项目测试尚未验证。请根据工具回执定位问题、修复并用同一运行器重新测试。"
                    + "每个待验证的运行器都须在最后一次修改后至少通过一个用例。"
                    + "连续失败时请先定位或修复原因，避免原样重复执行。"
                    + "请保留已有测试和权限确认。\n"
                    + report,
                },
                *messages[1:],
            ]
        if root:
            req["tools"] = (
                [tool for tool in TOOLS if tool["function"]["name"] != "run_tests"]
                if accepting
                else TOOLS
            )
        response = model_step(app, req, chat["id"], stopped)
        if response is None or stopped.is_set():
            return
        reply = response["choices"][0]["message"]
        messages.append(reply)
        content = _message_text(reply)
        calls = reply.get("tool_calls", [])
        # A preamble attached to a proposed test cannot report its outcome yet.
        testing = any(call["function"]["name"] == "run_tests" for call in calls or ())
        if content and not pending_tests and not testing and not (accepting and calls):
            emit("text", content)
        if not calls:
            if pending_tests and recovery_steps == 1:
                messages.pop()
                continue
            if pending_tests:
                emit(incomplete_kind, incomplete)
            return
        if not root:
            raise ValueError("当前对话未绑定项目。")
        for call in calls:
            if stopped.is_set():
                return
            name = call["function"]["name"]
            if accepting and name == "run_tests":
                raise ValueError("本轮验收测试由工作台执行。")
            previous_failure, last_failed_runner = last_failed_runner, None
            try:
                args = json.loads(call["function"]["arguments"])
                if not isinstance(args, dict) or not all(
                    isinstance(value, str) or (name == "read_file" and key == "offset")
                    for key, value in args.items()
                ):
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
                    config = app.settings.read()
                    if (
                        name == "run_tests"
                        and previous_failure == args["runner"]
                        and pending_tests[previous_failure]["consecutive_failures"]
                        >= max(2, config["escalate_after"])
                    ):
                        emit(incomplete_kind, incomplete + "已停止连续重复的失败测试。")
                        return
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
                    result = execute(name, args, root, ask, stopped, config)
                if name == "edit" and result.get("changed"):
                    edited_paths.append(args["path"][:180])
                    # A pass before a later edit no longer certifies the delivered files.
                    for runner in sorted(verified_runners):
                        pending_tests[runner] = {"runner": runner, "outcome": "edited_since_retest"}
                    verified_runners.clear()
                elif name == "run_tests" and "ok" in result:
                    runner = args["runner"]
                    if result["ok"]:
                        pending_tests.pop(runner, None)
                        verified_runners.add(runner)
                    else:
                        verified_runners.discard(runner)
                        last_failed_runner = runner
                        previous_count = (
                            pending_tests[runner]["consecutive_failures"]
                            if runner == previous_failure
                            else 0
                        )
                        pending_tests[runner] = {
                            "runner": runner,
                            "consecutive_failures": previous_count + 1,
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
                    if accepting and result.get("declined"):
                        return
                    if (pending_tests or name == "run_tests") and result.get("declined"):
                        emit(incomplete_kind, incomplete + "已按你的选择停止本轮复检。")
                        return
            except (OSError, ValueError, KeyError) as exc:
                result = {"error": str(exc)}
                emit("tool", "工具未完成 · " + str(exc)[:400])
                if name == "run_tests" and not stopped.is_set():
                    emit(incomplete_kind, incomplete + "测试工具未正常执行。")
                    return
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
    if pending_tests:
        emit(incomplete_kind, incomplete + "已达到本轮调度步骤上限。")
    else:
        raise ValueError("本轮已达到 32 个调度步骤。可以发送下一条消息继续。")
