"""Offline integration checks with the real native tool loop and scripted completions."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from specharness import app, lab_live
from specharness.config import DEFAULT, validate
from specharness.delegation_study import ARMS, CASES, iter_trials, manifest, run_trial


def response(content=None, *, tool=None, **kwargs):
    message = {"role": "assistant", "content": content}
    if tool:
        message["tool_calls"] = [
            {
                "id": "demo",
                "type": "function",
                "function": {"name": tool, "arguments": json.dumps(kwargs)},
            }
        ]
    return {
        "model": "untrusted-provider-model",
        "usage": {"prompt_tokens": 50, "completion_tokens": 25},
        "choices": [{"message": message, "finish_reason": "tool_calls" if tool else "stop"}],
    }


def scripted(case, *, complexities=None, file_count=None, final=None, log=None):
    """An offline test double. The test supplies replies independently of the runner."""
    paths = list(case.files)[:file_count]
    risks = complexities or [case.complexity]

    def provider(role, request):
        if log is not None:
            log.append((role, request))
        if request.get("response_format"):
            return response('{"repairs":[]}')
        tools = {t["function"]["name"] for t in request["tools"]}
        received = sum(m["role"] == "tool" for m in request["messages"])
        if lab_live.DELEGATE_TOOL in tools:
            if received < len(risks):
                return response(
                    tool=lab_live.DELEGATE_TOOL,
                    complexity=risks[received],
                    objective="Read " + ", ".join(paths),
                    acceptance_criteria="Cite the files.",
                )
            return response(final if final is not None else json.dumps({"answer": case.expected}))
        if received < len(paths):
            return response(tool="read_file", path=paths[received])
        return response("untrusted-summary " + ", ".join(paths))

    return provider


@pytest.fixture
def config(monkeypatch):
    def unexpected_network(*args, **kwargs):
        pytest.fail("unexpected call to default provider")

    monkeypatch.setattr(app, "provider_client", unexpected_network)
    settings = validate(DEFAULT)
    settings["sample_rate"] = 0
    for role, price in (("weak", 1), ("strong", 10)):
        settings[role].update(input_price=price, output_price=price)
    return settings


def test_balanced_rotation_and_manifest():
    assert len(CASES) >= 12
    assert len({c.category for c in CASES}) >= 6
    assert [c.prompt() for c in CASES[:3]] == [c.prompt() for c in lab_live.CASES]
    assert all(0 < len(data) <= 700 for case in CASES for data in case.files.values())
    plan = list(iter_trials(rounds=len(ARMS)))
    assert list(iter_trials(rounds=len(ARMS))) == plan
    assert len(plan) == len(ARMS) ** 2 * len(CASES)
    for case in CASES:
        starts = []
        for number in range(1, len(ARMS) + 1):
            order = [a for n, c, a in plan if n == number and c == case]
            assert sorted(order) == sorted(ARMS)
            starts.append(order[0])
        assert set(starts) == set(ARMS)
    suite = manifest()
    assert [c["id"] for c in suite["cases"]] == [c.id for c in CASES]
    assert all(len(c["sha256"]) == 64 for c in suite["cases"])
    assert CASES[0].expected not in json.dumps(suite)
    with pytest.raises(ValueError):
        manifest(cases=CASES[:1] * 2)


@pytest.mark.parametrize("arm", ARMS)
def test_summary_after_last_read_keeps_the_trial_budget_and_footprint(config, arm):
    case = CASES[0]
    ordinary = scripted(case)
    dispatched = []
    path = next(iter(case.files))

    def provider(role, request):
        dispatched.append(role)
        names = {t["function"]["name"] for t in request.get("tools", [])}
        if request.get("response_format") or lab_live.DELEGATE_TOOL in names:
            return ordinary(role, request)
        if "read_file" in names:
            return response(tool="read_file", path=path)
        assert not names
        return response("Summary after six reads")

    row = run_trial(case, arm, config, provider)
    assert row["verdict"] == "passed"
    assert row["delegate_actions"] == {"read_file": 6, "summary": 1, "summary_only_steps": 1}
    assert row["provider_attempts"] == len(dispatched) <= 12
    assert path not in json.dumps(row)
    assert "Summary after" not in json.dumps(row)
    if arm == "fixed_agent":
        assert {s["route"] for s in row["steps"] if s["worker"] == "delegate"} == {"weak"}
    dispatched.clear()
    capped = run_trial(case, arm, config, provider, call_limit=7)
    assert len(dispatched) == capped["provider_attempts"] == 7
    assert capped["verdict"] != "passed"
    assert not capped["delegate_actions"].get("summary_only_steps")


def test_matched_offline_trials_have_fresh_state_and_actual_audit(config):
    def run(entry):
        _, case, arm = entry
        log = []
        row = run_trial(case, arm, config, scripted(case, log=log))
        assert row["verdict"] == "passed"
        assert row["answer_valid"] and row["exact_answer"] and row["delegate_evidence"]
        assert row["status"] == "success"
        assert row["steps"][0]["index"] == 1
        assert row["delegate_complexity"] == case.complexity
        calls = [call for step in row["steps"] for call in step["calls"]]
        assert row["provider_attempts"] == len(log) == sum(row["call_phases"].values())
        assert [call["role"] for call in calls] == [role for role, _ in log]
        assert row["cost_usd"] == pytest.approx(
            sum(75 * (1 if role == "weak" else 10) / 1_000_000 for role, _ in log)
        )
        assert all("spec_harness" not in req for _, req in log)
        assert log[0][1]["messages"][-1]["content"] == case.prompt()
        assert all(req["max_completion_tokens"] == 1024 for _, req in log)
        audit = json.dumps(row, allow_nan=False)
        assert "untrusted" not in audit
        assert case.question not in audit
        assert not any(path in audit for path in case.files)
        if arm.endswith("_only"):
            assert {call["role"] for call in calls} == {arm.split("_")[0]}
        else:
            parent = [s for s in row["steps"] if s["worker"] == "parent"]
            assert [s["requested_route"] for s in parent] == ["auto", "auto"]
            assert [s["route"] for s in parent] == ["review", "review"]
        return row

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(run, iter_trials()))
    assert len(rows) == len(ARMS) * len(CASES)


def test_fixed_scope_and_adaptive_switches(config):
    # The fixture is routine. The parent choosing critical must still lock the first child.
    case = CASES[0]
    provider = scripted(case, complexities=["critical", "routine"])
    fixed = run_trial(case, "fixed_agent", config, provider)
    children = [s for s in fixed["steps"] if s["worker"] == "delegate"]
    assert [s["delegate_id"] for s in children] == [1, 1, 2, 2]
    assert [s["requested_route"] for s in children] == ["strong", "strong", "weak", "weak"]
    for step in children:
        role = "strong" if step["delegate_complexity"] == "critical" else "weak"
        assert len(step["calls"]) == 1
        assert step["calls"][0]["role"] == step["route"] == role
        assert step["calls"][0]["phase"] in ("direct", "draft")
    adaptive = run_trial(CASES[2], "adaptive", config, scripted(CASES[2]))
    assert adaptive["delegate_routes"]["strong"] == 1
    assert adaptive["delegate_routes"]["weak"] >= 1
    assert all(s["requested_route"] == "auto" for s in adaptive["steps"])


def test_acceptance_requires_complete_evidence_and_typed_answer(config):
    case = CASES[2]
    for arm in ARMS:
        row = run_trial(case, arm, config, scripted(case, file_count=1))
        assert row["exact_answer"] and not row["delegate_evidence"]
        assert row["verdict"] == "missing_delegate_evidence"
    for output, valid in [('{"answer":"24"}', True), ('{"answer":24,"extra":0}', False)]:
        row = run_trial(case, "fixed_agent", config, scripted(case, final=output))
        assert row["delegate_evidence"] and not row["exact_answer"]
        assert row["answer_valid"] is valid
        assert row["verdict"] == "incorrect_answer"


def test_call_cap_during_review_counts_only_actual_attempts(config):
    row = run_trial(CASES[0], "fixed_agent", config, scripted(CASES[0]), call_limit=1)
    assert row["verdict"] == "call_limit"
    assert row["call_phases"] == {"draft": 1}
    assert row["provider_attempts"] == len(row["steps"][0]["calls"]) == 1
    assert row["known_cost_usd"] == row["cost_usd"] == 75 / 1_000_000


def test_provider_failure_does_not_leak_data_or_fabricate_prices(config):
    def failed(role, request):
        raise RuntimeError("confidential error info")

    row = run_trial(CASES[0], "weak_only", config, failed)
    assert row["status"] == "failed"
    assert row["verdict"] == "turn_error"
    assert row["cost_usd"] is None
    assert row["steps"][0]["calls"][0]["status"] == "error"
    assert "confidential" not in json.dumps(row)
    with pytest.raises(ValueError):
        run_trial(CASES[0], "weak_only", config, None)


def test_delegate_can_only_read_the_isolated_fixture(config, monkeypatch):
    original = lab_live.Trial.run
    case = CASES[0]
    observed = []

    def prepare_sibling_file(self, root, sid):
        (root.parent / "sibling.txt").write_text("unrelated data", encoding="utf-8")
        return original(self, root, sid)

    monkeypatch.setattr(lab_live.Trial, "run", prepare_sibling_file)
    normal_provider = scripted(case)

    def provider(role, request):
        tools = {t["function"]["name"] for t in request["tools"]}
        if lab_live.DELEGATE_TOOL in tools:
            return normal_provider(role, request)
        observed.append((tools, request["messages"][-1]))
        if len(observed) == 1:
            return response(tool="glob", pattern="*")
        if len(observed) == 2:
            return response(tool="read_file", path="../sibling.txt")
        if len(observed) == 3:
            return response(tool="read_file", path="catalog.csv")
        return response("See catalog.csv")

    row = run_trial(case, "weak_only", config, provider)
    assert all(tools == {"glob", "read_file"} for tools, _ in observed)
    assert json.loads(observed[1][1]["content"])["files"] == ["catalog.csv"]
    assert "error" in json.loads(observed[2][1]["content"])
    assert all("unrelated data" not in message["content"] for _, message in observed)
    assert json.loads(observed[3][1]["content"])["output"] == case.files["catalog.csv"]
    assert row["delegate_evidence"] and row["verdict"] == "passed"


@pytest.mark.parametrize("arm", ARMS)
def test_each_arm_uses_the_same_call_cap_even_inside_a_child(config, arm):
    log = []
    case = CASES[2]
    row = run_trial(case, arm, config, scripted(case, log=log), call_limit=3)
    assert row["verdict"] == "call_limit"
    assert row["provider_attempts"] == len(log) == 3
    assert sum(len(step["calls"]) for step in row["steps"]) == 3
    assert row["steps"][-1]["worker"] == "delegate"
