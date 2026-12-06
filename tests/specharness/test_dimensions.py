import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
sys.path.insert(0, str(BENCH))

from dimensions import arm_report, profile  # noqa: E402


def step(reason, status, kind):
    return {"reason": reason, "status": status, "route": "strong", "segments": [{"kind": kind}]}


def trial(success, public, recovery):
    row = {
        "session_id": "s",
        "elapsed_s": 10,
        "detail": {
            "steps": [
                {"route": "weak", "reason": "draft", "status": "completed", "segments": []},
                *recovery,
            ]
        },
    }
    counters = {
        "success": success,
        "public_terminal_pass": public,
        "hidden_run": 2,
        "hidden_passed": 2 if success else 1,
        "regression_run": 4,
        "regression_passed": 4,
        "cost_units": 20_000_000,
    }
    view = profile(row, counters)
    return {"arm": "adaptive", "case": "packaging-1316", "round": 1, "profile": view}


def test_public_pass_without_hidden_completion_is_not_collapsed():
    view = trial(0, 1, [])["profile"]
    assert view["public_only"] == 1 and view["hidden_full"] == 0 and view["success"] == 0


def test_recovery_stop_without_a_tool_is_separate_from_a_later_edit():
    closed = trial(0, 0, [step("workspace postcheck recovery", "failed", "text")])["profile"]
    assert closed["recovery_closed_without_action"] == 1 and closed["recovery_acted"] == 0
    both = trial(
        0,
        0,
        [
            step("workspace postcheck recovery", "completed", "tool_call"),
            step("workspace postcheck recovery", "failed", "text"),
        ],
    )["profile"]
    assert both["recovery_acted"] == 1 and both["recovery_closed_without_action"] == 0


def test_cost_per_success_uses_only_primary_successes():
    report = arm_report([trial(1, 1, []), trial(0, 1, [])])
    assert report["success"] == 1 and report["public_only"] == 1
    assert report["usd"] == 4 and report["usd_per_success"] == 4
