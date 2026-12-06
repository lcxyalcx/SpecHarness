import copy
import json

import pytest

from specharness.engine import StepError, run_step


def tool(name, prop="path"):
    return {
        "type": "function",
        "function": {
            "name": name,
            "parameters": {
                "type": "object",
                "properties": {prop: {"type": "string"}},
                "required": [prop],
                "additionalProperties": False,
            },
        },
    }


def call(name, value, cid, prop="path"):
    return {
        "type": "function",
        "id": cid,
        "function": {"name": name, "arguments": json.dumps({prop: value})},
    }


def completion(*calls, text=None):
    msg = {"role": "assistant", "content": text}
    if calls:
        msg["tool_calls"] = list(calls)
    return {
        "choices": [
            {"index": 0, "finish_reason": "tool_calls" if calls else "stop", "message": msg}
        ],
        "usage": {"prompt_tokens": 11, "completion_tokens": 5},
    }


def verdict(*repairs):
    return completion(text=json.dumps({"repairs": list(repairs)}))


@pytest.mark.parametrize(
    "finish,name,valid",
    [("stop", "read_file", True), ("stop", "edit", False), ("length", "read_file", False)],
)
def test_named_function_stop_from_real_provider_still_checks_choice(finish, name, valid):
    response = completion(call(name, "service.py", "call_1"))
    response["choices"][0]["finish_reason"] = finish
    response["model"] = "observed-provider-model"
    req = {
        "model": "specharness",
        "messages": [{"role": "user", "content": "Read the source."}],
        "tools": [tool("read_file"), tool("edit")],
        "tool_choice": {"type": "function", "function": {"name": "read_file"}},
    }
    kwargs = dict(complete=Upstream(response), policy={}, session_id="named", step_index=1)
    if valid:
        delivered, decision = run_step(req, **kwargs)
        assert delivered["choices"][0]["finish_reason"] == "tool_calls"
        assert decision["route"] == "weak"
    else:
        with pytest.raises(StepError) as error:
            run_step(req, **kwargs)
        assert error.value.calls[0]["model"] == "observed-provider-model"


def repair(sid, value):
    return {"id": sid, "replacement": value, "reason": "correct the proposed change"}


class Upstream:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def __call__(self, role, payload):
        self.calls.append((role, payload))
        return next(self.responses)


def test_invalid_review_recovers_from_original_request_and_validates_fallback_tool():
    request = {
        "messages": [{"role": "user", "content": "Write the file."}],
        "tools": [tool("write_file")],
    }
    weak = completion(call("write_file", "weak.py", "weak"))
    malformed = completion(text="invalid verdict")
    checked = completion(call("write_file", "strong.py", "strong"))
    kwargs = dict(policy={"fallback_on_invalid": True}, session_id="fallback", step_index=1)
    upstream = Upstream(weak, malformed, checked)
    result, decision = run_step(request, complete=upstream, **kwargs)
    assert result == checked and decision["route"] == "strong"
    assert upstream.calls[-1] == ("strong", request)
    assert [entry["status"] for entry in decision["calls"]] == ["ok", "invalid", "ok"]
    assert decision["reviewed_segments"] == 0

    wrong_tool = completion(call("unknown", "wrong.py", "wrong"))
    with pytest.raises(StepError) as failure:
        run_step(request, complete=Upstream(weak, malformed, wrong_tool), **kwargs)
    assert [entry["status"] for entry in failure.value.calls] == ["ok", "invalid", "invalid"]

    explicit = dict(request, spec_harness={"route": "review"})
    forced = Upstream(weak, malformed)
    with pytest.raises(StepError):
        run_step(explicit, complete=forced, **kwargs)
    assert len(forced.calls) == 2


def run(upstream, *, messages=None, tools=None, route="auto", policy=None, step_index=0):
    req = {
        "model": "harness",
        "messages": messages or [{"role": "user", "content": "Fix the project."}],
        "tools": tools or [tool("read_file"), tool("write_file")],
        "spec_harness": {"route": route},
    }
    return run_step(
        req, complete=upstream, policy=policy or {}, session_id="session-1", step_index=step_index
    )


