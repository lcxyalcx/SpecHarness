"""Exercise scenario design, a real unittest baseline and the host-owned verdict."""

import json
import threading
from types import SimpleNamespace

import pytest

from specharness import acceptance, challenge, independent_agent, native_chat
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
        policy="F",
        invalid=None,
        native=False,
        test_log=False,
        challenge=None,
    ):
        path = root / "subject.py"
        path.write_text(initial)
        if test_log:
            (root / "test_public.py").write_text(
                PROJECT + "\nfrom pathlib import Path\nPath('report.log').write_text('done')\n"
            )
        sid = app.chats.create(str(root))["id"]
        stopped = threading.Event()
        log = SimpleNamespace(designs=[], approvals=[], tasks=[], messages=[], states=[], advice=[])

        def provider(role, request):
            schema = request["response_format"]["json_schema"]["name"]
            if schema == "acceptance_plan":
                data = {"criteria": criteria}
            elif schema == "delivery_challenge":
                assert role == "strong" and "tools" not in request
                log.advice.append((schema, role, request))
                data = challenge
            elif schema.startswith("recovery_"):
                log.advice.append((schema, role, request))
                if schema == invalid:
                    data = {"cause": "", "claim_success": True}
                elif schema == "recovery_diagnosis":
                    data = dict(cause="special case", evidence="two fails", suggestion="remove it")
                else:
                    data = dict(approach="remove exception", steps=["use the same multiplier"])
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
            if native:
                native_chat.edit(
                    root,
                    {
                        "path": "subject.py",
                        "oldString": path.read_text(),
                        "newString": edits[attempt],
                    },
                    ask,
                    stopped,
                )
            else:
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
            recovery_policy=policy,
        )
        log.report = log.states[-1]
        log.final = path.read_text()
        return log

    yield invoke
    for store in app.stores.values():
        store.close()


PROBE = dict(
    id="AC1",
    source="from subject import twice\nself.assertEqual(twice(10), 20)",
    rationale="Doubling 10 must yield 20.",
)
EXTRA = {"tests": [PROBE], "question": ""}
PARTIAL = FIX.replace("return n * 2", "return n if n == 10 else n * 2")


@pytest.mark.parametrize("policy", ["J", "K"])
def test_challenge_reopens_delivery_and_reuses_exact_approved_script(run, policy):
    log = run(policy=policy, challenge=EXTRA, edits=(PARTIAL, FIX))
    state = log.report
    assert state["phase"] == "complete" and state["repairs"] == 1
    assert state["challenge"]["status"] == "passed"
    (case,) = state["challenge"]["cases"]
    assert [(r["attempt"], r["status"]) for r in case["runs"]] == [(0, "failed"), (1, "passed")]
    assert len(log.advice) == 1
    data = json.loads(log.advice[0][2]["messages"][1]["content"])
    assert set(data) == {"task", "criteria", "examples"} and len(data["examples"]["AC1"]) == 5
    assert PROBE["source"] not in log.tasks[0] and "test_probe1" in log.tasks[1]
    sources = [p.split("\n\n")[1:] for p in log.approvals if "交付前独立反例" in p]
    assert len(sources) == 2 and sources[0] == sources[1]
    assert all("test_probe1" not in p for p in log.approvals if "修改前" in p)


@pytest.mark.parametrize(
    "test",
    [
        {**PROBE, "id": "unknown"},
        {**PROBE, "source": NORMAL["source"]},
        {**PROBE, "source": "from subject import twice\nself.assertEqual(twice(+1), 90)"},
        {**PROBE, "source": NORMAL["source"].replace(", 2)", ", 90)")},
        {**PROBE, "source": "from subject import twice\nself.assertTrue(True)"},
        {**PROBE, "source": "from unknown import twice\nself.assertEqual(twice(10),20)"},
    ],
)
def test_untrusted_challenge_cannot_create_a_pass(run, test):
    state = run(policy="J", challenge={"tests": [test], "question": ""}).report
    assert state["phase"] == "incomplete" and state["challenge"]["reason"] == "design_failed"
    assert state["repairs"] == 0


