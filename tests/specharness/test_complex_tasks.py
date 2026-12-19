"""Check the grading contract against starters, reference edits and partial edits."""

import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest

from specharness.task_routing import local_assessment

BENCH = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
with patch.object(sys, "path", [str(BENCH), *sys.path]):
    from complex_tasks import CASES, SOLUTIONS
    from opencode_trial import _environment, _grade_submission, _populate
    from task_types import CASES as BASIC


def test_complex_task_coverage():
    assert not CASES.keys() & BASIC.keys()
    assert CASES.keys() == SOLUTIONS.keys()
    assert Counter(c["task_type"] for c in CASES.values()) == {
        "refactor": 3,
        "migration": 3,
        "design": 3,
    }
    # A complex task need not explicitly mention scope in its description.
    for kind in ("refactor", "migration", "design"):
        routes = [
            local_assessment(case["prompt"])["initial_route"]
            for case in CASES.values()
            if case["task_type"] == kind
        ]
        assert Counter(routes) == {"strong": 2, "weak": 1}


def grade(root, files, tests):
    project = root / "project"
    project.mkdir(parents=True)
    _populate(project, {"files": files})
    env = _environment(root / "home")
    counts, passed, reason = _grade_submission({"tests": tests}, project, root, env)
    assert reason != "tests_timeout"
    assert counts["tests_run"] >= 3, (root / "unittest.stderr").read_text(errors="replace")
    return passed


@pytest.mark.parametrize("case_id", CASES)
def test_hidden_suite_requires_an_integrated_solution(case_id, tmp_path):
    case = CASES[case_id]
    starter, tests = case["files"], case["tests"]
    solved = SOLUTIONS[case_id]
    assert set(case) == {"prompt", "files", "tests", "task_type"}
    assert starter.keys() == solved.keys()
    assert len(starter) >= 2
    assert all(source.strip() and source != solved[name] for name, source in starter.items())
    assert not grade(tmp_path / "starter", starter, tests)
    assert grade(tmp_path / "solved", solved, tests)
    # A correct shared helper alone must not let an unchanged consumer pass.
    consumer = next(reversed(starter))
    incomplete = {**solved, consumer: starter[consumer]}
    assert not grade(tmp_path / "partial", incomplete, tests)
