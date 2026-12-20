"""Source and behavior checks for a shallow checkout, without Git or provider access."""

import importlib
from dataclasses import replace
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "benchmarks/specharness_live")
    )
    return importlib.import_module("audit_engineering_cases")


def test_fifty_distinct_source_tasks_reproduce_and_pass_reference(audit):
    cases = audit.CASES
    assert len(cases) == len({(c.path, c.symbol) for c in cases.values()}) == 50
    for transfer, size, historical, hidden, vectors in (
        (False, 30, 18, 85, 234),
        (True, 20, 11, 63, 167),
    ):
        cohort = [case for k, case in cases.items() if k.startswith("transfer-") == transfer]
        assert len(cohort) == size
        assert sum(c.origin != "reconstruction" for c in cohort) == historical
        assert sum(len(c.hidden) for c in cohort) == hidden
        assert sum(audit.audit_case(c) for c in cohort) == vectors


def test_probe_cannot_repeat_a_hidden_input_with_a_new_answer(audit):
    case = next(iter(audit.CASES.values()))
    with pytest.raises(ValueError, match="Duplicate input"):
        audit.audit_case(replace(case, probe=(case.hidden[0][0], "different")))


def test_judge_must_detect_an_unchanged_project(audit):
    case = audit.CASES["tools-cache-provenance"]
    with pytest.raises(ValueError, match="initial bug"):
        audit.audit_case(replace(case, hidden=case.hidden[:-1]))


def test_targeted_probe_cannot_repeat_a_hidden_or_initial_input(audit, monkeypatch):
    case = audit.CASES["transfer-recovery"]
    for vector in (case.hidden[0], case.smoke, case.checks[1]):
        rows = [("preserve", "low", [1, 2, 3], None), ("gap", "high", [], vector)]
        monkeypatch.setattr(audit, "plan", lambda _, rows=rows: rows)
        with pytest.raises(ValueError, match="Duplicate input"):
            audit.audit_case(case)


def test_targeted_probe_expectation_checked_against_source(audit, monkeypatch):
    case = audit.CASES["transfer-currency"]
    rows = [("amount", "low", [1, 2, 3], ("-4", "$-4"))]
    monkeypatch.setattr(audit, "plan", lambda _: rows)
    with pytest.raises(ValueError, match="reference failed"):
        audit.audit_case(case)
