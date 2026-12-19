"""Route repairs using individual test results, even within a single requirement."""

import pytest

from specharness.acceptance import _diagnostics
from specharness.delivery import IndependentSuite
from specharness.recovery import recovery_decision


def _record(suite, state, statuses, *, before=False):
    cases = [
        {"test": name, "status": status, "detail": ""}
        for name, status in zip(sorted(suite.names), statuses, strict=True)
    ]
    code = int(any(status in {"failed", "error"} for status in statuses))
    suite.record(state, {"exit_code": code, "cases": cases}, before=before)


def _decision(state):
    diagnostics = _diagnostics(state, {"cases": [], "output": ""}, {})
    assert len(diagnostics["outstanding"]) == 1
    return recovery_decision(state, diagnostics, state["repairs"] + 1)


@pytest.mark.parametrize(
    "kind,before,after,reason,route",
    [
        ("regression", "passed", ("failed", "passed"), "assertion", "auto"),
        ("regression", "passed", ("passed", "failed"), "regression", "strong"),
        ("fix", "passed", ("passed", "failed"), "regression", "strong"),
        ("fix", "failed", ("failed", "failed"), "assertion", "strong"),
        ("fix", "failed", ("failed", "skipped"), "skipped", "strong"),
        ("fix", "failed", ("failed", "error"), "runtime", "strong"),
    ],
)
def test_first_repair_uses_all_scenarios_in_one_requirement(kind, before, after, reason, route):
    item = {"id": "AC1", "test": "example", "evidence": []}
    state = {"items": [item], "suite": "passed", "repairs": 0, "unverified_tests": []}
    tests = [
        {"id": "AC1", "kind": "fix", "source": "self.assertEqual(parse('a'), ['a'])"},
        {"id": "AC1", "kind": kind, "source": "self.assertEqual(parse(''), [''])"},
    ]
    suite = IndependentSuite([item], tests, [], coverage=True)
    _record(suite, state, ("failed", before), before=True)
    _record(suite, state, after)
    assert _decision(state) == {"attempt": 1, "reason": reason, "route": route}


def test_single_regression_without_scenario_labels_and_repeat():
    item = {"id": "AC1", "test": "example", "evidence": []}
    state = {"items": [item], "suite": "passed", "repairs": 0, "unverified_tests": []}
    tests = [{"id": "AC1", "kind": "regression", "source": "self.assertTrue(valid(1))"}]
    suite = IndependentSuite([item], tests, [])
    _record(suite, state, ("failed",))
    assert _decision(state) == {"attempt": 1, "reason": "regression", "route": "strong"}
    state["repairs"] = 1
    _record(suite, state, ("failed",))
    assert _decision(state) == {"attempt": 2, "reason": "repeated", "route": "strong"}
