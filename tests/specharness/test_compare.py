import io
import json
from urllib.error import HTTPError

import pytest

from specharness import compare


def case(name):
    return {"id": name, **{arm: f"{name}-{arm}" for arm in compare.ARMS}}


def session(sid, role, cost, status="success", *, requested=None, reason=None, success=True):
    step = {
        "index": 1,
        "route": role,
        "status": "completed" if success else "failed",
        "reason": reason or f"explicit {role} route",
        "calls": [{"role": "weak" if role == "review" else role}],
        "cost_usd": cost,
        "accepted_segments": 1 if role == "review" else 0,
        "reviewed_segments": 2 if role == "review" else 0,
    }
    if role == "review":
        step["calls"].append({"role": "strong", "phase": "review"})
    if requested:
        step["requested_route"] = requested
    return {"id": sid, "status": status, "steps": [step]}


def fixture(case_names):
    manifest = {"cases": [case(name) for name in case_names]}
    sessions = {}
    for row in manifest["cases"]:
        for arm, role, price in (
            ("weak_only", "weak", 1.0),
            ("adaptive", "review", 3.0),
            ("strong_only", "strong", 4.0),
        ):
            sid = row[arm]
            sessions[sid] = session(
                sid, role, price, requested="auto" if role == "review" else role
            )
    return manifest, sessions


def test_exact_pairs_only_for_success_and_cost():
    manifest, sessions = fixture(("both", "unpriced", "not_done", "missing"))
    sessions["both-adaptive"]["status"] = "failed"
    sessions["unpriced-adaptive"]["steps"][0]["cost_usd"] = None
    sessions["not_done-strong_only"]["status"] = "open"
    del sessions["missing-strong_only"]
    report = compare.compare(manifest, sessions.get)
    group = report["groups"]["adaptive"]
    assert group["task_success_rate"] == 0.75
    assert group["acceptance_rate"] == 0.5
    assert group["avg_priced_step_cost_usd"] == 3
    assert group["unpriced_steps"] == 1
    assert group["price_coverage"] == 0.75
    reference = report["groups"]["strong_only"]
    assert reference["valid_tasks"] == 3
    assert reference["open_tasks"] == 1 and reference["labeled_tasks"] == 2
    assert reference["task_success_rate"] == 1
    diff = report["paired_vs_strong"]["adaptive"]
    assert diff["success_case_ids"] == ["both", "unpriced"]
    assert diff["success_rate_delta"] == -0.5
    assert diff["cost_case_ids"] == ["both"]
    assert diff["cost_savings_usd"] == 1 and diff["cost_savings_rate"] == 0.25
    assert diff["avg_step_cost_delta_usd"] == -1
    assert "Session not found." in compare.render(report)
    assert "No outcome recorded yet." in compare.render(report)


def test_zero_price_unknown_cost_and_missing_counts_remain_distinct():
    manifest, sessions = fixture(("zero",))
    sessions["zero-strong_only"]["steps"][0]["cost_usd"] = 0
    sessions["zero-weak_only"]["steps"][0]["cost_usd"] = None
    sessions["zero-adaptive"]["steps"][0]["reviewed_segments"] = None
    report = compare.compare(manifest, sessions.get)
    assert report["groups"]["weak_only"]["avg_priced_step_cost_usd"] is None
    assert report["groups"]["strong_only"]["avg_priced_step_cost_usd"] == 0
    assert report["groups"]["adaptive"]["acceptance_rate"] is None
    assert report["groups"]["weak_only"]["acceptance_rate"] is None
    assert report["paired_vs_strong"]["weak_only"]["cost_savings_usd"] is None
    assert report["paired_vs_strong"]["adaptive"]["cost_savings_usd"] == -3
    assert report["paired_vs_strong"]["adaptive"]["cost_savings_rate"] is None


def test_task_unit_cost_includes_failed_attempts_and_speedup_uses_host_time():
    manifest, sessions = fixture(("pass", "fail", "unmeasured"))
    sessions["fail-adaptive"]["status"] = "failed"
    for case_name in ("pass", "fail"):
        sessions[f"{case_name}-adaptive"]["elapsed_ms"] = 1000
        sessions[f"{case_name}-strong_only"]["elapsed_ms"] = 1500
    sessions["unmeasured-strong_only"]["elapsed_ms"] = 5000
    paired = compare.compare(manifest, sessions.get)["paired_vs_strong"]["adaptive"]
    assert paired["success_rate_delta"] == pytest.approx(-1 / 3)
    assert paired["arm_cost_per_success_usd"] == 4.5
    assert paired["strong_cost_per_success_usd"] == 4
    assert paired["cost_savings_rate"] == pytest.approx(0.25)
    assert paired["cost_per_success_reduction_rate"] == pytest.approx(-0.125)
    assert paired["elapsed_case_ids"] == ["pass", "fail"]
    assert paired["arm_mean_elapsed_ms"] == 1000
    assert paired["strong_mean_elapsed_ms"] == 1500
    assert paired["mean_elapsed_reduction_rate"] == pytest.approx(1 / 3)
    assert paired["speedup"] == 1.5


