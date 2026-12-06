import json

from specharness import lab_live
from specharness.config import DEFAULT, validate


def completion(content=None, *, tool=None, args=None):
    message = {"role": "assistant", "content": content}
    if tool:
        message["tool_calls"] = [
            {
                "id": "lab-call",
                "type": "function",
                "function": {"name": tool, "arguments": json.dumps(args)},
            }
        ]
    return {
        "choices": [{"message": message, "finish_reason": "tool_calls" if tool else "stop"}],
        "usage": {"prompt_tokens": 200, "completion_tokens": 20},
    }


def mock_models(role, req):
    assert req["max_completion_tokens"] == lab_live.COMPLETION_TOKENS
    assert "spec_harness" not in req
    if req.get("response_format"):
        assert role == "strong"
        return completion('{"repairs":[]}')
    messages = req["messages"]
    task = next(msg["content"] for msg in messages if msg["role"] == "user")
    case = next(case for case in lab_live.CASES if all(path in task for path in case.files))
    observations = sum(msg["role"] == "tool" for msg in messages)
    tools = {tool["function"]["name"] for tool in req["tools"]}
    if lab_live.DELEGATE_TOOL in tools:
        if observations:
            return completion(json.dumps({"answer": case.expected}))
        return completion(
            tool=lab_live.DELEGATE_TOOL,
            args={
                "objective": task,
                "acceptance_criteria": "Read the listed files and cite them in the answer.",
                "complexity": case.complexity,
            },
        )
    if observations < len(case.files):
        return completion(tool="read_file", args={"path": list(case.files)[observations]})
    return completion(f"The project evidence supports {case.expected}.")


def test_live_lab_runs_real_delegate_loop_with_same_acceptance_all_arms():
    config = validate(DEFAULT)
    for role, price in (("weak", 1), ("strong", 4)):
        config[role].update(input_price=price, output_price=price)
    report = lab_live.run_live(config, complete=mock_models)
    assert report["lab_targets"]["status"] == "not_applicable"
    trials = report["study"]["trials"]
    assert len(trials) == 9
    assert all(trial["verdict"] == "passed" and trial["delegate_evidence"] for trial in trials)
    adaptive = report["paired_vs_strong"]["adaptive"]
    assert adaptive["success_pairs"] == adaptive["cost_pairs"] == adaptive["elapsed_pairs"] == 3
    assert adaptive["arm_success_rate"] == 1.0
    assert adaptive["cost_per_success_reduction_rate"] is not None
    assert any(
        trial["delegate_routes"].get("strong")
        for trial in trials
        if trial["arm"] == "adaptive" and trial["case_id"].startswith("release-precedence-")
    )


def test_live_lab_requires_actual_delegate_evidence_and_bounds_provider_calls(monkeypatch):
    case = lab_live.CASES[0]
    monkeypatch.setattr(lab_live, "CASES", (case,))
    result = lab_live.run_live(
        validate(DEFAULT), complete=lambda *_: completion(json.dumps({"answer": case.expected}))
    )
    assert all(
        row["exact_answer"] and row["verdict"] == "missing_delegate_evidence"
        for row in result["study"]["trials"]
    )
    result = lab_live.run_live(validate(DEFAULT), call_limit=1, complete=mock_models)
    assert all(
        row["provider_attempts"] == 1 and row["verdict"] == "call_limit"
        for row in result["study"]["trials"]
    )
