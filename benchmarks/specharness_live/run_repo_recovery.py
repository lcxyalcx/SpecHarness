"""Replay two defects from PR #9 in isolated source snapshots. Offline by default."""

import json
from dataclasses import dataclass
from pathlib import Path

import run_recovery_study as runner
from delivery_cases import suite
from recovery_live import MAX_CALLS
from report_recovery_study import Catalog
from run_delivery_ablation import DELIVERED, _tool, _units
from scripted_recovery import _checks

FIXTURES = Path(__file__).with_name("recovery_fixtures")


def _snapshot(name, revision="a91f0b7"):
    return (FIXTURES / f"{name}-{revision}.txt").read_text(encoding="utf-8")


ROUTING = """from core.recovery import recovery_decision


def apply(value):
    # A trace has one requirement. P passes, F fails, R breaks preserved behavior,
    # B used to pass, S skips and E errors. The public suite remains green.
    status = dict(P="passed", F="failed", R="failed", B="failed", S="skipped", E="error")
    scenarios, evidence = [], []
    for i, c in enumerate(value):
        test = f"test_ac1_{i}"
        scenarios.append(dict(test=test, kind="regression" if c == "R" else "fix",
                              before="passed" if c in "RB" else "failed"))
        evidence.append(dict(independent=True, runner="unittest", attempt=0,
                             test="IndependentChecks." + test, status=status[c]))
    item = dict(kind="fix", scenarios=scenarios, evidence=evidence)
    diagnostics = dict(suite="passed", outstanding=[dict(problem="failed")])
    choice = recovery_decision(dict(items=[item]), diagnostics, 1)
    return choice["reason"] + "/" + choice["route"]
"""

SCOPES = """import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from core.verification import _suite_scope


def apply(value):
    # Specify a runner and a discovery file at one of three ancestor levels.
    runner, depth, name = value.split(":")
    if runner not in ("pytest", "unittest") or depth not in ("1", "2", "3"):
        raise ValueError("Invalid runner or depth")
    if name not in ("pytest.ini", "conftest.py", "pytest.toml", "pyproject.toml"):
        raise ValueError("Unsupported discovery file")
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ, {"PYTEST_ADDOPTS": "", "PYTEST_PLUGINS": ""}
    ):
        root = Path(tmp).resolve() / "a" / "b" / "c"
        root.mkdir(parents=True)
        path = root.parents[int(depth)-1] / name
        path.write_text("[pytest]\\npython_files = check_*.py\\n")
        kind, identity = _suite_scope(root, runner)
        path.write_text("[pytest]\\npython_files = spec_*.py test_*.py\\n")
        changed = _suite_scope(root, runner)[1] != identity
        return (kind or "once") + ("/changed" if changed else "/stable")
"""


@dataclass(frozen=True)
class Regression:
    module: str
    requirement: str
    adapter: str
    checks: tuple
    smoke: tuple
    proposal: str
    diagnosis: str
    suggestion: str
    reference: str
    counterexample: None = None

    @property
    def editable(self):
        return f"core/{self.module}.py"

    @property
    def prompt(self):
        return (
            f"Fix {self.editable} in this SpecHarness regression. Use unittest. {self.requirement} "
            "Read subject.py for the public apply(value) contract. Only edit the named module. "
            "Preserve the adapter, other source files and tests."
        )

    @property
    def files(self):
        files = {
            "core/__init__.py": "",
            self.editable: _snapshot(self.module),
            "subject.py": self.adapter,
            "test_smoke.py": suite([("test_existing", self.smoke)]),
        }
        if self.module == "verification":
            files["core/delivery.py"] = _snapshot("delivery")
        return files


CASES = {
    "same-requirement": Regression(
        "recovery",
        "Route first repairs using all test receipts, including several under one requirement. "
        "Output assertion/auto for a single ordinary failure, assertion/strong for multiple "
        "failures, regression/strong for previously passing or preserved behavior, "
        "skipped/strong for skips, runtime/strong for errors. Errors outrank skips "
        "and regressions.",
        ROUTING,
        (("FF", "assertion/strong"), ("PR", "regression/strong"), ("FS", "skipped/strong")),
        ("PF", "assertion/auto"),
        _snapshot("recovery").replace("attempt > 1 or", "attempt > 1 or len(current) > 1 or"),
        "Counting failed checks does not identify lost behavior or mixed statuses.",
        "Join test names to their pre-edit outcomes and consider all failure statuses.",
        _snapshot("recovery", "4bfdd4a"),
    ),
    "inherited-discovery": Regression(
        "verification",
        "When a parent may affect pytest discovery, require fresh approval and include the "
        "parent config metadata in the identity. Use all ancestor levels and known filenames "
        "from core/delivery.py. Do not read external file contents. The adapter returns "
        "once/changed for pytest, suite/stable for unittest.",
        SCOPES,
        (("pytest:1:pytest.ini", "once/changed"), ("pytest:2:conftest.py", "once/changed")),
        ("unittest:1:pytest.ini", "suite/stable"),
        _snapshot("verification").replace(
            "if any(options) or any(",
            'ini = root.parent / "pytest.ini"\n'
            "        if ini.is_file():\n"
            "            return None, (files, options, ini.stat().st_size)\n"
            "        if any(options) or any(",
        ),
        "The immediate parent is only one source of discovery rules.",
        "Inspect discovery metadata throughout the ancestor chain.",
        _snapshot("verification", "4bfdd4a"),
    ),
}

