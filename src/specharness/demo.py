"""Run an isolated coding task with deterministic upstream replies and real local tools."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from .config import DEFAULT

DOUBLE = "def double(n):\n    return n * 2\n"
TRIPLE = "def triple(n):\n    return n * 3\n"
TEST = """import unittest
from double_value import double
from triple_value import triple

class TestArithmetic(unittest.TestCase):
    def test_values(self):
        self.assertEqual(double(4), 8)
        self.assertEqual(triple(-3), -9)
"""


def _tool(name, fields):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": name,
            "parameters": {
                "type": "object",
                "properties": {field: {"type": "string"} for field in fields},
                "required": list(fields),
                "additionalProperties": False,
            },
        },
    }


TOOLS = [
    _tool("read_file", ["path"]),
    _tool("write_file", ["path", "content"]),
    _tool("run_tests", []),
]


def _actions(*actions):
    calls = [
        {
            "id": "call_" + uuid.uuid4().hex[:12],
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)},
        }
        for name, args in actions
    ]
    return {"role": "assistant", "content": None, "tool_calls": calls}


class DemoModels:
    def __init__(self):
        self.turn = 0
        self.drafts = {}

    def complete(self, role, request):
        reviewing = request.get("response_format", {}).get("type") == "json_object"
        if reviewing and role == "strong":
            evidence = json.loads(request["messages"][-1]["content"])
            repairs = []
            for seg in evidence["segments"]:
                value = seg["value"]
                if (
                    seg["id"] in evidence["target_ids"]
                    and seg["kind"] == "tool_call"
                    and value["name"] == "write_file"
                    and value["arguments"]["path"] == "triple_value.py"
                ):
                    repairs.append(
                        {
                            "id": seg["id"],
                            "reason": "triple 应乘以 3。",
                            "replacement": {
                                "name": "write_file",
                                "arguments": {"path": "triple_value.py", "content": TRIPLE},
                            },
                        }
                    )
            message = {"role": "assistant", "content": json.dumps({"repairs": repairs})}
        else:
            drafts = [
                _actions(("read_file", {"path": "test_math.py"})),
                _actions(
                    ("write_file", {"path": "double_value.py", "content": DOUBLE}),
                    (
                        "write_file",
                        {"path": "triple_value.py", "content": TRIPLE.replace("* 3", "* 2")},
                    ),
                ),
                _actions(("read_file", {"path": "pytest.ini"})),
                _actions(("read_file", {"path": "pyproject.toml"})),
                _actions(("run_tests", {})),
                _actions(("read_file", {"path": "triple_value.py"})),
                {"role": "assistant", "content": "double 与 triple 均已实现，单元测试通过。"},
            ]
            message = drafts[self.turn]
            for call in message.get("tool_calls", []):
                if call["function"]["name"] == "write_file":
                    args = json.loads(call["function"]["arguments"])
                    self.drafts[args["path"]] = args["content"]
            self.turn += 1
        return {
            "id": "chatcmpl-" + uuid.uuid4().hex,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "fixture-" + role,
            "choices": [
                {
                    "index": 0,
                    "message": message,
                    "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                }
            ],
            "usage": {"prompt_tokens": 120, "completion_tokens": 32, "total_tokens": 152},
        }


def _execute(root, call):
    name = call["function"]["name"]
    args = json.loads(call["function"]["arguments"])
    if name == "run_tests":
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--run-demo-tests", str(root)]
        else:
            cmd = [
                sys.executable,
                "-I",
                "-m",
                "unittest",
                "discover",
                "-s",
                str(root),
                "-p",
                "test_math.py",
            ]
        result = subprocess.run(
            cmd,
            cwd=root,
            timeout=10,
            capture_output=True,
            text=True,
        )
        return {"exit_code": result.returncode, "output": result.stderr[-1000:]}
    allowed = {"double_value.py", "triple_value.py", "test_math.py", "pytest.ini", "pyproject.toml"}
    if args["path"] not in allowed:
        raise ValueError("Unexpected demo path")
    path = root / args["path"]
    if name == "read_file":
        if not path.exists():
            return {"ok": False, "error": "file not found"}
        return {"ok": True, "content": path.read_text(encoding="utf-8")}
    if name != "write_file" or path.name not in {"double_value.py", "triple_value.py"}:
        raise ValueError("Unexpected demo operation")
    path.write_text(args["content"], encoding="utf-8")
    return {"ok": True}


def _preview(root, call, observed, drafts):
    """Show only the built-in exercise, never a live tool's arguments or stderr."""
    action = call["function"]
    if action["name"] == "run_tests":
        return {"tool": "run_tests", "passed": observed["exit_code"] == 0}
    path = json.loads(action["arguments"])["path"]
    frame = {"tool": action["name"], "file": path, "ok": observed["ok"]}
    if action["name"] == "write_file":
        frame["draft"] = drafts[path]
        frame["written"] = (root / path).read_text(encoding="utf-8")
    elif observed["ok"]:
        frame["excerpt"] = observed["content"].strip().splitlines()[-2:]
    return frame


def run_demo(app):
    session = "demo-" + uuid.uuid4().hex[:10]
    models = DemoModels()
    config = copy.deepcopy(DEFAULT)
    config.update(
        review_mode="broad", sample_rate=0, escalate_after=2, readonly_tools=["read_file"]
    )
    # Fixed illustrative prices belong only to the demo store.
    for role, rates in (("weak", (0.5, 2)), ("strong", (2, 8))):
        config[role].update(input_price=rates[0], output_price=rates[1])
    messages = [{"role": "user", "content": "实现 double 和 triple，运行测试并汇报结果。"}]
    routes, frames, tests_passed = [], [], False
    with tempfile.TemporaryDirectory(prefix="specharness-demo-") as directory:
        root = Path(directory)
        (root / "test_math.py").write_text(TEST, encoding="utf-8")
        for _ in range(7):
            result, decision = app.step(
                {"model": "specharness", "messages": messages, "tools": TOOLS},
                session,
                scope="demo",
                complete=models.complete,
                config=config,
            )
            routes.append(decision["route"])
            frames.append([])
            message = result["choices"][0]["message"]
            messages.append(message)
            if not message.get("tool_calls"):
                break
            for call in message["tool_calls"]:
                observed = _execute(root, call)
                frames[-1].append(_preview(root, call, observed, models.drafts))
                if call["function"]["name"] == "run_tests":
                    tests_passed = observed["exit_code"] == 0
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(observed, ensure_ascii=False),
                    }
                )
        passed = (
            tests_passed
            and (root / "double_value.py").read_text(encoding="utf-8") == DOUBLE
            and (root / "triple_value.py").read_text(encoding="utf-8") == TRIPLE
        )
    outcome = "success" if passed else "failed"
    app.stores["demo"].set_outcome(session, outcome)
    return {
        "session_id": session,
        "status": outcome,
        "routes": routes,
        "scope": "demo",
        "frames": frames,
    }
