"""Matched recovery accounting and locally mocked, budgeted live calls."""

import importlib
import json
import subprocess
from pathlib import Path

import httpx
import pytest

from specharness import native_chat
from specharness.config import Settings

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"


@pytest.fixture
def report(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCHMARK))
    return importlib.import_module("report_recovery_study")


@pytest.fixture
def config(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    settings = Settings(tmp_path).read()
    for role in ("weak", "strong"):
        settings[role].update(
            model=f"private-{role}",
            input_price=1,
            output_price=2,
            base_url="http://127.0.0.1:9/ignored",
            key_env="LOCAL_STUDY_TEST",
        )
    monkeypatch.setenv("LOCAL_STUDY_TEST", "synthetic-credential")
    path.write_text(json.dumps(settings), encoding="utf-8")
    return path


def _record(folder, plan, rows):
    (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (folder / "runs.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )


def _rows(report):
    plan = report.manifest(["stock-cartons", "ticket-bucket"], ["F", "G", "H", "I"], 2)
    rows = []
    for n, c, a in plan["schedule"]:
        claim = a != "G"
        hidden = a == "I" or n == 1
        count = len(report.HIDDEN[c])
        charge = 0.0000072
        call = dict(role="weak", phase="draft", input_tokens=10, output_tokens=2, cost_usd=charge)
        rows.append(
            dict(
                round=n,
                case=c,
                arm=a,
                source="scripted",
                phase="complete" if claim else "incomplete",
                declared=claim,
                hidden_run=count,
                hidden_passed=count if hidden else count - 1,
                suite="passed",
                repairs=0,
                no_edit_repairs=0,
                diagnoses=0,
                plans=0,
                handoff=False,
                restores=0,
                stalls=0,
                elapsed_s=n,
                judge_s=0.5,
                cost_usd=charge,
                calls=[call],
                actions=dict(edit=1, restore=0, baseline=1, independent=1, suite=1),
                blocked=0,
                interventions=dict(complete=True, allowed=4, denied=0, interrupted=0),
            )
        )
    return plan, rows


def test_matched_recovery_comparisons(report, tmp_path):
    plan, rows = _rows(report)
    assert [r["arm"] for r in rows[::4]] == ["F", "G", "G", "H"]
    _record(tmp_path, plan, rows)
    result = report.write_report(tmp_path)
    assert result["paired_trials"] == result["recorded"] == 16
    assert result["contrasts"]["F to I"] == dict(gained=2, lost=0, both=2, neither=0, extra_calls=0)
    f, g = result["groups"]["F"], result["groups"]["G"]
    assert f["true_successes"] == g["withheld_passes"] == 2
    assert f["false_completion_rate"] == 0.5 and g["false_completion_rate"] is None
    assert f["p95_elapsed_s"] == 2 and f["mean_elapsed_s"] == 1.5
    assert g["cost_per_effective_delivery_usd"] is None and g["no_edit_repair_rate"] is None
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == report.markdown(result)


@pytest.mark.parametrize(
    "error", ["missing", "duplicate", "hidden", "policy", "nonsense", "charge", "fixture"]
)
def test_invalid_recovery_rows_rejected(report, tmp_path, error):
    plan, rows = _rows(report)
    if error == "missing":
        rows.pop()
    elif error == "duplicate":
        rows[3] = rows[2]
    elif error == "policy":
        rows[0]["diagnoses"] = 1
    elif error == "nonsense":
        rows[0]["no_edit_repairs"] = 1
    elif error == "charge":
        rows[1]["calls"][0]["cost_usd"] = 0
    elif error == "hidden":
        rows[0]["hidden_run"] = 0
    else:
        plan["fixture_sha256"][rows[0]["case"]] = "changed"
    _record(tmp_path, plan, rows)
    with pytest.raises(ValueError):
        report.summarize(tmp_path)


def test_live_fixture_whitelist_and_grammar(report, config, tmp_path):
    adapter = importlib.import_module("recovery_live")
    limits = importlib.import_module("coverage_live")
    coding = importlib.import_module("delivery_cases")
    live = adapter.Live(config, "1")
    for cid, case in report.CASES.items():
        project = tmp_path / cid
        project.mkdir()
        for name, text in case.files.items():
            (project / name).write_text(text, encoding="utf-8")
        live.verify_project(project, case)
        for pair in (*case.attempts, case.alternatives):
            for expr in pair:
                if expr:
                    limits.check_subject(
                        coding.implementation(expr), max_multiplier=live.max_multiplier
                    )
        for example in (case.smoke, *case.checks, case.counterexample, *report.HIDDEN[cid]):
            if example:
                limits.check_test(coding.assertion(example))
    assert "LOCAL_STUDY_TEST" not in limits.child_environment()
    case = report.CASES["stock-cartons"]
    project = tmp_path / "stock-cartons"
    live.begin({})
    with live.guard(project, case):
        for path in ("subject.py", "test_smoke.py", "../stock_limit.py", "stock_limit.py"):
            args = dict(path=path, oldString="abs(value)", newString="open('x')")
            with pytest.raises(ValueError):
                native_chat.execute("edit", args, project, None, None, None)
        with pytest.raises(ValueError):
            native_chat.execute("run_tests", {}, project, None, None, None)
        assert live.blocked == 5
    assert not live.editable
    (project / "test_smoke.py").write_text("pass\n", encoding="utf-8")
    with pytest.raises(ValueError):
        live.verify_project(project, case)


def test_mocked_paired_calls_with_external_checks(report, config, tmp_path, monkeypatch):
    runner = importlib.import_module("run_recovery_study")
    adapter = importlib.import_module("recovery_live")
    script = importlib.import_module("scripted_recovery")
    received = []
    cid = "ticket-bucket"

    def reply(url, *, content, headers, **kwargs):
        assert headers["Authorization"] == "Bearer synthetic-credential"
        assert kwargs["follow_redirects"] is kwargs["trust_env"] is False
        assert b"synthetic-credential" not in content
        data = json.loads(content)
        assert data["max_completion_tokens"] <= 4096
        role = data["model"].split("-")[-1]
        received.append(role)
        answer = script.scripted_provider(report.CASES[cid])(role, data)
        return httpx.Response(200, json=answer, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", reply)
    folder = tmp_path / "mock"
    result = runner.run(folder, [cid], arms=["F", "H"], live=adapter.Live(config, "2"))
    assert result["complete"] and result["paired_trials"] == 2
    raw = (folder / "runs.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in raw.splitlines()]
    assert len(received) == sum(len(r["calls"]) for r in rows)
    assert result["settled_usd"] == pytest.approx(sum(r["cost_usd"] for r in rows))
    assert not any(r["blocked"] for r in rows)
    assert result["groups"]["H"]["diagnoses"] >= 1
    for path in folder.iterdir():
        text = path.read_text(encoding="utf-8")
        assert all(s not in text for s in ("synthetic-credential", "127.0.0.1", "private-weak"))
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    plan["stop_reason"] = "budget"
    _record(folder, plan, rows[:1])
    partial = report.summarize(folder)
    assert partial["recorded"] == 1 and not partial["groups"]
    assert partial["settled_usd"] == result["settled_usd"]


def test_judge_timeout_keeps_pairs_and_billed_calls(report, config, tmp_path, monkeypatch):
    runner = importlib.import_module("run_recovery_study")
    script = importlib.import_module("scripted_recovery")
    cid = "stock-cartons"
    live = runner.Live(config, "2")
    grade = live.grade

    def timeout_on_second_round(*args):
        if live.identity["round"] == 2:
            raise subprocess.TimeoutExpired("judge", 15)
        return grade(*args)

    def reply(url, *, content, **kwargs):
        req = json.loads(content)
        answer = script.scripted_provider(report.CASES[cid])(req["model"].split("-")[-1], req)
        return httpx.Response(200, json=answer, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", reply)
    monkeypatch.setattr(live, "grade", timeout_on_second_round)
    folder = tmp_path / "interrupted"
    result = runner.run(folder, [cid], arms=["F", "I"], rounds=2, live=live)
    assert not result["complete"] and result["stop_reason"] == "judge_failed"
    assert result["recorded"] == result["paired_trials"] == 2
    rows = (folder / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    assert result["settled_usd"] > sum(json.loads(row)["cost_usd"] for row in rows)
    assert result["settled_usd"] == pytest.approx(float(live.spent))
    assert report.summarize(folder) == result


@pytest.mark.parametrize("reason", ["budget", "unsettled"])
def test_incomplete_live_trials_keep_reservations(report, config, tmp_path, monkeypatch, reason):
    runner = importlib.import_module("run_recovery_study")
    adapter = importlib.import_module("recovery_live")
    sent = []

    def fake(url, **kwargs):
        sent.append(url)
        return httpx.Response(200, json={}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake)
    live = adapter.Live(config, "1" if reason == "unsettled" else "0.000001")
    result = runner.run(tmp_path / "stopped", ["stock-cartons"], arms=["F", "I"], live=live)
    assert result["stop_reason"] == reason
    assert not result["complete"] and result["groups"] == {}
    assert len(sent) == int(reason != "budget")
    assert bool(result["unresolved_upper_usd"]) == (reason == "unsettled")


@pytest.mark.parametrize("deny", [False, True])
def test_live_engineering_with_mock_http_and_individual_challenge_approval(
    report, config, monkeypatch, tmp_path, deny
):
    eng = importlib.import_module("run_engineering_study")
    adapter = importlib.import_module("recovery_live")
    cid = "wb-read-pages"
    case = eng.CASES[cid]
    asked = []
    designs = []

    def review(text):
        asked.append(text)
        return not deny or "运行交付前独立反例。" not in text

    def send(url, *, content, **kwargs):
        data = json.loads(content)
        if (
            data.get("response_format", {}).get("json_schema", {}).get("name")
            == "delivery_challenge"
        ):
            assert "tools" not in data
            assert "from subject import apply" in data["messages"][0]["content"]
            designs.append(json.loads(data["messages"][1]["content"]))
        response = eng._provider(case, eng._message)(data["model"].split("-")[-1], data)
        return httpx.Response(200, json=response, request=httpx.Request("POST", url))

    monkeypatch.setattr(adapter, "_interactive", lambda: True)
    monkeypatch.setattr(adapter, "_review", review)
    monkeypatch.setattr(httpx, "post", send)
    folder = tmp_path / "mock-engineering"
    result = eng.runner.run(
        folder,
        [cid],
        arms=["F", "J"],
        live=adapter.HistoricalLive(config, "2"),
        catalog=eng.LEGACY,
        trial_fn=eng.trial,
    )
    assert result == report.summarize(folder, catalog=eng.LEGACY)
    assert result["settled_usd"] > 0 and result["complete"] is not deny
    assert len(designs) == 1 and set(designs[0]) == {"task", "criteria", "examples"}
    assert not any(x in json.dumps(designs) for x, _ in case.hidden)
    if deny:
        assert result["stop_reason"] == "approval_denied"
        assert "运行交付前独立反例。" in asked[-1]
        assert result["recorded"] == 1 and not result["paired_trials"]
    else:
        assert result["groups"]["F"]["false_completions"] == 1
        assert result["groups"]["J"]["recovered_after_challenge"] == 1
        assert result["groups"]["J"]["actions"]["challenge"] == 2
        assert result["contrasts"]["F to J"]["gained"] == 1
        assert len(asked) == sum(g["action_count"] for g in result["groups"].values()) + 2
        assert "manual approval" in report.markdown(result)


def test_engineering_report_rejects_stale_or_missing_proof(report):
    row = {
        "challenge_status": "passed",
        "probe_runs": [[[0, "failed"], [1, "passed"]]],
        "actions": {"challenge": 2},
        "repairs": 1,
        "declared": True,
    }
    report._validate_probes(row)
    for change in [
        dict(repairs=2),
        dict(probe_runs=[]),
        dict(actions={}),
        dict(probe_runs=[[[0, "failed"], [1, "skipped"]]]),
    ]:
        with pytest.raises(ValueError):
            report._validate_probes({**row, **change})


def test_live_coverage_pilot_uses_independent_context_and_settled_calls(
    report, config, monkeypatch, tmp_path
):
    eng = importlib.import_module("run_engineering_study")
    adapter = importlib.import_module("recovery_live")
    cid = "wb-runner-selector"
    case = eng.CASES[cid]
    plans, targets = [], []

    def send(url, *, content, **kwargs):
        data = json.loads(content)
        name = data.get("response_format", {}).get("json_schema", {}).get("name")
        if name in {"requirement_coverage", "delivery_challenge"}:
            assert "tools" not in data and len(data["messages"]) == 2
            payload = json.loads(data["messages"][1]["content"])
            assert not any(x in json.dumps(payload) for x, _ in case.hidden)
            if name == "requirement_coverage":
                assert set(payload) == {"task", "criteria", "examples"}
                plans.append(payload)
            elif "targets" in payload:
                targets.append(payload["targets"])
        response = eng._provider(case, eng._message)(data["model"].split("-")[-1], data)
        return httpx.Response(200, json=response, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", send)
    monkeypatch.setattr(adapter, "_interactive", lambda: True)
    monkeypatch.setattr(adapter, "_review", lambda _: True)
    folder = tmp_path / "pilot"
    opts = [str(folder), "--live", "--cases", cid, "--config", str(config), "--budget-usd"]
    assert eng.main([*opts, "2"]) == 0
    result = report.summarize(folder, catalog=eng.CATALOG)
    assert result["source"] == "live" and result["settled_usd"] > 0
    assert result["arms"] == list("FKLM")
    assert result["paired_trials"] == 4 and result["calibration"]["advice"] == "pilot_only"
    assert result["groups"]["K"]["false_completions"] == 1
    assert result["groups"]["M"]["coverage"]["passed_gaps"] == 2
    assert len(plans) == len(targets) == 2
    assert plans[0] == plans[1] and targets[0] == targets[1]
    assert eng.main([str(tmp_path / "stopped"), *opts[1:], "0.000001"]) == 1
    halted = report.summarize(tmp_path / "stopped", catalog=eng.CATALOG)
    assert halted["stop_reason"] == "budget" and not halted["groups"]
    assert halted["calibration"]["candidate"] is None
    settings = json.loads(config.read_text(encoding="utf8"))
    settings["strong"]["input_price"] = 0
    config.write_text(json.dumps(settings), encoding="utf8")
    with pytest.raises(ValueError):
        eng.main([str(tmp_path / "no-price"), *opts[1:], "2"])
    assert not (tmp_path / "no-price").exists()


def test_repository_requires_terminal_and_individual_reviews(report, config, tmp_path, monkeypatch):
    adapter = importlib.import_module("recovery_live")
    repo = importlib.import_module("run_repo_recovery")
    case = repo.CASES["same-requirement"]
    project = tmp_path / "project"
    for name, source in case.files.items():
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source, encoding="utf-8")
    monkeypatch.setattr(adapter, "_interactive", lambda: False)
    with pytest.raises(ValueError, match="interactive"):
        adapter.HistoricalLive(config, "1")
    monkeypatch.setattr(adapter, "_interactive", lambda: True)
    history = []

    def approve(text):
        history.append(text)
        return len(history) < 3

    monkeypatch.setattr(adapter, "_review", approve)
    live = adapter.HistoricalLive(config, "1")
    live.begin({})
    with live.guard(project, case):
        with pytest.raises(ValueError):
            native_chat.execute(
                "edit",
                dict(path="subject.py", oldString="return", newString="abc"),
                project,
                None,
                None,
                None,
            )
        assert live.approval_policy("修改 core/recovery.py\n+line", case) == "edit"
        assert live.approval_policy("恢复检查点 core\\recovery.py\n-line", case) == "restore"
    assert live.grade(tmp_path, project, [("private-vector", "answer")]) is None
    assert len(history) == 3 and "private-vector" not in history[-1]
    assert live.stop == "approval_denied"
    assert not (tmp_path / "judge.py").exists()
    with pytest.raises(ValueError, match="halted"):
        live("weak", {})


@pytest.mark.parametrize("deny", [True, False])
def test_mocked_historical_replay_with_reviewed_project(
    report, config, tmp_path, monkeypatch, deny
):
    adapter = importlib.import_module("recovery_live")
    repo = importlib.import_module("run_repo_recovery")
    cid = "same-requirement"
    provider = repo._provider(repo.CASES[cid])
    asked = []

    def approve(preview):
        asked.append(preview)
        return not deny or not preview.startswith("修改 ")

    def reply(url, *, content, **kwargs):
        req = json.loads(content)
        answer = provider(req["model"].split("-")[-1], req)
        return httpx.Response(200, json=answer, request=httpx.Request("POST", url))

    monkeypatch.setattr(adapter, "_interactive", lambda: True)
    monkeypatch.setattr(adapter, "_review", approve)
    monkeypatch.setattr(httpx, "post", reply)
    folder = tmp_path / "real-code-mock"
    result = repo.runner.run(
        folder,
        [cid],
        arms=["F", "H"],
        live=adapter.HistoricalLive(config, "2"),
        catalog=repo.CATALOG,
        trial_fn=repo.trial,
    )
    assert result["suite"] == "recovery-repo-v1"
    assert result["settled_usd"] > 0
    assert result["complete"] is not deny
    if deny:
        assert result["stop_reason"] == "approval_denied" and not result["groups"]
        assert asked[-1].startswith("修改 ")
    else:
        assert result["groups"]["H"]["effective_deliveries"] == 1
        assert len(asked) == sum(g["action_count"] for g in result["groups"].values()) + 2
        assert "manual approval" in report.markdown(result)
    assert report.summarize(folder, catalog=repo.CATALOG) == result
    with pytest.raises(ValueError):
        report.summarize(folder)