READ = call("read_file", "a.py", "r")
WRITE = call("write_file", "bad.py", "w")


def test_direct_read_and_deterministic_sampling():
    upstream = Upstream(completion(READ), completion(READ), verdict())
    _, decision = run(upstream)
    assert decision["route"] == "weak"
    assert decision["reviewed_segments"] == 0
    assert decision["segments"][0]["status"] == "unchecked"
    _, decision = run(upstream, policy={"sample_rate": 1})
    assert (decision["route"], decision["reviewed_segments"]) == ("review", 1)
    assert decision["calls"][1]["output_tokens"] == 5
    assert "spec_harness" not in upstream.calls[0][1]


def test_review_edits_only_the_risky_call_and_keeps_original_tool_ids():
    original = completion(READ, WRITE, text="Reading the requested file.")
    before = copy.deepcopy(original)
    change = repair("tool.2", {"name": "write_file", "arguments": {"path": "fixed.py"}})
    upstream = Upstream(original, verdict(change))
    result, d = run(upstream)
    assert original == before
    assert [c["phase"] for c in d["calls"]] == ["draft", "review"]
    assert (d["drafted_segments"], d["reviewed_segments"], d["repaired_segments"]) == (3, 1, 1)
    review = upstream.calls[1][1]
    assert review["response_format"] == {"type": "json_object"}
    assert "tools" not in review
    assert json.loads(review["messages"][-1]["content"])["target_ids"] == ["tool.2"]
    delivered = result["choices"][0]["message"]["tool_calls"]
    assert delivered[0] == READ and delivered[1]["id"] == "w"
    assert json.loads(delivered[1]["function"]["arguments"]) == {"path": "fixed.py"}
    assert "fixed.py" not in json.dumps(d)


def test_failed_observations_escalate_and_one_success_returns_to_weak():
    history = [
        {"role": "user", "content": "Fix this."},
        {"role": "tool", "content": '{"exit_code": 1}'},
        {"role": "assistant", "content": "Retrying"},
        {"role": "tool", "content": [{"type": "text", "text": '{"isError": true}'}]},
    ]
    upstream = Upstream(completion(READ), completion(READ))
    _, d = run(upstream, messages=history)
    assert (d["route"], d["calls"][0]["phase"], d["drafted_segments"]) == ("strong", "direct", 0)
    history.append({"role": "tool", "content": '{"ok":true}'})
    _, d = run(upstream, messages=history, step_index=1)
    assert d["route"] == "weak"
    assert [r for r, _ in upstream.calls] == ["strong", "weak"]


def test_previous_user_turns_do_not_escalate_a_new_task():
    history = [
        {"role": "user", "content": "First task"},
        {"role": "tool", "content": "Error: failed"},
        {"role": "tool", "content": '{"success": false}'},
        {"role": "user", "content": "New task"},
    ]
    _, d = run(Upstream(completion(READ)), messages=history)
    assert d["route"] == "weak"


UNIFIED = "--- a/a\n+++ b/a\n@@ -1 +1 @@\n-old\n+first\n@@ -4 +4 @@\n-previous\n+second\n"
APPLY = (
    "*** Begin Patch\n*** Update File: a\n@@\n-old\n+first\n@@\n-previous\n+second\n*** End Patch\n"
)


@pytest.mark.parametrize(("patch", "kind"), [(UNIFIED, "unified_hunk"), (APPLY, "apply_hunk")])
def test_individual_patch_hunk_replacement(patch, kind):
    def review(role, payload):
        if role == "weak":
            return completion(call("apply_patch", patch, "patch-call", "input"))
        evidence = json.loads(payload["messages"][-1]["content"])
        assert evidence["target_ids"] == ["tool.1.hunk.1", "tool.1.hunk.2"]
        second = evidence["segments"][1]
        assert second["kind"] == kind
        return verdict(repair(second["id"], second["value"].replace("+second", "+corrected")))

    result, d = run(review, tools=[tool("apply_patch", "input")])
    output = result["choices"][0]["message"]["tool_calls"][0]
    assert output["id"] == "patch-call"
    assert json.loads(output["function"]["arguments"])["input"] == patch.replace(
        "+second", "+corrected"
    )
    assert (d["accepted_segments"], d["repaired_segments"]) == (1, 1)


