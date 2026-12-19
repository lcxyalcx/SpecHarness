"""Host-owned delivery evidence. Only runner receipts can change the verdict."""

import ast
import hashlib
import math
import os
import re
import textwrap
import time
from pathlib import Path

from . import native_chat
from .postcheck import _link

_FIX = re.compile(
    r"\b(?:fix(?:es|ing)?|repair|bug(?:fix)?|broken|crash(?:es)?|failing)\b|"
    r"修复|修正|修好|修补|排错|纠正|故障|缺陷|崩溃|解决.{0,16}(?:错误|异常|问题)",
    re.I,
)
_CONFIG = {"conftest.py", "pytest.ini", ".pytest.ini", "setup.cfg", "tox.ini", "pyproject.toml"}
_SKIP = native_chat.SKIP_DIRS | {"venv", ".mypy_cache", ".ruff_cache", ".tox", "dist", "build"}


def resolve_mode(mode, prompt):
    if mode != "auto":
        return mode
    return "compare" if _FIX.search(prompt) else "independent"


def _is_test(path):
    return (
        path.name in _CONFIG
        or path.match("test*.py")
        or path.match("*_test.py")
        or (path.suffix == ".py" and bool({"tests", "test"}.intersection(path.parts[:-1])))
    )


def _snapshot(root):
    """Hash Python sources and test configuration, never follow project links."""

    def onerror(error):
        raise error

    files = {}
    for folder, dirs, names in os.walk(root, onerror=onerror):
        dirs[:] = [d for d in dirs if d not in _SKIP and not _link(Path(folder, d))]
        for name in names:
            path = Path(folder, name)
            if _link(path) or not path.is_file() or name.endswith((".pyc", ".pyo")):
                continue
            rel = path.relative_to(root)
            if path.suffix == ".py" or name in _CONFIG:
                digest = hashlib.sha256()
                with path.open("rb") as file:
                    for chunk in iter(lambda: file.read(128 * 1024), b""):
                        digest.update(chunk)
                files[rel.as_posix()] = digest.digest()
            elif not any(p.startswith(".") for p in rel.parts):
                # Other files only contribute to the change summary. Avoid reading their contents.
                stat = path.stat()
                files[rel.as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return files


class Delivery:
    """Account for this turn only, even when the user continues a previous session."""

    def __init__(self, app, sid, root):
        self.start = time.monotonic()
        self.store = app.stores["live"]
        self.sid = sid
        self.chats = app.chats
        self.first = self.store.next_step(sid)
        self.pending = self.chats.detail(sid)["accounting_pending"]
        self.root = root
        self.before = _snapshot(root)
        self.tests = {k: v for k, v in self.before.items() if _is_test(Path(k))}
        self.summary = {
            "elapsed_ms": 0,
            "cost_usd": None,
            "interventions": 0,
            "files": [],
            "suite_counts": None,
        }

    def start_check(self):
        current = _snapshot(self.root)
        if any(current.get(path) != digest for path, digest in self.tests.items()):
            return False
        # Adding a discovery config or hook can silently remove previously collected tests.
        if any(Path(path).name in _CONFIG for path in current.keys() - self.before.keys()):
            return False
        # New regression tests must also survive subsequent repairs.
        self.tests.update({k: v for k, v in current.items() if _is_test(Path(k))})
        self.checkpoint = current
        return True

    def unchanged(self):
        current = _snapshot(self.root)
        return all(
            self.checkpoint.get(k) == current.get(k)
            for k in self.checkpoint.keys() | current.keys()
            if k.endswith(".py") or Path(k).name in _CONFIG
        )

    def record_suite(self, receipt):
        statuses = [case["status"] for case in receipt["cases"]]
        self.summary["suite_counts"] = {
            "passed": statuses.count("passed"),
            "failed": statuses.count("failed") + statuses.count("error"),
            "skipped": statuses.count("skipped"),
        }

    def finish(self):
        self.summary["elapsed_ms"] = round((time.monotonic() - self.start) * 1000)
        if not self.pending and not self.chats.detail(self.sid)["accounting_pending"]:
            steps = self.store.session_detail(self.sid)["steps"]
            costs = [step["cost_usd"] for step in steps if step["index"] >= self.first]
            if costs and all(
                isinstance(c, (float, int)) and math.isfinite(c) and c >= 0 for c in costs
            ):
                self.summary["cost_usd"] = sum(costs)
        current = _snapshot(self.root)
        self.summary["files"] = sorted(
            path
            for path in self.before.keys() | current.keys()
            if self.before.get(path) != current.get(path)
        )


class IndependentSuite:
    """Freeze one test per criterion before handing the request to the coding agent."""

    def __init__(self, items, tests, named):
        lines = [
            "import sys",
            "import unittest",
            "from importlib.util import find_spec",
            "from pathlib import Path",
            "project = [str(Path.cwd()), str(Path.cwd() / 'src')]",
            "sys.path[:0] = project",
            "",
            # Check what the interpreter will load. A top-level namespace directory
            # alone does not rule out an installed regular package of the same name.
            "def require_project(name, members=()):",
            "    spec = find_spec(name)",
            "    if spec and spec.has_location:",
            "        origin = Path(spec.origin).resolve()",
            "        for root in project:",
            "            local = Path(root).joinpath(*name.split('.'))",
            "            if origin in (local.with_suffix('.py'), local / '__init__.py'):",
            "                return",
            "    elif spec and spec.submodule_search_locations is not None and members:",
            "        for member in members:",
            "            require_project(name + '.' + member)",
            "        return",
            "    raise ImportError('Missing project module: ' + name)",
            "",
            # A bare AssertionError in a dependency or the implementation is a runtime
            # error. Only the independent test's own assertion can establish reproduction.
            "class DeliveryAssertionError(AssertionError):",
            "    pass",
            "",
            "class IndependentChecks(unittest.TestCase):",
            "    failureException = DeliveryAssertionError",
        ]
        self.names = {}
        for item, test in zip(items, tests, strict=True):
            key = item["id"]
            name = "test_" + key.lower()
            self.names[key] = f"test_specharness_delivery.IndependentChecks.{name}"
            if item["test"] in named:
                item["project_test"] = item["test"]
            item.update(test=name, kind=test["kind"], reproduced=None, check_code=test["source"])
            # Check at execution time so an implementation can add a new Python module.
            lines.append(f"    def {name}(self):")
            for node in ast.parse(test["source"]).body:
                if isinstance(node, ast.ImportFrom):
                    members = tuple(alias.name for alias in node.names)
                    lines.append(f"        require_project({node.module!r}, {members!r})")
                elif isinstance(node, ast.Import):
                    lines.extend(f"        require_project({a.name!r})" for a in node.names)
            lines.extend([textwrap.indent(test["source"], "        "), ""])
        self.source = "\n".join(lines)

    def record(self, state, receipt, *, before):
        cases = {case["test"]: case for case in receipt["cases"]}
        failed = any(case["status"] in ("failed", "error") for case in cases.values())
        if (
            set(cases) != set(self.names.values())
            or len(cases) != len(receipt["cases"])
            or receipt["exit_code"] != int(failed)
        ):
            raise ValueError("未能获取有效的独立验收回执。")
        for item in state["items"]:
            case = cases[self.names[item["id"]]]
            item["evidence"].append(
                {
                    **case,
                    "runner": "unittest",
                    "independent": True,
                    "attempt": -1 if before else state["repairs"],
                }
            )
            status = case["status"]
            if before:
                if item["kind"] == "fix":
                    # Import errors, skips and crashes are not assertion failures.
                    item["reproduced"] = status == "failed"
                    if status != "failed":
                        item["baseline_problem"] = (
                            "not_reproduced" if status == "passed" else "baseline_error"
                        )
                elif status != "passed":
                    item["baseline_problem"] = "baseline_error"
                continue
            if status in ("failed", "error"):
                item.update(status="failed", reason=None)
            elif status != "passed":
                item.update(status="unverified", reason="skipped")
            elif item.get("baseline_problem"):
                item.update(status="unverified", reason=item["baseline_problem"])
            elif item.get("project_test"):
                # A matching project receipt is still pending, including after a restart.
                item.update(status="pending", reason=None)
            else:
                item.update(status="passed", reason=None)
