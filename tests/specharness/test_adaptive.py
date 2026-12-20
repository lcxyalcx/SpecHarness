"""Adaptive depth is a host decision. Project and generated text cannot opt out."""

from types import SimpleNamespace

import pytest

from specharness.adaptive import decide, level_for


@pytest.mark.parametrize(
    ("prompt", "signal"),
    [
        ("Migrate settings without breaking compatibility", "scope"),
        ("跨模块修改两个入口", "scope"),
        ("修复支付逻辑", "sensitive"),
        ("Update authentication", "sensitive"),
        ("IF supplied, use the value, otherwise raise", "compound"),
        ("若缺省则使用默认值，否则按原值返回", "compound"),
        ("Rename a local variable", "simple"),
    ],
)
def test_risk_signals_and_current_patch(prompt, signal):
    state = dict(
        adaptive={"preference": "balanced"},
        items=[dict(id="AC1", text="Apply change")],
        repairs=0,
        mode="independent",
        source="model",
    )
    report = SimpleNamespace(
        before={"old.py": b"a"},
        checkpoint={"old.py": b"b", "tests/test_it.py": b"c"},
        summary={"suite_counts": {"skipped": 0}},
    )
    scenarios = {"AC1": [dict(check_code=f"assert double({n}) == {2 * n}") for n in (1, 2)]}
    result = decide(prompt, state, scenarios, report)
    assert result["reasons"] == [signal]
    assert result["level"] == ("base" if signal == "simple" else "coverage")
    # The request didn't mention multiple files. The actual edit did.
    report.checkpoint["new.py"] = b"d"
    state["adaptive"]["preference"] = "cost"
    result = decide(prompt, state, scenarios, report)
    assert result["level"] == "coverage" and "files" in result["reasons"]
    scenarios["AC1"][1] = dict(check_code="assert double(+1) == 2")
    assert "sparse" in decide(prompt, state, scenarios, report)["reasons"]


@pytest.mark.parametrize("reason", ["criteria", "compound", "skipped"])
def test_cost_can_reduce_but_never_skip_medium_risk_checks(reason):
    assert level_for("balanced", [reason, "fix"]) == "coverage"
    assert level_for("cost", [reason]) == "challenge"
    assert level_for("cost", [reason, "fallback"]) == "coverage"


@pytest.mark.parametrize(
    ("preference", "reasons"),
    [
        ("custom", ["fix"]),
        ("quality", ["fix"]),
        ("cost", ["quality"]),
        ("balanced", []),
        ("balanced", ["simple", "files"]),
        ("balanced", ["scope", "scope"]),
        ("balanced", ["unknown"]),
        ("cost", [42]),
    ],
)
def test_invalid_decisions_fail_closed(preference, reasons):
    with pytest.raises(ValueError):
        level_for(preference, reasons)
