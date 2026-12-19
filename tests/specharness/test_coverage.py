"""Exercise scenario design, a real unittest baseline and the host-owned verdict."""

import json
import threading
from types import SimpleNamespace

import pytest

from specharness import acceptance
from specharness.app import Application
from specharness.delivery import IndependentSuite

PROMPT = "Fix doubling non-negative inputs, keeping negative inputs invalid."
BUG = """\
def twice(n):
    if n < 0:
        raise ValueError()
    return n if n == 2 else n * 2
"""
FIX = BUG.replace("n if n == 2 else ", "")
PROJECT = """\
import unittest
from subject import twice

class Public(unittest.TestCase):
    def test_original(self):
        self.assertEqual(twice(1), 2)
"""


def _case(scenario, body, kind="fix", key="AC1"):
    return {
        "id": key,
        "kind": kind,
        "scenario": scenario,
        "source": "from subject import twice\n" + body,
    }


NORMAL = _case("normal", "self.assertEqual(twice(1), 2)")
ZERO = _case("boundary", "self.assertEqual(twice(0), 0)")
NEGATIVE = _case("negative", "with self.assertRaises(ValueError):\n    twice(-2)", "regression")
KEEP = _case("preservation", "self.assertEqual(twice(4), 8)", "regression")
COUNTER = _case("counterexample", "self.assertEqual(twice(2), 4)")


