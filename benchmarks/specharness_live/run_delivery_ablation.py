"""Run a four-arm offline workbench experiment with no model endpoint or credentials."""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from delivery_cases import CASES, HIDDEN, assertion, implementation, suite
from report_delivery_ablation import ARMS, PRICES, manifest, write_report

from specharness.app import Application

DELIVERED = "Submitted the implementation."


def _tool(name, **args):
    function = {"name": name, "arguments": json.dumps(args)}
    call = {"type": "function", "id": f"{name}_{args['path']}", "function": function}
    return {"role": "assistant", "content": None, "tool_calls": [call]}


def _author(case, messages):
    """React to the workbench's instructions and diagnostics. No arm or hidden inputs."""
    prompt = next(m["content"] for m in reversed(messages) if m["role"] == "user")
    data = {} if prompt == case.prompt else json.loads(prompt.splitlines()[-1])
    results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
    if not results:
        return _tool("read_file", path="subject.py")
    if results[-1].get("declined"):
        return {"role": "assistant", "content": "Change declined."}
    if not results[-1].get("ok"):
        raise ValueError("Scripted file operation failed")
    if len(results) == 1:
        current = results[0]["output"].replace("\r\n", "\n")
        versions = [implementation(expr) for expr in (case.initial, *case.attempts)]
        # A failed check grants one further implementation attempt, when one exists.
        index = versions.index(current)
        if index + 1 < len(versions) and (index == 0 or data.get("diagnostics")):
            return _tool(
                "edit", path="subject.py", oldString=current, newString=versions[index + 1]
            )
    if (
        len(results) == 2
        and data.get("checks")
        and not data.get("independent")
        and not data.get("diagnostics")
    ):
        source = suite(
            (check["test"], case.author if i == 0 else case.smoke)
            for i, check in enumerate(data["checks"])
        )
        return _tool("edit", path="test_author.py", oldString="", newString=source)
    return {"role": "assistant", "content": DELIVERED}


def _response(case, request):
    fmt = request.get("response_format")
    if not fmt:
        return _author(case, request["messages"])
    schema = fmt.get("json_schema", {}).get("name")
    if schema == "acceptance_plan":
        content = {"criteria": case.criteria}
    elif schema == "independent_tests":
        tests = [{"id": "AC1", "kind": "fix", "source": assertion(case.independent)}]
        if case.preserve:
            tests.append({"id": "AC2", "kind": "regression", "source": assertion(case.smoke)})
        content = {"tests": tests}
    else:
        content = {"repairs": []}
    return {"role": "assistant", "content": json.dumps(content)}


def _units(value):
    size = len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())
    return (size + 3) // 4


