"""Offline recovery probes exercising the real step engine and native tool loop."""

import json
import threading

import pytest

from specharness import compare, native_chat
from specharness.app import Application
from specharness.engine import StepError, run_step
from specharness.native_chat import READ_ONLY_TOOLS, TOOLS, delegate_readonly, execute, run_turn


def reply(name=None, args=None, text=None):
    message = {"role": "assistant", "content": text}
    if name:
        message["tool_calls"] = [
            {
                "id": "call",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ]
    return {
        "choices": [{"message": message, "finish_reason": "tool_calls" if name else "stop"}],
        "usage": {"prompt_tokens": 30, "completion_tokens": 10},
    }


def observed(response, output):
    return [
        response["choices"][0]["message"],
        {"role": "tool", "tool_call_id": "call", "content": output},
    ]


TASK = {"role": "user", "content": "Inspect the project."}
READ = reply("read_file", {"path": "src/main.py"})
TEST = reply("run_tests", {"runner": "pytest"})
EDIT = reply("edit", {"path": "src/main.py", "oldString": "old", "newString": "new"})
GLOB = reply("glob", {"pattern": "**/*.go"})
ACCEPT = reply(text='{"repairs":[]}')


def step(messages, draft, *, hints=None, tools=TOOLS, mode="selective"):
    def complete(role, request):
        return ACCEPT if request.get("response_format") else draft

    return run_step(
        {"messages": messages, "tools": tools, "spec_harness": hints or {}},
        complete=complete,
        policy={"review_mode": mode, "fallback_on_invalid": True},
        session_id="offline",
        step_index=1,
    )[1]


@pytest.mark.parametrize(
    "action, output, mode",
    [
        (READ, '{"error":"absent"}', "broad"),
        (EDIT, '{"error":"missing anchor"}', "selective"),
        (GLOB, '{"files":[]}', "selective"),
    ],
)
def test_recovery_rejects_unchanged_replays_without_extra_calls(action, output, mode):
    history = [TASK, *observed(action, output), *observed(action, output)]
    with pytest.raises(StepError, match="repeated") as failed:
        step(history, action, mode=mode)
    assert [(c["role"], c["phase"], c["status"]) for c in failed.value.calls] == [
        ("strong", "direct", "invalid")
    ]
    alternative = reply("read_file", {"path": "README.md"})
    assert step(history, alternative, mode=mode)["route"] == "strong"
    resumed = [*history, *observed(alternative, '{"ok":true,"output":"read"}')]
    assert step(resumed, READ, mode=mode)["route"] == "weak"
    for role in ("weak", "strong"):
        forced = step(history, action, mode=mode, hints={"route": role})
        assert [c["role"] for c in forced["calls"]] == [role]


def test_duplicate_delivery_is_not_a_failed_retry():
    batch = observed(READ, '{"error":"missing"}')
    decision = step([TASK, *batch, batch[-1]], READ)
    assert decision["route"] == "weak"


@pytest.mark.parametrize(
    "output",
    [
        "1 failed, 2 passed in 0.1s",
        "0 passed",
        "Ran 0 tests in 0.1s\nOK",
        "Ran 2 tests in 0.001s\n\nOK (skipped=2)",
        "Ran 2 tests in 0.001s\r\n\r\nOK (skipped=1, expected failures=1)",
        {"ok": True, "tests_run": 2, "skipped": 2},
        '{"exit_code":0,"output":"Ran 0 tests in 0.000s\\nOK"}',
        {"exit_code": 0, "output": "0 passed, 3 skipped in 0.1s"},
        {"exit_code": 0, "output": "2 skipped in 0.1s"},
        {"exit_code": 0, "output": "1 failed, 1 passed in 0.1s"},
        {"ok": True, "tests_passed": 1, "tests_failed": 1},
        {"ok": True, "failed": 1},
        {"exit_code": 0, "stderr": "Ran 1 test in 0.2s\n\nOK (skipped=1)"},
        '{"ok":true,"exit_code":0,"tests_passed":0}',
        '{"exit_code":false}',
    ],
)
def test_false_positive_test_receipts_do_not_support_delivery(output):
    decision = step([TASK, *observed(TEST, output)], reply(text="Tests passed."))
    assert decision["reason"] == "unsupported test claim"


@pytest.mark.parametrize(
    "output",
    [
        "Ran 3 tests in 0.1s\n\nOK (skipped=2)",
        '{"exit_code":0}',
        {"ok": True, "tests_run": 3, "skipped": 2},
        {"exit_code": 0, "output": "1 passed, 1 skipped in 0.1s"},
    ],
)
def test_compatible_passes_still_bypass_review(output):
    decision = step([TASK, *observed(TEST, output)], reply(text="Tests passed."))
    assert decision["route"] == "weak"


def test_readonly_child_does_not_pay_for_parent_edit_but_claims_still_review():
    task = {"role": "user", "content": "Find where to modify the login check."}
    history = [task, *observed(READ, '{"ok":true,"output":"def login():"}')]
    draft = reply(text="The check is in src/main.py.")
    hints = {"worker": "delegate"}
    child = step(history, draft, hints=hints, tools=READ_ONLY_TOOLS)
    assert [call["role"] for call in child["calls"]] == ["weak"]
    assert step(history, draft, hints=hints)["route"] == "review"
    assert (
        step(history, reply(text="Fixed."), hints=hints, tools=READ_ONLY_TOOLS)["route"] == "review"
    )


def test_whitespace_is_not_usable_delegated_evidence(tmp_path, monkeypatch):
    (tmp_path / "blank").write_text(" \n ")
    script = iter([reply("read_file", {"path": "blank"}), reply(text="Unsupported.")])
    monkeypatch.setattr(native_chat, "model_step", lambda *_: next(script))
    args = {"objective": "Look up value", "acceptance_criteria": "Source", "complexity": "routine"}
    outcome = delegate_readonly(None, "sid", tmp_path, args, threading.Event())
    assert not outcome["ok"] and "evidence" not in outcome
    malformed = {
        "ok": True,
        "status": "completed",
        "output": "Unsupported.",
        "evidence": [{"tool": "read_file", "target": "blank", "result": " \n "}],
    }
    history = [TASK, *observed(reply("delegate_readonly", args), json.dumps(malformed))]
    assert step(history, READ)["reason"] == "delegated task needs recovery"
    assert step([*history, *observed(READ, "good")], READ)["route"] == "weak"


def test_read_file_pages_keep_exact_unicode_and_never_prove_full_anchor(tmp_path):
    path = tmp_path / "src" / "main.py"
    path.parent.mkdir()
    source = "old" + "❤" * (native_chat.READ_PAGE_CHARS - 3) + "old\r\n"
    path.write_bytes(source.encode())

    def page(**params):
        return execute("read_file", {"path": "src/main.py", **params}, tmp_path, None, None, None)

    first = page()
    offset = first["next_offset"]
    last = page(offset=offset)
    assert first["output"] + last["output"] == source
    assert last["offset"] == offset and "next_offset" not in last
    followup = reply("read_file", {"path": "src/main.py", "offset": offset})
    history = [TASK, *observed(READ, json.dumps(first))]
    assert step(history, followup)["route"] == "weak"
    assert step(history, EDIT)["route"] == "review"
    assert step([*history, *observed(followup, json.dumps(last))], EDIT)["route"] == "review"
    for invalid in (-1, len(source), True, "1"):
        with pytest.raises(ValueError):
            page(offset=invalid)


def chat(root):
    return {
        "id": "recovery",
        "project": str(root),
        "events": [{"kind": "user", "text": "Run tests."}],
    }


@pytest.fixture
def application(tmp_path):
    app = Application(tmp_path / "data")
    try:
        yield app
    finally:
        for store in app.stores.values():
            store.close()


@pytest.mark.parametrize(
    "route,arm", [("auto", "adaptive"), ("weak", "weak_only"), ("strong", "strong_only")]
)
def test_retest_is_adaptive_priced_and_respects_baselines(
    application, tmp_path, monkeypatch, route, arm
):
    results = iter([1, 0])
    events = []
    original = application.step
    config = application.settings.read()
    for role, price in (("weak", 1), ("strong", 4)):
        config[role].update(input_price=price, output_price=price)

    def complete(role, payload):
        if "response_format" in payload:
            return ACCEPT
        count = sum(m["role"] == "tool" for m in payload["messages"])
        return TEST if count < 2 else reply(text="Tests passed.")

    def gateway(request, sid):
        if route != "auto":
            request.setdefault("spec_harness", {})["route"] = route
        return original(request, sid, complete=complete, config=config)

    def run_tests(root, runner, ask, stopped, config):
        code = next(results)
        return native_chat._test_receipt(
            runner, code, f"1 {'failed' if code else 'passed'} in 0.1s"
        )

    monkeypatch.setattr(application, "step", gateway)
    monkeypatch.setattr(native_chat, "run_tests", run_tests)
    run_turn(application, chat(tmp_path), lambda *e: events.append(e), None, threading.Event())
    assert events[-1] == ("text", "Tests passed.")
    steps = application.stores["live"].session_detail("recovery")["steps"]
    assert compare._policy_issue(arm, steps) is None
    assert [s["requested_route"] for s in steps] == [route] * 3
    if route == "auto":
        assert [s["route"] for s in steps] == ["review", "strong", "weak"]
        assert [c["role"] for s in steps for c in s["calls"]] == [
            "weak",
            "strong",
            "strong",
            "weak",
        ]
        assert [s["cost_usd"] for s in steps] == pytest.approx([0.0002, 0.00016, 0.00004])
    else:
        assert [s["route"] for s in steps] == [route] * 3
        assert compare._policy_issue("adaptive", steps)


def test_each_failing_runner_must_pass_after_last_edit(application, tmp_path, monkeypatch):
    other = reply("run_tests", {"runner": "unittest"})
    script = iter([TEST, other, TEST, EDIT, other, reply(text="Done.")])
    events = []
    results = iter([False, False, True, True])
    paths = tmp_path / "src"
    paths.mkdir()
    (paths / "main.py").write_text("old")

    def model(app, req, sid, stopped):
        response = next(script)
        if not response["choices"][0]["message"].get("tool_calls"):
            assert req["spec_harness"] == {"risk": "high"}
            assert "edited_since_retest" in req["messages"][0]["content"]
        return response

    def run_tests(root, runner, ask, stopped, config):
        ok = next(results)
        text = "1 passed in 0.1s" if runner == "pytest" else "Ran 1 test in 0.001s\nOK"
        return native_chat._test_receipt(runner, 0 if ok else 1, text)

    monkeypatch.setattr(native_chat, "model_step", model)
    monkeypatch.setattr(native_chat, "run_tests", run_tests)
    run_turn(
        application,
        chat(tmp_path),
        lambda *e: events.append(e),
        lambda _: True,
        threading.Event(),
        incomplete_kind="error",
    )
    assert events[-1][0] == "error" and "验证未完成" in events[-1][1]
    assert all("Done." not in text for _, text in events)


@pytest.mark.parametrize("mode", ["retest", "stale", "unchanged", "declined"])
def test_first_pass_then_edit_requires_fresh_evidence_only_for_changes(
    application, tmp_path, monkeypatch, mode
):
    source = tmp_path / "src" / "main.py"
    source.parent.mkdir()
    source.write_text("old")
    edit = (
        EDIT
        if mode != "unchanged"
        else reply("edit", {"path": "src/main.py", "oldString": "old", "newString": "old"})
    )
    final = reply(text="Tests passed.")
    script = iter([TEST, edit, TEST if mode == "retest" else final, final])
    events, approvals, hints = [], [], []

    def run_tests(root, runner, ask, stopped, config):
        assert ask(runner)
        return native_chat._test_receipt(runner, 0, "1 passed in 0.1s")

    def model(app, req, sid, stopped):
        hints.append(req.get("spec_harness", {}).get("risk"))
        return next(script)

    def approve(prompt):
        approvals.append(prompt)
        return mode != "declined" or prompt == "pytest"

    monkeypatch.setattr(native_chat, "model_step", model)
    monkeypatch.setattr(native_chat, "run_tests", run_tests)
    run_turn(
        application,
        chat(tmp_path),
        lambda *e: events.append(e),
        approve,
        threading.Event(),
        incomplete_kind="error",
    )
    changed = mode in ("retest", "stale")
    assert source.read_text() == ("new" if changed else "old")
    assert approvals.count("pytest") == (2 if mode == "retest" else 1)
    assert hints[2] == ("high" if changed else None)
    if mode == "stale":
        assert events[-1][0] == "error" and "验证未完成" in events[-1][1]
        assert all("Tests passed." not in text for _, text in events)
    else:
        assert hints[-1] is None
        assert events[-1] == ("text", "Tests passed.")


@pytest.mark.parametrize("stop, attempts", [("declined", 1), ("timeout", 1), ("repeat", 2)])
def test_unverified_tests_never_publish_premature_claims(
    application, tmp_path, monkeypatch, stop, attempts
):
    events = []
    approvals = []
    proposed = reply("run_tests", {"runner": "pytest"}, text="Tests passed.")

    def run_tests(root, runner, ask, stopped, config):
        if not ask("Execute tests?"):
            return {"declined": True, "output": "Declined."}
        if stop == "timeout":
            raise ValueError("timeout")
        return native_chat._test_receipt(runner, 1, "1 failed in 0.10s")

    def approve(prompt):
        approvals.append(prompt)
        return stop != "declined"

    monkeypatch.setattr(native_chat, "model_step", lambda *_: proposed)
    monkeypatch.setattr(native_chat, "run_tests", run_tests)
    run_turn(
        application,
        chat(tmp_path),
        lambda *e: events.append(e),
        approve,
        threading.Event(),
        incomplete_kind="error",
    )
    assert len(approvals) == attempts
    assert events[-1][0] == "error" and "验证未完成" in events[-1][1]
    assert all("Tests passed." not in text for _, text in events)


def test_delegate_returns_parents_an_offset_with_late_evidence(tmp_path, monkeypatch):
    source = "x" * native_chat.READ_PAGE_CHARS + "answer=42"
    (tmp_path / "file.txt").write_text(source)
    args = {
        "objective": "Find the answer",
        "acceptance_criteria": "Show value",
        "complexity": "routine",
    }

    def model(app, req, sid, stopped):
        last = req["messages"][-1]
        if last["role"] == "user":
            return reply("read_file", {"path": "file.txt"})
        result = json.loads(last["content"])
        if "next_offset" in result:
            return reply("read_file", {"path": "file.txt", "offset": result["next_offset"]})
        return reply(text="file.txt contains answer=42.")

    monkeypatch.setattr(native_chat, "model_step", model)
    receipt = delegate_readonly(None, "sid", tmp_path, args, threading.Event())
    assert receipt["ok"]
    assert receipt["evidence"][-1] == {
        "tool": "read_file",
        "target": "file.txt",
        "result": "answer=42",
        "offset": native_chat.READ_PAGE_CHARS,
    }
    history = [TASK, *observed(reply("delegate_readonly", args), json.dumps(receipt))]
    assert step(history, READ)["reason"] == "delegated result needs verification"