@pytest.fixture
def run(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    (root / "test_public.py").write_text(PROJECT)
    app = Application(tmp_path / "state")
    app.settings.save({**app.settings.read(), "sample_rate": 0})

    def invoke(
        *,
        mode="adaptive",
        prompt=PROMPT,
        initial=BUG,
        criteria=(PROMPT,),
        cases=(NORMAL, ZERO, NEGATIVE, KEEP),
        extra=(COUNTER,),
        edits=(FIX,),
        approve=None,
    ):
        path = root / "subject.py"
        path.write_text(initial)
        sid = app.chats.create(str(root))["id"]
        stopped = threading.Event()
        log = SimpleNamespace(designs=[], approvals=[], tasks=[], messages=[], states=[])

        def provider(role, request):
            schema = request["response_format"]["json_schema"]["name"]
            if schema == "acceptance_plan":
                data = {"criteria": criteria}
            else:
                assert schema == "independent_tests" and role == "strong"
                payload = json.loads(request["messages"][1]["content"])
                log.designs.append(payload)
                data = {"tests": extra if "previous" in payload else cases}
            return {
                "choices": [
                    {
                        "message": {"role": "assistant", "content": json.dumps(data)},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 60},
            }

        def code(task, emit, ask, attempt):
            log.tasks.append(task)
            path.write_text(edits[attempt])
            emit("text", "Ready")
            return True

        def ask(description):
            log.approvals.append(description)
            return approve(len(log.approvals), stopped) if approve else True

        monkeypatch.setattr("specharness.app.provider_client", lambda *_: provider)
        acceptance.run(
            app,
            sid,
            root,
            prompt,
            code,
            lambda _, text: log.messages.append(text),
            ask,
            stopped,
            log.states.append,
            mode=mode,
        )
        log.report = log.states[-1]
        log.final = path.read_text()
        return log

    yield invoke
    for store in app.stores.values():
        store.close()


@pytest.mark.parametrize("mode", ["adaptive", "auto"])
def test_append_once_then_freeze_the_complete_script_for_repairs(run, mode):
    log = run(mode=mode, edits=(BUG, FIX))
    state = log.report
    assert state["phase"] == "complete" and state["mode"] == "compare"
    assert state["coverage"] == "adaptive" and state["strengthened"]
    assert state["recovery"] == [{"attempt": 1, "reason": "assertion", "route": "auto"}]
    first, second = log.designs
    assert first["coverage"] == "adaptive" and "previous" not in first
    assert second["previous"] == [NORMAL, ZERO, NEGATIVE, KEEP]
    assert second["unreproduced"] == ["AC1"]
    assert len(log.tasks) == 2 and "twice(" not in log.tasks[0]
    assert "AssertionError" in log.tasks[1]
    scripts = [p.split("\n\n", 1)[1] for p in log.approvals if "独立验收" in p]
    assert len(scripts) == 4 and scripts[1] == scripts[2] == scripts[3]
    assert scripts[1].startswith(scripts[0]) and "twice(2)" not in scripts[0]
    (item,) = state["items"]
    assert item["reproduced"] and item["status"] == "passed"
    rows = item["scenarios"]
    assert [row["before"] for row in rows] == ["passed"] * 4 + ["failed"]
    assert [row["added"] for row in rows] == [False] * 4 + [True]
    assert all(row["after"] == "passed" for row in rows)
    assert len({row["test"] for row in rows}) == 5
    evidence = item["evidence"]
    assert [e["baseline_round"] for e in evidence if e["attempt"] < 0] == [1] * 4 + [2] * 5
    assert [e["status"] for e in evidence if e["added"]] == ["failed", "failed", "passed"]


@pytest.mark.parametrize("mode", ["coverage", "adaptive"])
def test_feature_uses_only_after_checks(run, mode):
    log = run(mode=mode, prompt="Implement doubling non-negative integers.")
    assert log.report["phase"] == "complete" and log.report["mode"] == "independent"
    assert len(log.designs) == 1 and len(log.approvals) == 2
    assert all(s["before"] is None for s in log.report["items"][0]["scenarios"])


def test_coverage_keeps_unreproduced_verdict_without_a_second_design(run):
    log = run(mode="coverage")
    assert len(log.designs) == len(log.tasks) == 1
    assert log.report["phase"] == "incomplete" and log.report["suite"] == "passed"
    assert log.report["items"][0]["reason"] == "not_reproduced"


def test_each_fix_criterion_needs_its_own_reproduction(run):
    other = {**ZERO, "id": "AC2"}
    extra = _case("boundary", "self.assertEqual(twice(3), 6)", key="AC2")
    log = run(cases=(COUNTER, other), criteria=("Handle two", "Other inputs"), extra=(extra,))
    assert log.report["phase"] == "incomplete" and log.final == BUG
    assert not log.tasks and len(log.approvals) == len(log.designs) == 2
    assert log.designs[1]["unreproduced"] == ["AC2"]
    first, second = log.report["items"]
    assert first["reproduced"] and not second["reproduced"]
    assert second["reason"] == "not_reproduced"
    assert acceptance.NOT_REPRODUCED in log.messages


@pytest.mark.parametrize(
    "bad",
    [
        _case("preservation", "self.assertEqual(twice(5), 9)", "regression"),
        _case("negative", "self.assertEqual(twice(-3), 0)"),
    ],
)
def test_unusable_baseline_blocks_coding_and_supplement(run, bad):
    log = run(cases=(COUNTER, bad))
    assert not log.tasks and len(log.designs) == len(log.approvals) == 1
    assert log.report["items"][0]["reason"] == "baseline_error"
    assert acceptance.BASELINE_ERROR in log.messages


@pytest.mark.parametrize("stop", [True, False])
def test_stop_or_deny_the_enlarged_baseline_preserves_original_files(run, stop):
    def approve(index, stopped):
        if index == 2 and stop:
            stopped.set()
        return index < 2

    log = run(approve=approve)
    assert not log.tasks and log.final == BUG and len(log.approvals) == 2
    assert log.report["phase"] == ("stopped" if stop else "incomplete")
    assert log.report["items"][0]["scenarios"][-1]["before"] is None


@pytest.mark.parametrize(
    "extra",
    [
        ({**NORMAL, "source": NORMAL["source"] + " # duplicate"},),
        ({**COUNTER, "kind": "regression"},),
        ({**COUNTER, "id": "AC3"},),
        (_case("counterexample", "self.assertTrue(True)"),),
    ],
)
def test_an_invalid_supplement_cannot_discard_or_replace_existing_checks(run, extra):
    log = run(extra=extra)
    assert not log.tasks and log.final == BUG and len(log.approvals) == 1
    assert log.report["phase"] == "incomplete" and not log.report["strengthened"]
    assert acceptance.NOT_REPRODUCED in log.messages
    assert len(log.report["items"][0]["scenarios"]) == 4


@pytest.mark.parametrize(
    "cases",
    [
        (NORMAL,),
        (NORMAL, {**NORMAL, "scenario": "boundary"}),
        (NORMAL, {**ZERO, "scenario": "unknown"}),
        (NORMAL, {**ZERO, "id": "AC2"}),
        (NORMAL, {**ZERO, "scenario": "preservation"}),
        tuple(_case("normal", f"self.assertEqual(twice({n}), {2 * n})") for n in range(25)),
    ],
)
def test_invalid_initial_coverage_cannot_fall_back_to_single_case(run, cases):
    with pytest.raises(ValueError, match="独立验收用例生成失败"):
        run(cases=cases)


def test_missing_receipts_and_unstable_baselines_cannot_count_as_proof():
    item = {"id": "AC1", "test": "example", "evidence": []}
    state = {"items": [item], "repairs": 0}
    suite = IndependentSuite([item], [NORMAL, ZERO], [], coverage=True)

    def receipt(*statuses):
        return {
            "exit_code": int("failed" in statuses),
            "cases": [
                {"test": test, "status": status, "detail": ""}
                for test, status in zip(sorted(suite.names), statuses, strict=True)
            ],
        }

    first = receipt("passed", "passed")
    suite.record(state, first, before=True)
    assert item["baseline_problem"] == "not_reproduced"
    suite.append([COUNTER])
    with pytest.raises(ValueError, match="独立验收回执"):
        suite.record(state, first, before=True)
    suite.record(state, receipt("failed", "passed", "failed"), before=True)
    assert item["baseline_problem"] == "baseline_error"
    suite.record(state, receipt("passed", "passed", "passed"), before=False)
    assert item["status"] == "unverified" and item["reason"] == "baseline_error"
