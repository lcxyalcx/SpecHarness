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


def test_thirty_distinct_source_tasks_reproduce_and_pass_reference(audit):
    cases = audit.CASES
    assert len(cases) == len({(c.path, c.symbol) for c in cases.values()}) == 30
    assert sum(c.origin != "reconstruction" for c in cases.values()) == 18
    assert sum(audit.audit_case(c) for c in cases.values()) == 204


def test_probe_cannot_repeat_a_hidden_input_with_a_new_answer(audit):
    case = next(iter(audit.CASES.values()))
    with pytest.raises(ValueError, match="Duplicate input"):
        audit.audit_case(replace(case, probe=(case.hidden[0][0], "different")))