def _provider(case):
    def complete(role, request):
        message = _response(case, request)
        finish = "tool_calls" if "tool_calls" in message else "stop"
        return {
            "model": f"scripted-{role}",
            "choices": [{"message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": _units(request), "completion_tokens": _units(message)},
        }

    return complete


def _wait(chats, sid, policy):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        chat = chats.detail(sid)
        if chat["status"] == "idle" and not chat["accounting_pending"]:
            return chat
        if chat["status"] == "waiting":
            event = chat["events"][-1]
            edit = event["text"].splitlines()[0] == "修改 subject.py"
            if edit and policy == "stop":
                chats.stop(sid)
            else:
                chats.answer(sid, event["permission_id"], not (edit and policy == "deny"))
        else:
            time.sleep(0.005)
    chats.stop(sid)
    raise TimeoutError("Scripted chat did not finish")


def _chat(app, project, case, arm):
    settings = app.settings.read()
    settings.update(sample_rate=0, task_routing="local", review_mode="selective")
    for role, prices in PRICES.items():
        settings[role].update(
            model=f"scripted-{role}",
            base_url="http://127.0.0.1:9",
            key_env="",
            input_price=prices["input"],
            output_price=prices["output"],
        )
    app.settings.save(settings)
    with (
        patch("specharness.chats.executable", return_value=None),
        patch("specharness.app.provider_client", return_value=_provider(case)),
    ):
        sid = app.chats.create(str(project))["id"]
        options = (
            {"acceptance": False}
            if arm == "A"
            else {"acceptance": True, "acceptance_mode": ARMS[arm]}
        )
        start = time.monotonic()
        app.chats.send(sid, case.prompt, "delivery", 0, **options)
        chat = _wait(app.chats, sid, case.approval)
        elapsed = time.monotonic() - start
    events = chat["events"]
    cards = [e["acceptance"] for e in events if e["kind"] == "acceptance"]
    if len(cards) != int(arm != "A"):
        raise ValueError("Unexpected acceptance workflow")
    state = cards[0] if cards else {}
    final = events[-1]
    submitted = final["kind"] == "assistant" and final["text"] == DELIVERED
    if not state:
        if any(e["kind"] == "error" for e in events):
            raise ValueError("Unexpected workbench error")
    elif state["phase"] not in ("complete", "incomplete", "stopped"):
        raise ValueError("No terminal acceptance result")
    elif state["mode"] != ARMS[arm] or state["source"] != "model":
        raise ValueError("Unexpected mode or acceptance plan fallback")
    detail = app.stores["live"].session_detail(sid)
    calls = [
        {k: call[k] for k in ("role", "phase", "input_tokens", "output_tokens", "cost_usd")}
        for step in detail["steps"]
        for call in step["calls"]
    ]
    return {
        "source": "scripted",
        "declared": state["phase"] == "complete" if state else submitted,
        "phase": state.get("phase", "submitted" if submitted else "withheld"),
        "suite": state.get("suite"),
        "reproduced": state["items"][0].get("reproduced") if state else None,
        "repairs": state.get("repairs", 0),
        "elapsed_s": round(elapsed, 6),
        "interventions": chat["interventions"],
        "cost_usd": detail["cost_usd"],
        "calls": calls,
    }


def _grade(directory, project, examples):
    """Create the hidden test process only after the last application step."""
    grader = directory / "judge.py"
    # Import inside the test so a broken candidate is scored as a test error.
    # Keep ordinary project output separate from the machine-readable receipt.
    checks = "\n".join(
        f"    def test_{i}(self):\n"
        "        from subject import apply\n"
        f"        self.assertEqual(apply({x!r}), {y!r})"
        for i, (x, y) in enumerate(examples)
    )
    grader.write_text(
        "import contextlib, json, sys, unittest\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "class Hidden(unittest.TestCase):\n"
        f"{checks}\n"
        "with contextlib.redirect_stdout(sys.stderr):\n"
        "    r = unittest.TextTestRunner().run("
        "unittest.defaultTestLoader.loadTestsFromTestCase(Hidden))\n"
        "print(json.dumps([r.testsRun, len(r.errors)+len(r.failures)+len(r.skipped)]))\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(grader), str(project)],
        cwd=directory,
        capture_output=True,
        timeout=15,
        check=True,
    )
    counts = json.loads(result.stdout)
    if (
        not isinstance(counts, list)
        or len(counts) != 2
        or not all(type(n) is int for n in counts)
        or counts[0] != len(examples)
        or not 0 <= counts[1] <= counts[0]
    ):
        raise ValueError("Invalid external judge receipt")
    ran, failed = counts
    return {"hidden_run": ran, "hidden_passed": ran - failed}


def trial(cid, arm):
    case = CASES[cid]
    with tempfile.TemporaryDirectory(prefix="delivery-") as scratch:
        root = Path(scratch)
        project = root / "project"
        project.mkdir()
        (project / "subject.py").write_text(implementation(case.initial), encoding="utf-8")
        (project / "test_smoke.py").write_text(
            suite([("test_existing", case.smoke)]), encoding="utf-8"
        )
        app = Application(root / "state")
        try:
            row = _chat(app, project, case, arm)
        finally:
            for store in app.stores.values():
                store.close()
        versions = [implementation(expr) for expr in (case.initial, *case.attempts)]
        row["candidate"] = versions.index((project / "subject.py").read_text(encoding="utf-8"))
        start = time.monotonic()
        result = _grade(root, project, HIDDEN[cid])
        return {
            "case": cid,
            "arm": arm,
            **row,
            **result,
            "judge_s": round(time.monotonic() - start, 6),
        }


def run(folder, cases):
    plan = manifest(cases)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    with (folder / "runs.jsonl").open("x", encoding="utf-8") as log:
        arms = list(ARMS)
        for i, cid in enumerate(cases):
            k = i % len(arms)
            for arm in arms[k:] + arms[:k]:
                row = trial(cid, arm)
                log.write(json.dumps(row, allow_nan=False) + "\n")
                log.flush()
                print(
                    cid, arm, row["phase"], row["hidden_passed"], "/", row["hidden_run"], flush=True
                )
    return write_report(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES))
    args = parser.parse_args()
    run(args.folder, args.cases or list(CASES))