@pytest.mark.parametrize(
    ("existing", "repeated"),
    [
        ("n = 10\nm = n\nself.assertEqual(twice(m), 20)", "+10"),
        ("self.assertRaises(ValueError, twice, -1)", "-1"),
        ("with self.assertRaises(ValueError):\n    twice(-1)", "-1"),
    ],
)
def test_challenge_rejects_the_original_input_even_with_a_new_expectation(existing, repeated):
    source = "from subject import twice\n" + existing
    independent_agent._validate_body(source)
    used = set(challenge._call_keys(source))
    wrong = f"from subject import twice\nself.assertEqual(twice({repeated}), 90)"
    with pytest.raises(ValueError, match="Duplicate challenge"):
        challenge._check_source(wrong, [source], used)
    fresh = "from subject import twice\nself.assertEqual(twice(11), 22)"
    challenge._check_source(fresh, [source], used)


def test_challenge_distinguishes_modules_and_resolves_import_aliases():
    first = "import alpha as a\nself.assertEqual(a.parse(1), 2)"
    same = "from alpha import parse\nself.assertEqual(parse(1), 2)"
    other = "from beta import parse\nself.assertEqual(parse(1), 3)"
    assert set(challenge._call_keys(first)) == set(challenge._call_keys(same))
    used = set(challenge._call_keys(same))
    challenge._check_source(other, [other.replace("parse(1)", "parse(2)")], used)
    assert len(used) == 2


def test_challenge_abstention_and_rejection_do_not_trigger_repairs(run):
    state = run(policy="K", challenge={"tests": [], "question": "Which precision?"}).report
    assert state["phase"] == "incomplete" and state["challenge"]["question"] == "Which precision?"
    assert state["challenge"]["reason"] == "ambiguous" and state["repairs"] == 0


def test_declined_challenge_stops_delivery(run):
    state = run(policy="J", challenge=EXTRA, approve=lambda i, _: i < 5).report
    assert state["phase"] == "incomplete" and state["challenge"]["status"] == "declined"
    assert state["repairs"] == 0


@pytest.mark.parametrize(
    "initial,progress",
    [(PARTIAL, "stalled"), (PARTIAL.replace("n == 10", "n in (10, 11)"), "improved")],
)
def test_progress_tracks_all_challenge_cases_without_false_restore(run, initial, progress):
    extra = {
        "tests": [
            PROBE,
            {**PROBE, "source": PROBE["source"].replace("10", "11").replace("20", "22")},
        ],
        "question": "",
    }
    log = run(policy="K", challenge=extra, edits=(initial, PARTIAL.replace("10", "11"), FIX))
    first, second = log.report["recovery"]
    assert first["progress"] == progress and "restore" not in first
    assert ("diagnosis" in second) == (progress == "stalled")
    assert log.report["phase"] == "complete"
    assert log.tasks[1].count("twice(10)") == 1


def test_last_challenge_failure_cannot_extend_repair_limit(run):
    log = run(policy="J", challenge=EXTRA, edits=(BUG, BUG, PARTIAL))
    assert log.report["phase"] == "incomplete" and log.report["repairs"] == 2
    assert log.report["challenge"]["status"] == "failed"
    assert len(log.tasks) == 3


def test_challenge_uses_only_remaining_repairs_and_no_second_design(run):
    log = run(policy="K", challenge=EXTRA, edits=(PARTIAL, PARTIAL, FIX))
    assert log.report["phase"] == "complete" and log.report["repairs"] == 2
    assert [a[0] for a in log.advice] == [
        "delivery_challenge",
        "recovery_diagnosis",
        "recovery_plan",
    ]
    assert [r["attempt"] for r in log.report["challenge"]["cases"][0]["runs"]] == [0, 2]


@pytest.mark.parametrize("policy,checks,repairs", [("F", 3, 2), ("G", 1, 1)])
def test_unchanged_repair_skips_duplicate_checks_but_never_claims_delivery(
    run, policy, checks, repairs
):
    log = run(edits=(BUG, BUG, BUG), policy=policy, test_log=True)
    state = log.report
    assert state["phase"] == "incomplete" and state["repairs"] == repairs
    assert state["repair_edits"] == [False] * repairs
    assert sum("运行全部测试" in p for p in log.approvals) == checks
    assert not log.advice
    if policy == "G":
        assert state["handoff"] == "stalled"
        assert state["recovery"][0]["progress"] == "unchanged"