def test_lab_targets_use_complete_live_pairs_and_include_failed_trials():
    names = tuple(str(number) for number in range(50))
    manifest, sessions = fixture(names)
    for number, name in enumerate(names):
        adaptive = sessions[f"{name}-adaptive"]
        adaptive.update(status="success" if number < 43 else "failed", elapsed_ms=730)
        adaptive["steps"][0]["cost_usd"] = 0.85656
        sessions[f"{name}-strong_only"]["elapsed_ms"] = 1000
    report = compare.compare(manifest, sessions.get)
    lab = report["lab_targets"]
    assert lab["status"] == "passed"
    assert lab["baseline"] == "strong_only"
    assert lab["measured"] == pytest.approx(lab["targets"])
    assert all(lab["checks"].values())
    assert report["adaptive_goal"]["status"] == "failed"
    assert compare.compare(manifest, sessions.get, "demo")["lab_targets"] == {
        **lab,
        "status": "not_applicable",
        "checks": None,
    }

    sessions["0-adaptive"]["elapsed_ms"] = None
    assert compare.compare(manifest, sessions.get)["lab_targets"]["status"] == "incomplete"


@pytest.mark.parametrize(
    "outcome,timed,expected_status,exit_code",
    [
        ("success", True, "passed", 0),
        ("failed", True, "failed", 1),
        ("success", False, "incomplete", 1),
    ],
)
def test_improvement_gate_on_complete_pairs(
    tmp_path, monkeypatch, capsys, outcome, timed, expected_status, exit_code
):
    manifest, sessions = fixture(("one", "two"))
    sessions["one-adaptive"]["status"] = outcome
    for name in ("one", "two"):
        sessions[f"{name}-adaptive"]["steps"][0]["cost_usd"] = 1
        sessions[f"{name}-adaptive"]["elapsed_ms"] = 1000 if timed else None
        sessions[f"{name}-strong_only"]["elapsed_ms"] = 2000
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(compare, "get_session", lambda _base, _scope, sid: sessions[sid])
    assert compare.main([str(path), "--json", "--require-improvement"]) == exit_code
    goal = json.loads(capsys.readouterr().out)["adaptive_goal"]
    assert goal["status"] == expected_status
    if timed:
        assert goal["checks"]["success_rate_preserved"] == (outcome == "success")
        assert goal["checks"]["lower_cost_per_success"] and goal["checks"]["faster_end_to_end"]


def test_classify_actual_policy_for_old_new_and_failed_sessions():
    manifest, sessions = fixture(("old", "failed", "incorrect"))
    for arm in compare.ARMS:
        step = sessions["old-" + arm]["steps"][0]
        del step["requested_route"]
        if arm == "adaptive":
            step["reason"] = "review boundary"
        bad = sessions["failed-" + arm]
        bad["steps"][0].update(status="failed", reason="模型调用或验收失败")
        bad["status"] = "failed"
    # A cheap-only trajectory is a valid adaptive run when the requested policy was auto.
    sid = "incorrect-adaptive"
    sessions[sid] = session(sid, "weak", 1, requested="auto", reason="read-only step")
    sessions["incorrect-weak_only"]["steps"][0]["calls"].append({"role": "strong"})
    sessions["incorrect-strong_only"]["steps"][0]["requested_route"] = "auto"
    report = compare.compare(manifest, sessions.get)
    assert report["groups"]["weak_only"]["excluded_tasks"] == 1
    assert report["groups"]["strong_only"]["excluded_tasks"] == 1
    assert report["groups"]["adaptive"]["excluded_tasks"] == 0
    assert report["paired_vs_strong"]["adaptive"]["success_pairs"] == 2
    del sessions["failed-weak_only"]["steps"][0]["requested_route"]
    sessions["old-adaptive"]["steps"][0]["reason"] = "explicit review route"
    report = compare.compare(manifest, sessions.get)
    assert "显式强制" in report["cases"][0]["arms"]["adaptive"]["issue"]
    display = compare.render(report)
    assert "forced a route" in display and "verifiable route" in display
    assert display.isascii()
    assert "核验" in report["cases"][1]["arms"]["weak_only"]["issue"]
    sessions["failed-weak_only"]["steps"].extend(sessions["old-weak_only"]["steps"])
    mixed = compare.compare(manifest, sessions.get)
    assert "核验" in mixed["cases"][1]["arms"]["weak_only"]["issue"]


def test_case_duplicate_or_reused_session_rejected_before_fetch():
    a, b = case("a"), case("b")
    b["adaptive"] = a["weak_only"]
    for rows in ([a, a], [a, b]):
        with pytest.raises(ValueError, match="Duplicate"):
            compare.compare({"cases": rows}, lambda _: pytest.fail("requested invalid manifest"))


def test_cli_escapes_id_and_only_reads_existing_sessions(tmp_path, monkeypatch, capsys):
    manifest = {"cases": [{"id": "fix", "weak_only": "x /?中", "strong_only": "missing"}]}
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(manifest), encoding="utf-8-sig")
    requested = []

    def fake_open(url, timeout):
        requested.append(url)
        if "/missing?" in url:
            raise HTTPError(url, 404, "Not Found", {}, None)
        return io.BytesIO(json.dumps(session("x /?中", "weak", 1)).encode())

    monkeypatch.setattr(compare, "urlopen", fake_open)
    assert (
        compare.main(
            [str(path), "--base-url", "http://localhost:18181", "--scope", "demo", "--json"]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert requested == [
        "http://localhost:18181/api/sessions/x%20%2F%3F%E4%B8%AD?scope=demo",
        "http://localhost:18181/api/sessions/missing?scope=demo",
    ]
    assert report["scope"] == "demo"
    assert report["groups"]["adaptive"]["excluded_tasks"] == 1
    assert report["groups"]["weak_only"]["valid_tasks"] == 1
