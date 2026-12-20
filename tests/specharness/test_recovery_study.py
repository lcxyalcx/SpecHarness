"""Offline paired workflow including edits, approvals, restore and hidden grading."""

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCHMARK))
    return importlib.import_module("run_recovery_study")


def test_historical_subject_constrains_ancestor_inputs(runner):
    repo = importlib.import_module("run_repo_recovery")
    import ast
    import types

    # Execute the adapter in isolation, replacing the repository import with a
    # stub that must not be reached on inputs outside the task contract.
    module = types.ModuleType("adapter")
    tree = ast.parse(repo.SCOPES)
    tree.body = [node for node in tree.body if getattr(node, "module", "") != "core.verification"]
    exec(compile(tree, "subject.py", "exec"), module.__dict__)
    for value in ("pytest:0:pytest.ini", "pytest:4:pytest.ini", "pytest:1:../pytest.ini"):
        with pytest.raises(ValueError):
            module.apply(value)


def test_archived_studies_rebuild_from_paired_rows(runner):
    report = importlib.import_module("report_recovery_study")
    repo = importlib.import_module("run_repo_recovery")
    engineering = importlib.import_module("run_engineering_study")
    adaptive = importlib.import_module("run_adaptive_study")
    for catalog in (
        runner.SYNTHETIC,
        repo.CATALOG,
        engineering.LEGACY,
        engineering.CATALOG,
        adaptive.CATALOG,
    ):
        folder = BENCHMARK / "recorded" / catalog.suite
        result = report.summarize(folder, catalog=catalog)
        assert result["complete"] and result["paired_trials"] == 4 * len(catalog.cases)
        assert result == json.loads((folder / "report.json").read_text(encoding="utf8"))
        assert report.markdown(result) == (folder / "report.md").read_text(encoding="utf8")


def test_all_pipeline_fixtures_have_distinct_holdouts_and_valid_answers(runner, tmp_path):
    catalog = runner.SYNTHETIC
    assert len(catalog.cases) >= 12
    assert catalog.cases.keys() == catalog.hidden.keys()
    reference = {
        # These two complete solutions are deliberately absent from the scripts.
        "path-root": ("value.strip('/')", "value.partition('/')[0]"),
        "voucher-tiers": ("max(0, value)", "value // 25"),
    }
    for cid, case in catalog.cases.items():
        public = [case.smoke, *case.checks]
        if case.counterexample:
            public.append(case.counterexample)
        assert not {v for v, _ in public}.intersection(v for v, _ in catalog.hidden[cid])
        answers = reference.get(cid) or tuple(
            new or old for new, old in zip(case.alternatives, case.attempts[0], strict=True)
        )
        if not any(case.alternatives) and cid not in reference:
            answers = case.attempts[-1]
        root = tmp_path / cid
        project = root / "trial"
        project.mkdir(parents=True)
        (project / "subject.py").write_text(case.files["subject.py"], encoding="utf-8")
        for name, expression in zip(case.modules, answers, strict=True):
            (project / f"{name}.py").write_text(
                f"def apply(value):\n    return {expression}\n", encoding="utf-8"
            )
        expected = [*public, *catalog.hidden[cid]]
        check = runner._grade(root, project, expected)
        assert check["hidden_run"] == check["hidden_passed"] == len(expected), cid


def test_cli_runs_matched_scripted_stalls_with_no_endpoint(runner, tmp_path, monkeypatch):
    def no_requests(*args, **kwargs):
        pytest.fail("Offline study must not contact a model endpoint")

    monkeypatch.setattr("httpx.post", no_requests)
    out = tmp_path / "study"
    assert runner.main([str(out), "--cases", "ticket-bucket"]) == 0
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    assert plan["source"] == "scripted" and plan["arms"] == list("FGHI")
    raw = (out / "runs.jsonl").read_text(encoding="utf-8")
    assert "oldString" not in raw and "return 'money'" not in raw and "test_existing" not in raw
    rows = {r["arm"]: r for r in map(json.loads, raw.splitlines())}
    f, g, h, i = (rows[a] for a in "FGHI")
    assert f["no_edit_repairs"] == 2 and f["actions"]["suite"] == 3
    assert g["no_edit_repairs"] == 1 and g["actions"]["suite"] == 1
    assert g["handoff"] and not g["declared"] and not f["declared"]
    assert h["diagnoses"] == i["diagnoses"] == 1 and h["plans"] == 0 and i["plans"] == 1
    assert h["declared"] and i["declared"]
    for row in rows.values():
        assert row["interventions"]["allowed"] == sum(row["actions"].values())
        assert (row["hidden_passed"] == row["hidden_run"]) == row["declared"]
    with pytest.raises(FileExistsError):
        runner.main([str(out), "--cases", "ticket-bucket"])


def test_restored_input_reaches_external_judge(runner):
    row = runner.trial("invoice-credit", "I")
    assert row["progress"] == ["regressed", "resolved"]
    assert row["restores"] == row["actions"]["restore"] == 1
    assert row["declared"] and row["hidden_run"] == row["hidden_passed"]


def test_success_claim_does_not_determine_hidden_result(runner):
    row = runner.trial("voucher-tiers", "I")
    assert row["declared"] and row["hidden_run"] > row["hidden_passed"]


def test_broken_script_is_not_counted_as_a_failed_repair(runner, monkeypatch):
    script = importlib.import_module("scripted_recovery")
    monkeypatch.setattr(script, "_checks", lambda case, request: [])
    with pytest.raises(ValueError, match="did not exercise"):
        runner.trial("stock-cartons", "G")


@pytest.mark.parametrize(
    "args",
    [
        ["--config", "not-a-file"],
        ["--budget-usd", "1"],
        ["--live", "--budget-usd", "1", "--config", "not-a-file"],
        ["--live", "--cases", "mail-alias", "--config", "not-a-file"],
        ["--live", "--cases", "mail-alias", "--budget-usd", "1"],
    ],
)
def test_paid_study_requires_explicit_inputs(runner, tmp_path, args):
    with pytest.raises(SystemExit) as error:
        runner.main([str(tmp_path / "not-created"), *args])
    assert error.value.code == 2 and not (tmp_path / "not-created").exists()


def test_interactive_stop_drains_pending_chat_without_answering_twice(runner):
    live = SimpleNamespace(stop=None)
    stops, reviews = [], []
    waiting = {"status": "waiting", "events": [{"text": "an edit"}]}
    stream = iter(
        [
            waiting,
            waiting,
            {"status": "idle", "accounting_pending": True},
            {"status": "idle", "accounting_pending": False},
        ]
    )
    chats = SimpleNamespace(detail=lambda sid: next(stream), stop=stops.append)

    def decline(text, case):
        reviews.append(text)
        live.stop = "cancelled"
        return None

    final, actions = runner._wait(chats, "local", None, live, decline)
    assert not any(actions.values()) and not final["accounting_pending"]
    assert reviews == ["an edit"] and stops == ["local"]


def test_rejects_unexpected_files_and_approval_target(runner):
    case = runner.SYNTHETIC.cases["mail-alias"]
    assert runner._permission("修改 test_smoke.py", case) is None
    assert runner._permission("恢复检查点 ../mail_route.py", case) is None
    assert runner._permission("恢复检查点 mail_route.py", case) == "restore"
    unsafe = SimpleNamespace(files={"../outside.py": ""})
    with pytest.raises(ValueError, match="inside the trial project"):
        runner.trial("bad-path", "F", catalog=SimpleNamespace(cases={"bad-path": unsafe}))