def test_fenced_diff_from_an_assistant_message_is_hunk_addressable():
    patch = "```diff\n" + UNIFIED + "```"
    _, d = run(Upstream(completion(text=patch), verdict()))
    assert [s["id"] for s in d["segments"]] == ["text.hunk.1", "text.hunk.2"]


@pytest.mark.parametrize(
    "replacement",
    [
        "@@ -9 +9 @@\n-previous\n+new\n",
        "@@ -4 +4 @@\n-previous\n",
        "@@ -4 +4 @@\n-previous\n+new\n--- a/b\n+++ b/b\n@@ -1 +1 @@\n-x\n+y\n",
    ],
)
def test_unified_hunk_escape_or_wrong_counts_fail_closed(replacement):
    with pytest.raises(StepError) as exc:
        run(Upstream(completion(text=UNIFIED), verdict(repair("text.hunk.2", replacement))))
    assert exc.value.calls[-1]["status"] == "invalid"


def test_cannot_inject_another_apply_patch_file_through_one_hunk():
    val = "@@\n-previous\n+corrected\n*** Delete File: b\n"
    with pytest.raises(StepError):
        run(Upstream(completion(text=APPLY), verdict(repair("text.hunk.2", val))))


@pytest.mark.parametrize(
    "review",
    [
        completion(text="Not a verdict"),
        verdict(repair("tool.1", {"name": "read_file", "arguments": {"path": "different"}})),
        verdict(repair("tool.2", {"name": "other", "arguments": {}})),
        verdict(repair("tool.2", {"name": "write_file", "arguments": {"path": 123}})),
        verdict(repair("tool.2", {}), repair("tool.2", {})),
    ],
)
def test_malformed_unscoped_or_schema_invalid_repair_never_delivered(review):
    with pytest.raises(StepError) as err:
        run(Upstream(completion(READ, WRITE), review))
    assert [(c["phase"], c["status"]) for c in err.value.calls] == [
        ("draft", "ok"),
        ("review", "invalid"),
    ]


def test_invalid_reviewer_can_retry_without_reexecuting_the_draft():
    upstream = Upstream(completion(text="Answer"), completion(text="oops"), verdict())
    _, d = run(upstream, policy={"review_retries": 1})
    assert [c["attempt"] for c in d["calls"]] == [1, 1, 2]
    assert [c["status"] for c in d["calls"]] == ["ok", "invalid", "ok"]


def test_text_answer_can_be_repaired_as_one_segment():
    final, d = run(
        Upstream(
            completion(text="There are four errors."),
            verdict(repair("text.1", "There are two errors.")),
        )
    )
    assert final["choices"][0]["message"]["content"] == "There are two errors."
    assert d["segments"] == [
        {
            "id": "text.1",
            "kind": "text",
            "label": "answer",
            "status": "repaired",
            "reason": "correct the proposed change",
        }
    ]


def test_only_the_selected_text_list_item_is_rewritten():
    text = "- First finding\r\n- Fix 2 files\r\n"
    result, decision = run(
        Upstream(completion(text=text), verdict(repair("text.2", "Fix 3 files")))
    )
    assert result["choices"][0]["message"]["content"] == text.replace("2 files", "3 files")
    assert [s["status"] for s in decision["segments"]] == ["accepted", "repaired"]


@pytest.mark.parametrize(
    "host_risk,forced_tool", [("high", None), (None, "delete_file"), (None, "apply_migration")]
)
def test_host_high_risk_or_forced_high_risk_tool_starts_with_strong(host_risk, forced_tool):
    req = {
        "messages": [{"role": "user", "content": "Perform the requested action."}],
        "tools": [tool("read_file"), tool("delete_file"), tool("apply_migration")],
        "spec_harness": {"route": "auto"},
    }
    if host_risk:
        req["spec_harness"]["risk"] = host_risk
    if forced_tool:
        req["tool_choice"] = {"type": "function", "function": {"name": forced_tool}}
    response = completion(call(forced_tool or "read_file", "sample", "c"))
    response["model"] = "my-strong-v3"
    upstream = Upstream(response)
    _, decision = run_step(req, complete=upstream, policy={}, session_id="test", step_index=0)
    assert decision["route"] == "strong" and decision["drafted_segments"] == 0
    assert [c["role"] for c in decision["calls"]] == ["strong"]
    assert decision["calls"][0]["model"] == "my-strong-v3"
    assert "spec_harness" not in upstream.calls[0][1]