HIDDEN = {
    "same-requirement": [
        ("PFP", "assertion/auto"),
        ("PFFP", "assertion/strong"),
        ("PBP", "regression/strong"),
        ("RPF", "regression/strong"),
        ("PFS", "skipped/strong"),
        ("FSE", "runtime/strong"),
    ],
    "inherited-discovery": [
        ("pytest:3:pytest.ini", "once/changed"),
        ("pytest:2:pyproject.toml", "once/changed"),
        ("pytest:1:conftest.py", "once/changed"),
        ("pytest:3:pytest.toml", "once/changed"),
        ("unittest:3:conftest.py", "suite/stable"),
    ],
}
CATALOG = Catalog(CASES, HIDDEN)


def _message(case, request):
    name = request.get("response_format", {}).get("json_schema", {}).get("name")
    if name == "acceptance_plan":
        criterion = (
            "Escalate a repair when multiple checks fail or preserved behavior regresses "
            "within a single requirement. Keep a single ordinary failure on automatic routing."
            if case.module == "recovery"
            else "Account for ancestor configuration changes in pytest approval scope "
            "while retaining ordinary unittest grants."
        )
        data = {"criteria": [criterion]}
    elif name == "independent_tests":
        data = {"tests": _checks(case, request)}
    elif name == "recovery_diagnosis":
        data = dict(
            cause=case.diagnosis,
            suggestion=case.suggestion,
            evidence="The first patch still fails an independent boundary check.",
        )
    elif name == "recovery_plan":
        data = dict(approach=case.diagnosis, steps=[case.suggestion])
    elif name:
        data = {"repairs": []}
    else:
        messages = request["messages"]
        prompt = next(m["content"] for m in reversed(messages) if m["role"] == "user")
        failed = json.loads(prompt.splitlines()[-1])["diagnostics"]
        results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        if any(not result.get("ok") for result in results):
            raise ValueError("Fixture tool action failed")
        if not results:
            return _tool("read_file", path=case.editable)
        current = results[0]["output"].replace("\r\n", "\n")
        # Rehearse one ordinary follow-up and one case where the scripted
        # implementer needs the specific diagnostic hint to try the reference.
        target = case.proposal
        if failed and (
            case.module == "verification"
            or failed.get("diagnosis", {}).get("suggestion") == case.suggestion
        ):
            target = case.reference
        if len(results) == 1 and target != current:
            return _tool("edit", path=case.editable, oldString=current, newString=target)
        return {"role": "assistant", "content": DELIVERED}
    return {"role": "assistant", "content": json.dumps(data)}


def _provider(case, respond=_message):
    calls = 0

    def complete(role, request):
        nonlocal calls
        calls += 1
        if calls > MAX_CALLS:
            raise ValueError("Call limit")
        message = respond(case, request)
        return {
            "model": f"scripted-{role}",
            "choices": [
                {
                    "message": message,
                    "finish_reason": "tool_calls" if "tool_calls" in message else "stop",
                }
            ],
            "usage": {"prompt_tokens": _units(request), "completion_tokens": _units(message)},
        }

    return complete


def _approve(text, case):
    if text.splitlines()[0].replace("\\", "/") == "修改 " + case.editable:
        return "edit"
    lines = text.splitlines()
    if len(lines) > 1 and lines[0].endswith("执行项目测试"):
        return {
            "修改前运行独立验收用例。": "baseline",
            "修改后运行独立验收用例。": "independent",
            "运行交付前独立反例。": "challenge",
            "运行全部测试并记录每个用例的结果，用于逐项验收。": "suite",
        }.get(lines[1])
    return None


def trial(cid, arm, number=1, live=None):
    options = {} if live else {"provider": _provider(CASES[cid]), "approval_policy": _approve}
    return runner.trial(cid, arm, number, live, catalog=CATALOG, **options)


if __name__ == "__main__":
    from recovery_live import HistoricalLive

    raise SystemExit(runner.main(catalog=CATALOG, trial_fn=trial, live_cls=HistoricalLive))
