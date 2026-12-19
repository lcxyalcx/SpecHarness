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
PYTEST_CONFIGS = {"pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml"}
_CONFIG = PYTEST_CONFIGS | {"conftest.py", "setup.cfg", "tox.ini", "pyproject.toml"}
_SKIP = native_chat.SKIP_DIRS | {"venv", ".mypy_cache", ".ruff_cache", ".tox", "dist", "build"}


def resolve_mode(mode, prompt):
    if mode not in ("auto", "coverage", "adaptive"):
        return mode
    return "compare" if _FIX.search(prompt) else "independent"


def _is_test(path):
    return (
        path.name in _CONFIG
        or path.match("test*.py")
        or path.match("*_test.py")
        or (path.suffix == ".py" and bool({"tests", "test"}.intersection(path.parts[:-1])))
    )


def _snapshot(root, *, configs=None):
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
                    if configs is not None and name in _CONFIG:
                        # Inspect the exact bytes included in this approval's hash.
                        # Oversized configs are opaque and cannot authorize reruns.
                        raw = file.read(65537)
                        configs[rel] = raw if len(raw) <= 65536 else None
                        digest.update(raw)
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

    def unchanged(self, current=None):
        if current is None:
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
    """Append host-named scenarios before coding and verify every frozen method."""

    def __init__(self, items, tests, named, *, coverage=False):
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
        self.coverage = coverage
        self.source = "\n".join(lines) + "\n"
        self.items = {item["id"]: item for item in items}
        self.scenarios = {key: [] for key in self.items}
        self.names = set()
        self.baseline_round = 0
        for item in items:
            if item["test"] in named:
                item["project_test"] = item["test"]
            if coverage:
                item["scenarios"] = self.scenarios[item["id"]]
        self.append(tests)

    def append(self, tests):
        """Keep the previous methods byte-for-byte intact, including their identifiers."""
        lines = []
        for test in tests:
            key = test["id"]
            item, rows = self.items[key], self.scenarios[key]
            name = "test_" + key.lower() + (f"_{len(rows) + 1}" if rows else "")
            self.names.add(self._full_name(name))
            if not rows:
                item.update(
                    test=name, kind=test["kind"], reproduced=None, check_code=test["source"]
                )
            if test["kind"] == "fix":
                item["kind"] = "fix"
            rows.append(
                {
                    "test": name,
                    "kind": test["kind"],
                    "scenario": test.get("scenario"),
                    "check_code": test["source"],
                    "added": self.baseline_round > 0,
                    "before": None,
                    "after": None,
                }
            )
            # Check at execution time so an implementation can add a new Python module.
            lines.append(f"    def {name}(self):")
            for node in ast.parse(test["source"]).body:
                if isinstance(node, ast.ImportFrom):
                    members = tuple(alias.name for alias in node.names)
                    lines.append(f"        require_project({node.module!r}, {members!r})")
                elif isinstance(node, ast.Import):
                    lines.extend(f"        require_project({a.name!r})" for a in node.names)
            lines.extend([textwrap.indent(test["source"], "        "), ""])
        self.source += "\n".join(lines) + "\n"

    @staticmethod
    def _full_name(name):
        return "test_specharness_delivery.IndependentChecks." + name

    @staticmethod
    def _baseline(item, rows, inconsistent):
        fixes = [row["before"] for row in rows if row["kind"] == "fix"]
        item["reproduced"] = "failed" in fixes if fixes else None
        item.pop("baseline_problem", None)
        if inconsistent or any(
            row["before"] != "passed" and not (row["kind"] == "fix" and row["before"] == "failed")
            for row in rows
        ):
            item["baseline_problem"] = "baseline_error"
        elif fixes and not item["reproduced"]:
            item["baseline_problem"] = "not_reproduced"

    def record(self, state, receipt, *, before):
        cases = {case["test"]: case for case in receipt["cases"]}
        failed = any(case["status"] in ("failed", "error") for case in cases.values())
        if (
            set(cases) != self.names
            or len(cases) != len(receipt["cases"])
            or receipt["exit_code"] != int(failed)
        ):
            raise ValueError("未能获取有效的独立验收回执。")
        if before:
            self.baseline_round += 1
        for item in state["items"]:
            rows = self.scenarios[item["id"]]
            inconsistent = False
            for row in rows:
                case = cases[self._full_name(row["test"])]
                evidence = {
                    **case,
                    "runner": "unittest",
                    "independent": True,
                    "attempt": -1 if before else state["repairs"],
                }
                if self.coverage:
                    evidence.update(scenario=row["scenario"], added=row["added"])
                    if before:
                        evidence["baseline_round"] = self.baseline_round
                item["evidence"].append(evidence)
                if before:
                    inconsistent |= row["before"] not in (None, case["status"])
                row["before" if before else "after"] = case["status"]
            if before:
                self._baseline(item, rows, inconsistent)
                continue
            statuses = {row["after"] for row in rows}
            if statuses & {"failed", "error"}:
                item.update(status="failed", reason=None)
            elif statuses != {"passed"}:
                item.update(status="unverified", reason="skipped")
            elif item.get("baseline_problem"):
                item.update(status="unverified", reason=item["baseline_problem"])
            elif item.get("project_test"):
                # A matching project receipt is still pending, including after a restart.
                item.update(status="pending", reason=None)
            else:
                item.update(status="passed", reason=None)