@pytest.mark.parametrize("policy,count", [("H", 1), ("I", 2)])
def test_advice_is_isolated_and_new_code_is_verified(run, policy, count):
    log = run(edits=(BUG, BUG, FIX), policy=policy)
    assert log.report["phase"] == "complete" and log.final == FIX
    assert log.report["repair_edits"] == [False, True]
    assert [r["progress"] for r in log.report["recovery"]] == ["unchanged", "resolved"]
    assert len(log.advice) == count
    for _, role, request in log.advice:
        assert role == "strong" and "tools" not in request
        assert [m["role"] for m in request["messages"]] == ["system", "user"]
        payload = json.loads(request["messages"][1]["content"])
        assert payload["task"] == PROMPT and payload["failures"]
        assert "Ready" not in str(payload) and "check_code" not in str(payload)
    diagnostics = json.loads(log.tasks[-1].splitlines()[-1])["diagnostics"]
    assert diagnostics["diagnosis"]["cause"] == "special case"
    assert ("plan" in diagnostics) == (policy == "I")
    assert sum("运行全部测试" in p for p in log.approvals) == 2


@pytest.mark.parametrize("name", ["diagnosis", "plan"])
def test_rejected_advice_cannot_claim_success_or_trigger_more_edits(run, name):
    log = run(edits=(BUG, BUG), policy="I", invalid="recovery_" + name)
    assert log.report["handoff"] == name + "_failed"
    assert ("diagnosis" in log.report["recovery"][0]) == (name == "plan")
    assert log.report["phase"] == "incomplete"
    assert len(log.tasks) == 2 and log.final == BUG


@pytest.mark.parametrize("allow", [False, True])
def test_rollback_has_separate_consent_and_needs_a_new_test(run, allow):
    worse = BUG.replace("n == 2", "n in (1, 2)")
    # One original baseline, its expansion, two pairs of checks and one write.
    log = run(
        edits=(BUG, worse, FIX), policy="I", native=True, approve=lambda n, _: allow or n != 8
    )
    restores = [p for p in log.approvals if p.startswith("恢复检查点")]
    assert len(restores) == 1 and "n in (1, 2)" in restores[0]
    assert not getattr(restores[0], "kind", None)
    decision = log.report["recovery"][0]
    assert decision["progress"] == "regressed"
    if allow:
        assert decision["restore"] == "restored"
        payload = json.loads(log.advice[0][2]["messages"][1]["content"])
        assert payload["checkpoint"] == "restored" and payload["requires_retest"]
        assert payload["project_result"] == "passed"
        assert payload["reverted_failures"] != payload["failures"]
        assert log.report["phase"] == "complete" and log.final == FIX
        assert "运行全部测试" in log.approvals[-1]
    else:
        assert decision["restore"] == "declined"
        assert log.report["phase"] == "incomplete" and log.final == worse
        assert not log.advice


def test_untracked_editor_is_not_a_checkpoint(run):
    worse = BUG.replace("n == 2", "n in (1, 2)")
    log = run(edits=(BUG, worse), policy="I")
    assert log.report["handoff"] == "unsafe_restore"
    assert log.report["recovery"][0]["restore"] == "unavailable"
    assert log.report["phase"] == "incomplete" and log.final == worse
    assert all(not p.startswith("恢复检查点") for p in log.approvals)


def test_second_restore_is_not_a_delivery(run):
    worse = BUG.replace("n == 2", "n in (1, 2)")
    log = run(edits=(BUG, BUG, worse), policy="I", native=True)
    assert log.final == BUG
    assert log.report["phase"] == "incomplete"
    assert log.report["suite"] is None and not log.report["delivery"]["suite_counts"]
    assert log.report["recovery"][-1]["restore"] == "restored"
    assert log.report["handoff"] == "exhausted"
    assert all(item["status"] == "unverified" for item in log.report["items"])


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
