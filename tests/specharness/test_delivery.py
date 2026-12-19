"""Run real approved tests and edits against isolated projects and a scripted provider."""

import json
import threading
import time

import pytest

from specharness import acceptance, acceptance_plan, chat_runtime, delivery, native_chat
from specharness.app import Application
from specharness.chats import ChatError, Chats

BUG = "def parse(s): return [v for v in s.split(',') if v]\n"
FIX = "def parse(s): return s.split(',')\n"
PROMPT = "Fix the CSV parser. Preserve empty fields and keep ordinary fields working."
TESTS = [
    {
        "id": "AC1",
        "kind": "fix",
        "source": "from subject import parse\nself.assertEqual(parse('a,,c'), ['a', '', 'c'])",
    },
    {
        "id": "AC2",
        "kind": "regression",
        "source": "from subject import parse\nself.assertEqual(parse('x,y'), ['x','y'])",
    },
]
PUBLIC = (
    "import unittest\nfrom subject import parse\nclass Original(unittest.TestCase):\n"
    "    def test_normal(self): self.assertEqual(parse('a,b'), ['a', 'b'])\n"
)


class Script:
    def __init__(self):
        self.design = TESTS
        self.changes = []
        self.coding = []
        self.contexts = []
        self.roles = []
        self.verifiers = []

    def __call__(self, role, req):
        schema = req.get("response_format", {}).get("json_schema", {}).get("name")
        message = {"role": "assistant", "content": "Prepared changes."}
        if schema == "acceptance_plan":
            message["content"] = json.dumps(
                {"criteria": ["Keep empty fields", "Keep normal fields"]}
            )
        elif schema == "independent_tests":
            self.verifiers.append((role, req["messages"]))
            message["content"] = json.dumps({"tests": self.design})
        elif schema:
            message["content"] = '{"repairs":[]}'
        elif req["messages"][-1]["role"] == "user":
            self.roles.append(role)
            self.contexts.append(req["messages"][:-1])
            self.coding.append(req["messages"][-1]["content"])
            if self.changes:
                path, old, new = self.changes.pop(0)
                args = {"path": path, "oldString": old, "newString": new}
                fn = {"name": "edit", "arguments": json.dumps(args)}
                message["tool_calls"] = [{"id": "edit", "type": "function", "function": fn}]
        return {
            "choices": [
                {
                    "message": message,
                    "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
        }


@pytest.fixture
def work(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "subject.py").write_text(BUG)
    (project / "test_public.py").write_text(PUBLIC)
    script = Script()
    monkeypatch.setattr("specharness.chats.executable", lambda: None)
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: script)
    app = Application(tmp_path / "state")
    config = app.settings.read()
    for role in ("strong", "weak"):
        config[role].update(input_price=1.0, output_price=2.0)
    app.settings.save({**config, "sample_rate": 0})
    try:
        yield app, project, script
    finally:
        for sid in list(app.chats.active):
            app.chats.stop(sid)
            _finish(app, sid)
        for store in app.stores.values():
            store.close()


def _send(work, mode="auto", prompt=PROMPT, sid=None, request="first"):
    app, root, _ = work
    sid = sid or app.chats.create(str(root))["id"]
    app.chats.send(sid, prompt, request, 0, acceptance=True, acceptance_mode=mode)
    return sid


def _finish(app, sid, act=lambda description: True):
    deadline = time.monotonic() + 30
    prompts = []
    while time.monotonic() < deadline:
        chat = app.chats.detail(sid)
        if chat["status"] == "idle":
            return chat, prompts
        if chat["status"] == "waiting":
            event = chat["events"][-1]
            prompts.append(event["text"])
            allow = act(event["text"])
            if allow is None:
                app.chats.stop(sid)
            else:
                app.chats.answer(sid, event["permission_id"], allow)
        time.sleep(0.01)
    pytest.fail("Turn did not finish")


def _reports(chat):
    return [e["acceptance"] for e in chat["events"] if e["kind"] == "acceptance"]


def _grant_tests(app, sid, *, revoke=False):
    end = time.monotonic() + 30
    while time.monotonic() < end:
        chat = app.chats.detail(sid)
        if chat["status"] == "idle":
            return chat
        if chat["status"] == "waiting":
            event = chat["events"][-1]
            pid = event["permission_id"]
            if event.get("scope_offer"):
                app.chats.answer(sid, pid, True, scope="task")
            else:
                with pytest.raises(ChatError, match="不支持"):
                    app.chats.answer(sid, pid, True, scope="task")
                if revoke:
                    assert app.chats.revoke(sid)["test_grants"] == []
                app.chats.answer(sid, pid, True)
        time.sleep(0.01)
    pytest.fail("Timed out waiting for a scoped test approval")


@pytest.mark.parametrize("revoke", [False, True])
def test_grants_are_separate_revocable_and_limited_to_one_task(work, revoke):
    app, root, script = work
    partial = BUG.replace("if v", "if len(v)")
    script.changes = [("subject.py", BUG, partial), ("subject.py", partial, FIX)]
    sid = _send(work, "compare")
    chat = _grant_tests(app, sid, revoke=revoke)
    (report,) = _reports(chat)
    assert report["phase"] == "complete"
    assert report["recovery"] == [{"attempt": 1, "reason": "assertion", "route": "auto"}]
    approvals = [e for e in chat["events"] if e["kind"] == "permission"]
    auto = [e for e in approvals if e.get("scope") == "automatic"]
    assert len(approvals) == 7
    assert len(auto) == (0 if revoke else 3)
    assert all("intervention" not in e and e["decision"] == "allowed" for e in auto)
    assert chat["interventions"]["allowed"] == report["delivery"]["interventions"] == 7 - len(auto)
    assert (root / "subject.py").read_text() == FIX and not chat.get("test_grants")
    _send(work, "independent", sid=sid, request="next")
    _, prompts = _finish(app, sid)
    assert len(prompts) == 2


@pytest.mark.parametrize("name", ["pytest.toml", ".pytest.toml"])
def test_pytest_toml_selects_runner_and_cannot_narrow_an_approved_suite(work, name, monkeypatch):
    app, root, _ = work
    for variable in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        monkeypatch.delenv(variable, raising=False)
    sid = app.chats.create(str(root))["id"]
    original = delivery.Delivery(app, sid, root)
    config = root / name
    config.write_text("[pytest]\n")
    assert acceptance._runner(root, PROMPT, []) == "pytest"
    assert not original.start_check()
    existing = delivery.Delivery(app, sid, root)
    assert existing.start_check()

    def narrow(offer):
        assert offer.kind == "suite"
        config.write_text('[pytest]\npython_files = ["test_only.py"]\n')
        return True

    with pytest.raises(ValueError, match="测试范围已变化"):
        native_chat.run_tests(
            root, "pytest", narrow, threading.Event(), app.settings.read(), collect_cases=True
        )
    assert not existing.unchanged() and not existing.start_check()


def test_custom_pytest_discovery_requires_new_approval_even_on_an_unchanged_rerun(work):
    app, root, script = work
    (root / "pytest.ini").write_text("[pytest]\npython_files = test_*.py check_*.py\n")
    (root / "check_csv.py").write_text(
        "from subject import parse\ndef test_csv(): assert parse('a') == ['a']\n"
    )
    partial = BUG.replace("if v", "if len(v)")
    script.changes = [("subject.py", BUG, partial), ("subject.py", partial, FIX)]
    chat = _grant_tests(app, _send(work, "compare"))
    (report,) = _reports(chat)
    assert report["phase"] == "complete" and report["delivery"]["suite_counts"]["passed"] == 2
    approvals = [e for e in chat["events"] if e["kind"] == "permission"]
    suite = [e for e in approvals if "运行全部测试" in e["text"]]
    assert len(suite) == 2 and all(not e.get("scope") for e in suite)
    assert sum(e.get("scope") == "automatic" for e in approvals) == 2  # independent only


@pytest.mark.parametrize(
    "name,content",
    [
        ("pytest.ini", "[pytest]\npython_files = check_*.py\n"),
        ("pyproject.toml", '[tool.pytest.ini_options]\npython_files = ["check_*.py"]\n'),
        ("conftest.py", "def pytest_collection_modifyitems(items): pass\n"),
    ],
)
@pytest.mark.parametrize("inherited", [False, True])
def test_custom_pytest_files_cannot_change_while_awaiting_approval(work, name, content, inherited):
    app, root, _ = work
    ((root.parent if inherited else root) / name).write_text(content)
    check = root / "check_csv.py"
    check.write_text("def test_csv(): assert 0\n")

    def change(offer):
        assert offer.kind is None
        check.write_text("def test_csv(): assert 1\n")
        return True

    with pytest.raises(ValueError, match="测试范围已变化"):
        native_chat.run_tests(
            root, "pytest", change, threading.Event(), app.settings.read(), collect_cases=True
        )


def test_inherited_pytest_discovery_runs_once_and_rechecks_ancestor_config(work, monkeypatch):
    app, root, _ = work
    for variable in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        monkeypatch.delenv(variable, raising=False)
    config = root.parent / "pytest.ini"
    config.write_text("[pytest]\npython_files = check_*.py\n")
    (root / "check_csv.py").write_text("def test_csv(): assert True\n")

    def approve_once(offer):
        assert offer.kind is None
        return True

    result = native_chat.run_tests(
        root, "pytest", approve_once, threading.Event(), app.settings.read(), collect_cases=True
    )
    assert result["outcome"] == "passed"
    assert len(result["cases"]) == 1
    assert result["cases"][0]["test"].endswith("check_csv.py::test_csv")

    def change_config(offer):
        config.write_text("[pytest]\npython_files = test_*.py check_*.py\n")
        return approve_once(offer)

    with pytest.raises(ValueError, match="测试范围已变化"):
        native_chat.run_tests(
            root,
            "pytest",
            change_config,
            threading.Event(),
            app.settings.read(),
            collect_cases=True,
        )


def test_repeat_failure_escalates_and_memory_never_enters_verifier(work):
    app, root, script = work
    app.settings.save({**app.settings.read(), "task_routing": "off"})
    sid = app.chats.create(str(root))["id"]
    note = "Prefer the streaming parser for CSV data"
    app.chats.memory(sid, {"text": note})
    app.chats.send(
        sid, PROMPT, "one", 0, acceptance=True, acceptance_mode="compare", use_memory=True
    )
    done = _grant_tests(app, sid)
    (report,) = _reports(done)
    assert report["phase"] == "incomplete"
    assert report["recovery"] == [
        {"attempt": 1, "reason": "assertion", "route": "auto"},
        {"attempt": 2, "reason": "repeated", "route": "strong"},
    ]
    assert script.roles == ["weak", "weak", "strong"]
    assert len(script.coding) == 3 and note not in json.dumps(script.coding)
    assert all(note in json.dumps(context) for context in script.contexts)
    assert note not in json.dumps(script.verifiers)
    assert note not in json.dumps(done["events"])
    assert note not in json.dumps(app.chats.feedback_report(sid))
    app.chats.send(sid, "Explain this method", "two", 0)
    _finish(app, sid)
    assert note not in script.coding[-1] and script.roles[-1] == "weak"
    assert note not in json.dumps(script.contexts[-1])


def test_frozen_independent_checks_and_turn_scoped_delivery(work):
    app, root, script = work
    partial = BUG.replace("if v", "if len(v)")
    script.changes = [("subject.py", BUG, partial), ("subject.py", partial, FIX)]
    sid = _send(work)
    chat, prompts = _finish(app, sid)
    (report,) = _reports(chat)
    assert report["phase"] == "complete", chat["events"][-1]
    assert report["mode"] == "compare" and report["repairs"] == 1
    assert [role for role, _ in script.verifiers] == ["strong"]
    assert len(script.coding) == 2
    assert "self.assertEqual" not in script.coding[0] and "a,,c" not in script.coding[0]
    assert "AssertionError" in script.coding[1]
    assert "修改前运行" in prompts[0] and "修改 subject.py" in prompts[1]
    sources = [p.split("\n\n", 1)[1] for p in prompts if "独立验收用例" in p]
    assert len(sources) == 3 and len(set(sources)) == 1 and "self.assertEqual" in sources[0]
    assert not list(root.rglob("*specharness_delivery*"))
    bug, regression = report["items"]
    assert bug["reproduced"] and regression["reproduced"] is None
    assert [(e["attempt"], e["status"]) for e in bug["evidence"]] == [
        (-1, "failed"),
        (0, "failed"),
        (1, "passed"),
    ]
    assert all(e["independent"] and e["status"] == "passed" for e in regression["evidence"])
    stats = report["delivery"]
    assert stats["files"] == ["subject.py"] and stats["elapsed_ms"] > 0
    assert stats["suite_counts"] == {"passed": 1, "failed": 0, "skipped": 0}
    assert stats["interventions"] == len(prompts) == 7
    cost = app.stores["live"].session_detail(sid)["cost_usd"]
    assert stats["cost_usd"] == pytest.approx(cost) and cost > 0
    assert "a,,c" not in json.dumps(app.chats.feedback_report(sid))
    _send(work, prompt="Add CSV support.", sid=sid, request="next")
    second, _ = _finish(app, sid)
    first, latest = _reports(second)
    assert first == report and latest["mode"] == "independent"
    assert latest["phase"] == "complete" and latest["delivery"]["files"] == []
    assert latest["delivery"]["interventions"] == 2
    assert latest["delivery"]["cost_usd"] == pytest.approx(
        app.stores["live"].session_detail(sid)["cost_usd"] - cost
    )
    assert len(script.verifiers[1][1]) == 2
    assert PROMPT not in json.dumps(script.verifiers[1][1])
    assert _reports(Chats(app.chats.directory, app).detail(sid)) == [first, latest]


@pytest.mark.parametrize(
    "initial,reason",
    [
        (FIX, "not_reproduced"),
        ("def parse(s): raise RuntimeError()\n", "baseline_error"),
        ("def parse(s): assert False\n", "baseline_error"),
        ("raise AssertionError()\n", "baseline_error"),
    ],
)
def test_green_baseline_or_runtime_error_cannot_prove_a_fix(work, initial, reason):
    app, root, script = work
    (root / "subject.py").write_text(initial)
    if initial != FIX:
        script.changes = [("subject.py", initial, FIX)]
    chat, _ = _finish(app, _send(work, "compare"))
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete" and report["suite"] == "passed"
    assert report["repairs"] == 0 and len(script.coding) == 1
    item = report["items"][0]
    assert item["reason"] == reason and not item["reproduced"]
    assert item["status"] == "unverified" and item["evidence"][-1]["status"] == "passed"
    assert not any(e["kind"] == "assistant" for e in chat["events"])


@pytest.mark.parametrize("answer", [False, None])
def test_refusing_or_stopping_baseline_does_not_start_implementation(work, answer):
    app, root, script = work
    chat, prompts = _finish(app, _send(work), lambda _: answer)
    (report,) = _reports(chat)
    assert len(prompts) == 1 and "修改前运行" in prompts[0]
    assert not script.coding and (root / "subject.py").read_text() == BUG
    assert report["phase"] == ("stopped" if answer is None else "incomplete")
    assert report["delivery"]["interventions"] == 1
    assert all(i["status"] == "unverified" for i in report["items"])


def test_existing_tests_cannot_be_weakened_to_finish(work):
    app, _, script = work
    script.changes = [("test_public.py", "self.assertEqual(parse('a,b'), ['a', 'b'])", "pass")]
    chat, prompts = _finish(app, _send(work, "independent"))
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete" and report["integrity"] == "changed"
    assert len(prompts) == 1 and report["delivery"]["files"] == ["test_public.py"]
    assert all(i["reason"] == "test_changed" for i in report["items"])


def test_new_discovery_config_cannot_hide_original_tests(work):
    app, _, script = work
    script.changes = [("pytest.ini", "", "[pytest]\npython_files = test_ok.py\n")]
    chat, _ = _finish(app, _send(work, "independent"))
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete" and report["integrity"] == "changed"


def test_preserved_behavior_requires_a_passing_baseline(work):
    app, root, script = work
    initial = "def parse(s): return []\n"
    (root / "subject.py").write_text(initial)
    script.changes = [("subject.py", initial, FIX)]
    chat, _ = _finish(app, _send(work))
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete" and report["suite"] == "passed"
    fix, kept = report["items"]
    assert fix["status"] == "passed" and kept["reason"] == "baseline_error"
    assert [e["status"] for e in kept["evidence"]] == ["failed", "passed"]


def test_external_package_cannot_stand_in_for_project_code(work):
    app, root, script = work
    (root / "subject.py").write_text(FIX)
    script.design = [
        {**TESTS[0], "source": "from pytest import param\nself.assertTrue(param(1))"},
        TESTS[1],
    ]
    chat, _ = _finish(app, _send(work, "independent"))
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete"
    assert "Missing project module" in report["items"][0]["evidence"][0]["detail"]


def test_same_named_directory_cannot_validate_an_installed_package(work):
    app, root, script = work
    (root / "subject.py").write_text(FIX)
    # A directory without __init__.py can match a local namespace while Python
    # actually imports the regular package installed alongside pytest.
    (root / "packaging").mkdir()
    script.design = [
        {
            **TESTS[0],
            "source": (
                "from packaging.version import Version\nself.assertEqual(Version('1.2').major, 1)"
            ),
        },
        TESTS[1],
    ]
    chat, _ = _finish(app, _send(work, "independent"))
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete"
    assert (
        "Missing project module: packaging.version" in report["items"][0]["evidence"][0]["detail"]
    )


def test_local_namespace_modules_in_src_are_valid(work):
    app, root, script = work
    package = root / "src" / "local_csv"
    package.mkdir(parents=True)
    (package / "fields.py").write_text(FIX)
    script.design = [
        {
            **TESTS[0],
            "source": (
                "from local_csv.fields import parse\nself.assertEqual(parse('x,'), ['x', ''])"
            ),
        },
        {
            **TESTS[1],
            "source": "from local_csv import fields\nself.assertEqual(fields.parse('x'), ['x'])",
        },
    ]
    chat, _ = _finish(app, _send(work, "independent"))
    (report,) = _reports(chat)
    assert report["phase"] == "complete"


@pytest.mark.parametrize("mode", ["standard", "independent"])
def test_combined_named_requirements_all_need_fresh_receipts(work, mode):
    app, root, _ = work
    (root / "subject.py").write_text(FIX)
    prompt = (
        "Implement CSV. Acceptance criteria:\n"
        "- Preserve blanks using test_normal, test_absent\n- Preserve ordinary fields"
    )
    if mode == "standard":
        plan = acceptance_plan.extract(prompt, lambda req: {})
        generated = "".join(f"    def {item['test']}(self): pass\n" for item in plan)
        (root / "test_public.py").write_text(PUBLIC + generated)
    chat, _ = _finish(app, _send(work, mode, prompt))
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete" and report["suite"] == "unverified"
    assert report["unverified_tests"] == ["test_absent"]


def test_stopped_suite_cannot_confirm_a_named_item(work):
    app, root, _ = work
    (root / "subject.py").write_text(FIX)
    prompt = (
        "Implement CSV. Acceptance criteria:\n- Keep blanks in test_normal\n- Keep other fields"
    )
    chat, _ = _finish(
        app, _send(work, "independent", prompt), lambda text: True if "独立验收" in text else None
    )
    (report,) = _reports(chat)
    assert report["phase"] == "stopped"
    assert report["items"][0]["reason"] == "stopped"
    assert report["items"][0]["status"] == "unverified"


def test_adding_regression_tests_is_not_a_bug_fix():
    assert delivery.resolve_mode("auto", "Add regression tests for CSV behavior") == "independent"


def test_code_changed_during_verification_invalidates_results(work):
    app, root, _ = work

    def approve(_):
        (root / "subject.py").write_text(FIX)
        return True

    chat, _ = _finish(app, _send(work, "independent"), approve)
    (report,) = _reports(chat)
    assert report["phase"] == "incomplete" and report["integrity"] == "stale"
    assert all(i["reason"] == "stale" for i in report["items"])


def test_invalid_verifier_is_not_silently_replaced_by_self_checks(work):
    app, _, script = work
    script.design = [{**t, "source": "self.assertTrue(True)"} for t in TESTS]
    chat, prompts = _finish(app, _send(work))
    (report,) = _reports(chat)
    assert not script.coding and not prompts
    assert report["phase"] == "incomplete"
    assert all(i["reason"] == "verifier_error" for i in report["items"])
    with pytest.raises(ChatError):
        _send(work, "typo")


def test_opencode_success_needs_both_explicit_and_independent_evidence(work, monkeypatch):
    app, root, _ = work
    (root / "subject.py").write_text(FIX)
    monkeypatch.setattr("specharness.chats.executable", lambda: "opencode")

    def agent(project, sid, task, port, config, emit, ask, stopped, **kwargs):
        assert "self.assert" not in task
        emit("text", "Looks fine.")
        return True

    monkeypatch.setattr(chat_runtime, "run_turn", agent)
    for target, verdict in [("test_normal", "complete"), ("test_missing", "incomplete")]:
        prompt = (
            "Implement CSV. Acceptance criteria:\n- Preserve blanks using "
            + target
            + "\n- Preserve normal fields"
        )
        chat, _ = _finish(app, _send(work, "independent", prompt))
        (report,) = _reports(chat)
        assert report["phase"] == verdict
        item = report["items"][0]
        assert item["evidence"][0]["independent"]
        assert item["project_test"] == target
        if verdict == "complete":
            assert item["evidence"][-1]["test"].endswith(".test_normal")
        else:
            assert item["reason"] == "missing"
