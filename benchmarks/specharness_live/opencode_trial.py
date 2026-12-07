"""Run one isolated OpenCode 2.3.2 coding task and evaluate its submitted workspace."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit


def _cli():
    shim = shutil.which("opencode.cmd" if os.name == "nt" else "opencode")
    if not shim:
        raise FileNotFoundError("OpenCode 2.3.2 is required")
    if os.name == "nt":
        # This is the executable invoked by the npm shim. No cmd.exe reparsing of the prompt.
        native = Path(shim).parent / "node_modules/@opencode/cli/bin/opencode.exe"
        if not native.is_file():
            raise FileNotFoundError(f"Missing OpenCode executable for {shim}")
        return str(native)
    return shim


def _environment(home):
    keep = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "LANG", "LC_ALL"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    home.mkdir()
    for key in (
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
        "XDG_CONFIG_HOME",
        "XDG_STATE_HOME",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "TEMP",
        "TMP",
    ):
        directory = home / key.lower()
        directory.mkdir()
        env[key] = str(directory)
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        OPENCODE_TEST_HOME=str(home),
        HTTP_PROXY="http://127.0.0.1:9",
        HTTPS_PROXY="http://127.0.0.1:9",
        ALL_PROXY="http://127.0.0.1:9",
        NO_PROXY="127.0.0.1,localhost,::1",
        OPENCODE_DISABLE_AUTOUPDATE="1",
        DO_NOT_TRACK="1",
        NO_COLOR="1",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
    )
    return env


def _run(cmd, *, cwd, env, logs, prefix, timeout):
    args = (
        {"creationflags": subprocess.CREATE_NO_WINDOW}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    with (
        (logs / f"{prefix}.stdout").open("wb") as out,
        (logs / f"{prefix}.stderr").open("wb") as err,
    ):
        with subprocess.Popen(
            cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, **args
        ) as process:
            try:
                return process.wait(timeout=timeout), False
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/pid", str(process.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        check=False,
                    )
                else:
                    os.killpg(process.pid, signal.SIGKILL)
                if process.poll() is None:
                    process.kill()
                return process.wait(), True


def _finish_reason(path, exit_code):
    reason = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "error":
            kind = (event.get("error") or {}).get("type")
            if kind in {"output-limit", "aborted"}:
                return "cli_incomplete"
            return "cli_error"
        if event.get("type") == "step_start":
            reason = None
        if event.get("type") == "step_finish":
            reason = (event.get("part") or {}).get("reason")
    if exit_code:
        return "cli_error"
    return "completed" if reason == "stop" else "cli_incomplete"


_GRADE = """\
import json, sys, unittest
from pathlib import Path
submission, checks = sys.argv[1:]
sys.path.append(submission)
suite = unittest.defaultTestLoader.discover(checks, pattern='test_submission.py')
result = unittest.TextTestRunner(verbosity=2).run(suite)
passed = result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped)
ok = result.wasSuccessful() and result.testsRun > 0 and not result.skipped
Path(checks, 'counts.json').write_text(json.dumps([result.testsRun, max(0, passed), ok]))
raise SystemExit(0 if ok else 1)
"""


def _populate(project, case):
    project = project.resolve()
    checkout = case.get("checkout")
    if checkout is not None:
        source = Path(checkout).resolve(strict=True)
        if not source.is_dir() or project.is_relative_to(source) or source.is_relative_to(project):
            raise ValueError("Checkout must be a separate directory")
        if not re.fullmatch(r"[0-9a-fA-F]{40}", case.get("revision", "")):
            raise ValueError("Repository cases require the full upstream commit SHA")
        exclude = shutil.ignore_patterns(
            ".git",
            "__pycache__",
            ".pytest_cache",
            ".mypy_cache",
            ".ruff_cache",
            ".tox",
            ".nox",
            ".venv",
            "*.pyc",
            "*.pyo",
            ".coverage",
            ".coverage.*",
        )

        def ignore(directory, names):
            skipped = exclude(directory, names)
            for name in names:
                entry = Path(directory) / name
                if name not in skipped and entry.is_symlink():
                    target = entry.resolve(strict=True)
                    if not target.is_relative_to(source) or not target.is_file():
                        raise ValueError(f"Checkout contains an external or directory link: {name}")
            return skipped

        shutil.copytree(source, project, dirs_exist_ok=True, ignore=ignore)
    for name, contents in case.get("files", {}).items():
        file = (project / name).resolve()
        if not file.is_relative_to(project) or ".git" in Path(name).parts:
            raise ValueError("Invalid starter filename")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(contents, encoding="utf-8")


def _grade_submission(case, project, trial, env):
    checks = trial / "external-tests"
    checks.mkdir()
    if "grade" in case:
        # The evaluator, its fixed upstream test files and the reference patch live outside project.
        grades = case["grade"](project, checks, env)
        suites = [grades["hidden"], grades["regression"]]
        for suite in suites:
            n, p = suite["run"], suite["passed"]
            if type(n) is not int or type(p) is not int or not 0 <= p <= n:
                raise ValueError("Repository grader returned invalid test counts")
        valid = all(s["ok"] is True and s["run"] > 0 and s["passed"] == s["run"] for s in suites)
        (checks / "suite-counts.json").write_text(json.dumps(grades, indent=2), encoding="utf-8")
        return (
            {
                "hidden_run": suites[0]["run"],
                "hidden_passed": suites[0]["passed"],
                "regression_run": suites[1]["run"],
                "regression_passed": suites[1]["passed"],
                "full_suite": grades.get("full_suite"),
                "tests_run": sum(s["run"] for s in suites),
                "tests_passed": sum(s["passed"] for s in suites),
            },
            valid,
            "tests_timeout" if grades.get("timed_out") else "tests_failed",
        )
    (checks / "test_submission.py").write_text(case["tests"], encoding="utf-8")
    grade_code, grade_timeout = _run(
        [sys.executable, "-I", "-B", "-c", _GRADE, str(project), str(checks)],
        cwd=checks,
        env=env,
        logs=trial,
        prefix="unittest",
        timeout=30,
    )
    counts = checks / "counts.json"
    n, p, valid = json.loads(counts.read_text()) if counts.exists() else (0, 0, False)
    return (
        {
            "hidden_run": n,
            "hidden_passed": p,
            "regression_run": None,
            "regression_passed": None,
            "full_suite": None,
            "tests_run": n,
            "tests_passed": p,
        },
        not grade_code and valid,
        "tests_timeout" if grade_timeout else "tests_failed",
    )


def run_trial(
    *,
    root: Path,
    case_id: str,
    arm: str,
    case: dict,
    base_url: str,
    session_id: str,
    timeout_s: int = 210,
    patch_host=None,
) -> dict:
    """Run a fresh case/arm below root. The caller's loopback gateway assigns its session/route."""
    url = urlsplit(base_url)
    if (
        url.scheme != "http"
        or url.hostname not in {"127.0.0.1", "localhost", "::1"}
        or url.username
        or url.password
        or url.query
        or url.fragment
        or not url.path.endswith("/v1")
    ):
        raise ValueError("base_url must be a loopback HTTP URL ending in /v1")
    for name in (case_id, arm):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
            raise ValueError("Invalid case or arm directory name")
    started = time.monotonic()
    trial = Path(root).resolve() / case_id / arm
    trial.mkdir(parents=True, exist_ok=False)
    project = trial / "project"
    project.mkdir()
    _populate(project, case)
    env = _environment(trial / "home")
    config = {
        "model": "specharness/agent",
        "update": "disable",
        "providers": {
            "specharness": {
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": base_url, "apiKey": "local-only"},
                "models": {"agent": {"modelID": "specharness"}},
            }
        },
        "policies": [
            {"action": "provider.use", "resource": "*", "effect": "deny"},
            {"action": "provider.use", "resource": "specharness", "effect": "allow"},
        ],
        "permissions": [{"action": "*", "resource": "*", "effect": "deny"}]
        + [
            {"action": name, "resource": "*", "effect": "allow"}
            for name in ("read", "edit", "grep", "glob")
        ],
    }
    config_dir = Path(env["XDG_CONFIG_HOME"]) / "opencode"
    config_dir.mkdir()
    (config_dir / "opencode.json").write_text(json.dumps(config), encoding="utf-8")
    # An inner git root prevents the containing source repository becoming the project boundary.
    subprocess.run(
        ["git", "init", "--quiet"],
        cwd=project,
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
        timeout=15,
    )
    prompt = (
        case["prompt"] + "\nImplement the requested change in the workspace using the "
        "available file tools. The evaluator will run the hidden tests after you finish."
    )
    if patch_host is not None:
        prompt += "\n" + patch_host.prepare(project, trial, case)
    cli = _cli()
    version = subprocess.check_output(
        [cli, "--version"], cwd=project, env=env, text=True, timeout=15
    ).strip()
    if version != "opencode v2.3.2":
        raise RuntimeError(f"Trial requires OpenCode 2.3.2, found {version!r}")
    cmd = [
        cli,
        "run",
        "--standalone",
        "--format",
        "json",
        "--model",
        "specharness/agent",
        "--title",
        case_id,
        prompt,
    ]
    submitted = time.monotonic()
    exit_code, timed_out = _run(
        cmd, cwd=project, env=env, logs=trial, prefix="opencode", timeout=timeout_s
    )
    wall_elapsed_ms = (time.monotonic() - submitted) * 1000
    reason = "cli_timeout" if timed_out else _finish_reason(trial / "opencode.stdout", exit_code)
    public = patch_host.finish() if patch_host is not None else None
    counts, valid, failure_reason = _grade_submission(case, project, trial, env)
    previous_criterion = reason == "completed" and valid
    if reason == "completed" and not valid:
        reason = failure_reason
    if reason == "completed" and public is not None and not public["ok"]:
        reason = "public_checks_failed"
    result = dict(
        case=case_id,
        arm=arm,
        session_id=session_id,
        success=reason == "completed",
        exit_code=exit_code,
        **counts,
        wall_elapsed_ms=wall_elapsed_ms,
        elapsed_s=round(time.monotonic() - started, 3),
        stop_reason=reason,
    )
    if "revision" in case:
        result["revision"] = case["revision"]
    if public is not None:
        result["public_passed"] = public["ok"]
        result["original_criterion_passed"] = previous_criterion
    (trial / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