def test_high_risk_tool_in_unselected_catalog_still_allows_weak_read():
    _, decision = run(Upstream(completion(READ)), tools=[tool("read_file"), tool("delete_file")])
    assert decision["route"] == "weak"


def test_forced_weak_still_refuses_invalid_tool_json():
    broken = call("read_file", "a", "r")
    broken["function"]["arguments"] = '{"path":"a","path":"b"}'
    with pytest.raises(StepError):
        run(Upstream(completion(broken)), route="weak")


def test_schema_invalid_read_is_the_only_required_repair_in_a_batch_of_reads():
    invalid = call("read_file", 12, "read-again")
    fix = repair("tool.2", {"name": "read_file", "arguments": {"path": "actual.py"}})
    backend = Upstream(completion(READ, invalid), verdict(fix))
    result, decision = run(backend)
    review = json.loads(backend.calls[1][1]["messages"][-1]["content"])
    assert review["target_ids"] == ["tool.2"]
    assert review["segments"][1]["must_repair"]
    assert "must_repair" not in review["segments"][0]
    tools = result["choices"][0]["message"]["tool_calls"]
    assert tools[0] == READ and tools[1]["id"] == "read-again"
    assert json.loads(tools[1]["function"]["arguments"]) == {"path": "actual.py"}
    assert decision["repaired_segments"] == decision["reviewed_segments"] == 1


@pytest.mark.parametrize(
    "action",
    [
        verdict(),
        verdict(repair("tool.1", {"name": "read_file", "arguments": {"path": False}})),
    ],
)
def test_invalid_argument_cannot_be_accepted_or_replaced_by_another_invalid_argument(action):
    with pytest.raises(StepError):
        run(Upstream(completion(call("read_file", 12, "r")), action))


def test_explicit_weak_fails_closed_on_a_parseable_schema_violation_without_a_reviewer():
    backend = Upstream(completion(call("read_file", 12, "r")))
    with pytest.raises(StepError):
        run(backend, route="weak")
    assert [role for role, _ in backend.calls] == ["weak"]


FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "answer",
        "schema": {
            "type": "object",
            "properties": {"count": {"type": "integer"}},
            "required": ["count"],
        },
    },
}


def structured(backend, fmt, route="auto"):
    return run_step(
        {
            "messages": [{"role": "user", "content": "Count the errors."}],
            "tools": [tool("read_file")],
            "response_format": fmt,
            "spec_harness": {"route": route},
        },
        complete=backend,
        policy={},
        session_id="abc",
        step_index=1,
    )


@pytest.mark.parametrize(
    "fmt,bad",
    [({"type": "json_object"}, "[]"), (FORMAT, '{"count":"three"}'), (FORMAT, "plain prose")],
)
def test_structured_answer_must_still_satisfy_client_response_format_after_review(fmt, bad):
    backend = Upstream(completion(text='{"count":2}'), verdict(repair("text.1", bad)))
    with pytest.raises(StepError):
        structured(backend, fmt)
    evidence = json.loads(backend.calls[1][1]["messages"][-1]["content"])
    assert evidence["context"]["response_format"] == fmt


def test_bad_structured_draft_must_be_repaired_and_does_not_affect_tool_steps():
    bad = completion(text='{"count":"unknown"}')
    with pytest.raises(StepError):
        structured(Upstream(bad, verdict()), FORMAT)
    result, decision = structured(Upstream(bad, verdict(repair("text.1", '{"count":0}'))), FORMAT)
    assert json.loads(result["choices"][0]["message"]["content"]) == {"count": 0}
    assert decision["repaired_segments"] == 1
    _, decision = structured(Upstream(completion(READ)), FORMAT)
    assert decision["route"] == "weak"
