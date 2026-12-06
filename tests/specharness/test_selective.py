import json
from types import SimpleNamespace

import pytest

from specharness.engine import StepError, run_step
from specharness.selective import MAX_REVIEW_CHARS


def action(name, args, identifier="c"):
    return {
        "type": "function",
        "id": identifier,
        "function": {"name": name, "arguments": json.dumps(args)},
    }


def tool(name, params=None):
    return {
        "type": "function",
        "function": {"name": name, "parameters": params or {"type": "object"}},
    }


def reply(*calls, content=None):
    msg = {"role": "assistant", "content": content}
    if calls:
        msg["tool_calls"] = list(calls)
    return {"choices": [{"message": msg, "finish_reason": "tool_calls" if calls else "stop"}]}


def observed(call, output):
    return [
        {"role": "assistant", "tool_calls": [call]},
        {"role": "tool", "tool_call_id": call["id"], "content": output},
    ]


def edit(old="return a", new="return b", path="calc.py"):
    return action("edit", {"path": path, "oldString": old, "newString": new}, "edit1")


READ = action("read", {"path": "calc.py"}, "read1")
TASK = {"role": "user", "content": "Fix the calculation in the project."}
READ_RESULT = "Read file calc.py, lines 1-2\n1: def f(a, b):\r\n2:     return a\r"
HISTORY = [TASK, *observed(READ, READ_RESULT)]


def run(
    draft,
    history=None,
    *,
    tools=None,
    route="auto",
    approve=None,
    location=None,
    review_prompts=None,
    **request_opts,
):
    evidence = []

    def complete(role, req):
        if role == "weak":
            return draft
        if not req.get("response_format"):
            return draft
        assert sum(len(msg["content"]) for msg in req["messages"]) <= MAX_REVIEW_CHARS
        if review_prompts is not None:
            review_prompts.append(req["messages"][0]["content"])
        data = json.loads(req["messages"][-1]["content"])
        evidence.append(data)
        return reply(content=json.dumps({"repairs": approve(data) if approve else []}))

    req = {
        "messages": history or [TASK],
        "tools": tools if tools is not None else [tool("read"), tool("edit"), tool("run_tests")],
        "spec_harness": {"route": route},
        **request_opts,
    }
    _, result = run_step(
        req,
        complete=complete,
        policy={"review_mode": "selective", "sample_rate": 1},
        session_id="arbitrary",
        step_index=3,
        location=location,
    )
    return result, evidence


@pytest.mark.parametrize(
    "draft,history",
    [
        (reply(READ), [TASK]),
        (reply(edit()), HISTORY),
        (
            reply(content="Updated the calculation."),
            [*HISTORY, *observed(edit(), "Edited calc.py (1 replacement)")],
        ),
        (
            reply(content="Tests passed."),
            [
                *HISTORY,
                *observed(edit(), '{"ok":true}'),
                *observed(action("run_tests", {}), '{"exit_code":0}'),
            ],
        ),
    ],
)
def test_ordinary_evidenced_steps_bypass_sampling(draft, history):
    d, proofs = run(draft, history)
    assert d["route"] == "weak" and d["reason"] == "no review signal" and not proofs


DELEGATION = action(
    "delegate_readonly",
    {
        "objective": "Find the formula",
        "acceptance_criteria": "Cite its file",
        "complexity": "routine",
    },
    "delegate1",
)
DELEGATED_RESULT = json.dumps(
    {
        "ok": True,
        "status": "completed",
        "output": "The formula is in calc.py.",
        "evidence": [{"tool": "read_file", "target": "calc.py", "result": "return a"}],
    }
)


def test_delegation_plan_and_immediate_consequence_are_reviewed():
    tools = [tool("delegate_readonly"), tool("read")]
    plan, _ = run(reply(DELEGATION), tools=tools)
    assert plan["reason"] == "delegation plan needs verification"
    history = [TASK, *observed(DELEGATION, DELEGATED_RESULT)]
    decision, proofs = run(reply(READ), history, tools=tools)
    assert decision["reason"] == "delegated result needs verification"
    assert proofs[0]["context"]["delegated_results"] == [
        {
            "tool": "delegate_readonly",
            "arguments": json.loads(DELEGATION["function"]["arguments"]),
            "failed": False,
            "result": DELEGATED_RESULT,
        }
    ]
    reread = [*history, *observed(READ, READ_RESULT)]
    resumed, _ = run(reply(READ), reread, tools=tools)
    assert resumed["route"] == "weak"
    final, _ = run(reply(content="The formula is in calc.py."), reread, tools=tools)
    assert final["reason"] == "delegated result needs verification"


@pytest.mark.parametrize("output", ['{"ok":false,"status":"failed"}', '{"ok":true}'])
def test_failed_or_incomplete_delegation_routes_directly_to_strong(output):
    history = [TASK, *observed(DELEGATION, output)]
    decision, _ = run(reply(READ), history, tools=[tool("delegate_readonly"), tool("read")])
    assert decision["reason"] == "delegated task needs recovery"
    assert [(c["role"], c["phase"]) for c in decision["calls"]] == [("strong", "direct")]


def test_unmatched_receipt_does_not_establish_completed_work():
    history = [
        TASK,
        {"role": "tool", "name": "run_tests", "tool_call_id": "unknown", "content": "OK"},
        {"role": "tool", "name": "delegate_readonly", "content": DELEGATED_RESULT},
    ]
    decision, proofs = run(reply(content="Tests passed."), history)
    assert decision["reason"] == "unsupported test claim"
    assert "delegated_results" not in proofs[0]["context"]


@pytest.mark.parametrize("mode", ["selective", "broad"])
def test_verifier_can_reject_the_action_and_hand_off_to_strong(mode):
    history = [TASK, *observed(DELEGATION, DELEGATED_RESULT)]
    request = {"messages": history, "tools": [tool("read"), tool("edit")]}

    def complete(role, payload):
        if role == "weak":
            return reply(edit())
        if "response_format" in payload:
            return reply(
                content='{"repairs":[{"handoff":"Inspect the actual source before editing."}]}'
            )
        assert payload == request
        return reply(READ)

    result, decision = run_step(
        request,
        complete=complete,
        policy={"review_mode": mode, "fallback_on_invalid": True},
        session_id="delegated",
        step_index=2,
    )
    assert result == reply(READ)
    assert (
        decision["route"] == "strong" and decision["reason"] == "verifier requested strong takeover"
    )
    assert [call["phase"] for call in decision["calls"]] == ["draft", "review", "fallback"]
    assert decision["calls"][1]["status"] == "ok"
    assert decision["calls"][1]["handoff_reason"] == "Inspect the actual source before editing."


@pytest.mark.parametrize(
    "draft,history,why",
    [
        (reply(edit(path="different.py")), HISTORY, "edit target not read"),
        (reply(edit(old="return c")), HISTORY, "edit anchor not unique in observed text"),
        (reply(edit(new="pass")), HISTORY, "placeholder implementation"),
        (reply(edit(new="x" * 1620)), HISTORY, "large edit"),
        (
            reply(edit(new="if a:\n    return 1\nelse:\n    return 0")),
            HISTORY,
            "control flow changed",
        ),
        (reply(edit(new="raise ValueError(a)")), HISTORY, "control flow changed"),
        (reply(edit(new="await response.aclose()")), HISTORY, "control flow changed"),
        (reply(content="Fixed."), HISTORY, "completion without successful action"),
        (
            reply(content="All tests passed."),
            [*HISTORY, *observed(edit(), "Edited calc.py")],
            "unsupported test claim",
        ),
        (
            reply(edit()),
            [*HISTORY, *observed(edit(), "Could not find oldString in calc.py")],
            "write after tool failure",
        ),
    ],
)
def test_selects_concrete_signals(draft, history, why):
    d, proofs = run(draft, history)
    assert d["route"] == "review" and d["reason"] == why
    assert set(proofs[0]["signals"].values()) == {why}


def protocol_location(source="Existing canonical output."):
    return SimpleNamespace(
        path="calc.py",
        prompt="Trusted location",
        review_context=source,
        wrong_layer=lambda _parts: False,
        anchors=lambda path, old: path == "calc.py" and old == "return a",
    )


def test_protocol_visible_anchor_can_skip_redundant_read_and_review():
    location = protocol_location()
    decision, proofs = run(reply(edit()), location=location)
    assert decision["route"] == "weak" and not proofs
    decision, proofs = run(reply(edit(old="return z")), location=location)
    assert decision["route"] == "review" and decision["reason"] == "edit target not read"
    assert proofs[0]["context"]["preserved_source"]["source"] == location.review_context


@pytest.mark.parametrize("first_forwarding", ["draft", "review"])
def test_serializer_preservation_syncs_narrowed_action_and_usage(first_forwarding):
    location = protocol_location()
    broad = "if a:\n    return f(root=True)\nreturn None"
    forwarded = broad.replace("root=True", "root=root")
    draft = reply(edit(new=forwarded if first_forwarding == "draft" else broad))
    draft.update(id="draft-response", usage={"prompt_tokens": 12, "completion_tokens": 5})
    request = {
        "messages": [TASK],
        "tools": [tool("edit")],
        "tool_choice": {"type": "function", "function": {"name": "edit"}},
    }
    observed_roles = []

    def narrow(message, parts):
        args = parts[0].value["arguments"]
        if args["newString"] == forwarded:
            return {**message, "tool_calls": [edit(new="return f(root=root)")]}
        return None

    def complete(role, payload):
        observed_roles.append(role)
        if role == "weak":
            assert payload["tool_choice"] == request["tool_choice"]
            return draft
        assert first_forwarding == "review"
        return reply(
            content=json.dumps(
                {
                    "repairs": [
                        {
                            "id": "tool.1",
                            "reason": "Forward the caller's recursion state.",
                            "changes": [{"key": "newString", "value": forwarded}],
                        }
                    ],
                }
            )
        )

    location.preserve_forwarding = narrow
    result, decision = run_step(
        request,
        complete=complete,
        policy={"review_mode": "selective"},
        session_id="serializer-preservation",
        step_index=1,
        location=location,
    )
    assert result["id"] == draft["id"] and result["usage"] == draft["usage"]
    assert result["choices"][0]["finish_reason"] == "tool_calls"
    assert result["choices"][0]["message"]["tool_calls"] == [edit(new="return f(root=root)")]
    initial_args = draft["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]
    assert json.loads(initial_args)["newString"] in (broad, forwarded)
    assert decision["calls"][0]["input_tokens"] == 12
    assert decision["calls"][-1]["route_reason"] == "preserve recursive serializer formatting"
    if first_forwarding == "draft":
        assert observed_roles == ["weak"]
        assert decision["route"] == "weak"
        assert decision["reason"] == "preserve recursive serializer formatting"
    else:
        assert observed_roles == ["weak", "strong"]
        assert decision["route"] == "review" and decision["repaired_segments"] == 1


def test_serializer_preservation_retains_original_when_tool_schema_rejects_narrowing():
    location = protocol_location()
    location.preserve_forwarding = lambda message, _: {
        **message,
        "tool_calls": [edit(old="return", new="return f(root=root)")],
    }
    schema = {
        "type": "object",
        "properties": {"oldString": {"const": "return a"}},
        "required": ["oldString"],
    }
    request = {"messages": [TASK], "tools": [tool("edit", schema)]}
    original = reply(edit())
    result, decision = run_step(
        request,
        complete=lambda *_: original,
        policy={"review_mode": "selective"},
        session_id="serializer-preservation-schema",
        step_index=1,
        location=location,
    )
    assert result == original
    assert decision["reason"] == "no review signal"


@pytest.mark.parametrize(
    ("path", "new", "reason", "preserved"),
    [
        ("calc.py", "if a:\n    return 1\nreturn 0", "control flow changed", True),
        ("unrelated.py", "return b", "edit target not read", False),
        ("calc.py", "x" * 8500, "large edit", False),
    ],
)
def test_preservation_review_checks_risky_edits_on_matching_path_within_budget(
    path, new, reason, preserved
):
    location = protocol_location("Existing shape. " + "x" * 8000 + " Evidence end.")
    prompts = []
    decision, proofs = run(
        reply(edit(path=path, new=new)), location=location, review_prompts=prompts
    )
    assert decision["route"] == "review" and decision["reason"] == reason
    assert ("existing output shape in unaffected cases" in prompts[0]) == preserved
    data = proofs[0]["context"].get("preserved_source")
    if preserved:
        assert data["path"] == path and len(data["source"]) <= 3000
        assert data["source"].startswith("Existing shape.") and data["source"].endswith(
            "Evidence end."
        )
    else:
        assert data is None


def test_no_tool_title_uses_weak_and_explicit_review_overrides():
    history = [{"role": "system", "content": "You are a title generator."}, TASK]
    assert run(reply(content="Fixed parsing"), history, tools=[])[0]["route"] == "weak"
    d, proof = run(reply(READ), route="review")
    assert d["reason"] == "explicit review route" and proof[0]["target_ids"] == ["tool.1"]


def test_packet_excludes_other_tools_segments_and_unrelated_history():
    extra = action("read", {"path": "unrelated.txt"}, "other")
    tools = [tool("read"), tool("edit"), tool("send_email"), tool("other_network_tool")]
    external = action("send_email", {"to": "account@example.invalid"}, "mail")
    d, proof = run(
        reply(READ, external, content="I will inspect it."),
        [TASK, *observed(extra, "private filler" * 2000)],
        tools=tools,
    )
    assert d["reviewed_segments"] == 1
    packet = proof[0]
    assert packet["target_ids"] == ["tool.2"] and [s["id"] for s in packet["segments"]] == [
        "tool.2"
    ]
    assert [t["name"] for t in packet["context"]["tools"]] == ["send_email"]
    dumped = json.dumps(packet)
    for absent in (
        "private filler",
        "unrelated.txt",
        "other_network_tool",
        "I will inspect",
        "calc.py",
    ):
        assert absent not in dumped


def test_contract_repair_is_intact_or_rejected_before_review():
    schema = {"type": "object", "properties": {"path": {"type": "integer"}}, "required": ["path"]}

    def approve(data):
        (s,) = data["segments"]
        assert s["must_repair"] and s["value"]["arguments"]["path"] == "invalid"
        return [
            {
                "id": s["id"],
                "changes": [{"key": "path", "value": 1}],
                "reason": "use an integer",
            }
        ]

    assert (
        run(
            reply(action("read", {"path": "invalid"})),
            tools=[tool("read", schema)],
            approve=approve,
        )[0]["repaired_segments"]
        == 1
    )
    with pytest.raises(StepError, match="required contract repair"):
        run(reply(action("read", {"path": "invalid"})), tools=[tool("read", schema)])
    with pytest.raises(StepError, match="exceed the compact review budget") as err:
        run(reply(action("read", {"path": "x" * 15000})), tools=[tool("read", schema)])
    assert len(err.value.calls) == 1


def test_multiple_hunks_retain_file_constraint_and_failures_escalate():
    patch = "*** Begin Patch\n*** Update File: file.py\n@@\n-a\n+b\n@@\n-c\n+d\n*** End Patch\n"
    d, proofs = run(reply(action("apply_patch", {"input": patch})), tools=[tool("apply_patch")])
    assert d["reviewed_segments"] == 2 and set(proofs[0]["context"]["patch_files"].values()) == {
        "file.py"
    }
    fail = observed(edit(), "Could not find oldString in calc.py")
    d, proofs = run(reply(READ), [*HISTORY, *fail, *fail])
    assert d["route"] == "strong" and not proofs


def test_empty_search_only_relocates_at_a_fresh_crossing():
    tools = [tool("grep"), tool("glob"), tool("read")]
    messages = [TASK]
    roles = []
    observed_prompt = []

    def model(role, req):
        roles.append(role)
        observed_prompt.append(req["messages"][0].get("content"))
        return reply(READ)

    def step(mode="selective"):
        return run_step(
            {"messages": messages, "tools": tools},
            complete=model,
            policy={"review_mode": mode},
            session_id="trial",
            step_index=1,
        )[1]

    def add(name, observation):
        cid = str(len(messages))
        messages.extend(observed(action(name, {"pattern": "query"}, cid), observation))

    add("grep", "No matches found")
    assert step()["route"] == "weak"
    add("glob", [{"type": "text", "text": "No files found"}])
    assert step("broad")["route"] == "weak"
    d = step()
    assert d["route"] == "strong" and roles[-1] == "strong"
    assert (
        d["calls"][0]["phase"] == "direct"
        and d["calls"][0]["route_reason"] == "consecutive empty searches"
    )
    assert "different approach" in observed_prompt[-1] and messages[0] == TASK
    add("grep", "No matches found")
    assert step()["route"] == "weak"
    add("grep", "Found 1 matches\nprobe.py: No matches found")
    assert step()["route"] == "weak"
    add("grep", "No matches found")
    assert step()["route"] == "weak"
    add("glob", '{"files":[]}')
    assert step()["route"] == "strong"
    add("read", "Read file example.py, lines 1-1\n1: No matches found")
    assert step()["route"] == "weak"
    messages.extend([TASK, *observed(action("grep", {}), "No matches found")])
    assert step()["route"] == "weak"


def test_parallel_empty_results_do_not_skip_a_threshold_or_mask_a_later_hit():
    batched = [
        TASK,
        {"role": "assistant", "tool_calls": [action("grep", {}, str(n)) for n in range(3)]},
    ]
    batched += [
        {"role": "tool", "tool_call_id": str(n), "content": "No matches found"} for n in range(3)
    ]
    tools = [tool("read"), tool("grep")]
    assert run(reply(READ), batched, tools=tools)[0]["route"] == "strong"
    batched[-1]["content"] = "Found 3 matches"
    assert run(reply(READ), batched, tools=tools)[0]["route"] == "weak"


def test_native_search_receipts_count_once_per_issued_call():
    call = action("glob", {"pattern": "missing*.py"}, "search")
    batch = observed(call, "未找到匹配文件。")
    duplicate = [TASK, *batch, batch[1]]
    assert run(reply(READ), duplicate)[0]["route"] == "weak"
    assert run(reply(READ), [*duplicate, *batch])[0]["reason"] == "consecutive empty searches"
    assert run(reply(READ), [*duplicate, *observed(READ, "未找到匹配文件。")])[0]["route"] == "weak"


@pytest.mark.parametrize("mode", ["broad", "selective"])
def test_native_test_exit_is_bound_to_tool_and_duplicate_delivery_is_not_a_new_failure(mode):
    test = action("run_tests", {"runner": "pytest"}, "test")
    failed = "测试退出码 1\n1 failed, 1 passed"
    batch = observed(test, failed)

    def route(history):
        return run_step(
            {"messages": [TASK, *history], "tools": [tool("read")]},
            policy={"review_mode": mode},
            complete=lambda role, payload: reply(READ),
            session_id="receipt-test",
            step_index=1,
        )[1]["route"]

    assert route([*batch, batch[1]]) == "weak"
    assert route([*batch, *batch]) == "strong"
    assert route([*batch, *observed(READ, failed)]) == "weak"
    assert route([*batch, *batch, *observed(test, "测试退出码 0\nOK")]) == "weak"


def test_native_write_and_test_receipts_verify_exact_operation_and_status():
    modified = edit(path="src/calc.py")
    success = [TASK, *observed(modified, "已写入 src\\calc.py。")]
    assert run(reply(content="已完成修改。"), success)[0]["route"] == "weak"
    wrong_file = [TASK, *observed(modified, "已写入 src/other.py。")]
    assert run(reply(content="已完成修改。"), wrong_file)[0]["route"] == "review"
    test = action("run_tests", {}, "test")
    red = [*success, *observed(test, "测试退出码 1\n1 failed, 1 passed")]
    assert run(reply(content="Tests passed."), red)[0]["reason"] == "unsupported test claim"
    green = [*success, *observed(test, "测试退出码 0\nOK")]
    assert run(reply(content="Tests passed."), green)[0]["route"] == "weak"


def test_strict_mixed_verdict_merges_single_parameter_and_hunk_and_text():
    patch = "*** Begin Patch\n*** Update File: a.py\n@@\n-a\n+b\n*** End Patch\n"
    original = reply(edit(), action("apply_patch", {"input": patch}, "p1"), content="Proposal")
    seen = []

    def model(role, req):
        if role == "weak":
            return original
        fmt = req["response_format"]
        assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"]
        data = json.loads(req["messages"][-1]["content"])
        seen.extend(data["target_ids"])
        return reply(
            content=json.dumps(
                {
                    "repairs": [
                        {
                            "id": "text.1",
                            "replacement": "Updated proposal",
                            "reason": "Clarify wording",
                        },
                        {
                            "id": "tool.1",
                            "changes": [{"key": "newString", "value": "return total"}],
                            "reason": "Use total",
                        },
                        {
                            "id": "tool.2.hunk.1",
                            "replacement": "@@\n-a\n+c\n",
                            "reason": "Correct value",
                        },
                    ]
                }
            )
        )

    req = {
        "messages": HISTORY,
        "tools": [tool("edit"), tool("apply_patch")],
        "spec_harness": {"route": "review"},
    }
    out, d = run_step(
        req, complete=model, policy={"review_mode": "selective"}, session_id="x", step_index=1
    )
    m = out["choices"][0]["message"]
    c1, c2 = m["tool_calls"]
    assert m["content"] == "Updated proposal"
    assert set(seen) == {"text.1", "tool.1", "tool.2.hunk.1"} and d["repaired_segments"] == 3
    assert c1["id"] == "edit1" and c1["function"]["name"] == "edit"
    assert json.loads(c1["function"]["arguments"]) == {
        "path": "calc.py",
        "oldString": "return a",
        "newString": "return total",
    }
    assert json.loads(c2["function"]["arguments"])["input"] == patch.replace("+b", "+c")


@pytest.mark.parametrize(
    "payload",
    [
        {"changes": [{"key": "path", "value": 1}, {"key": "path", "value": 2}]},
        {"changes": [{"remove": "missing"}]},
        {"changes": [{"key": "path", "json_value": "not-json"}]},
        {"changes": []},
        {"replacement": {"name": "other", "arguments": {}}},
        {"changes": [{"key": "n", "value": 1}], "name": "edit"},
        {"changes": [{"remove": "path"}]},
    ],
)
def test_strict_tool_repair_rejects_invalid_deltas_and_contract_violations(payload):
    schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
        "additionalProperties": False,
    }
    with pytest.raises(StepError):
        run(
            reply(action("edit", {"path": "calc.py"})),
            tools=[tool("edit", schema)],
            approve=lambda _: [{"id": "tool.1", "reason": "Repair", **payload}],
        )


def test_remove_unexpected_argument_and_replace_nested_value():
    schema = {
        "type": "object",
        "properties": {"options": {"type": "array"}},
        "required": ["options"],
        "additionalProperties": False,
    }
    row = {
        "id": "tool.1",
        "reason": "Correct parameters",
        "changes": [{"remove": "extra"}, {"key": "options", "json_value": "[true, null]"}],
    }
    d, _ = run(
        reply(action("edit", {"options": {}, "extra": 1})),
        tools=[tool("edit", schema)],
        approve=lambda _: [row],
    )
    assert d["repaired_segments"] == 1


def test_exact_echo_and_real_change_are_merged_and_audited_atomically(tmp_path):
    from specharness.app import Application

    app = Application(tmp_path)
    original = reply(
        edit(), action("edit", {"path": "other.py", "oldString": "x", "newString": "z"}, "edit2")
    )
    verdict = {
        "repairs": [
            {
                "id": "tool.1",
                "reason": "Fix expression",
                "changes": [
                    {"key": "path", "value": "calc.py"},
                    {"key": "newString", "value": "return total"},
                    {"key": "oldString", "value": "return a"},
                ],
            },
            {
                "id": "tool.2",
                "reason": "Keep this edit",
                "changes": [{"key": "newString", "value": "z"}],
            },
        ]
    }
    req = {"messages": [TASK], "tools": [tool("edit")], "spec_harness": {"route": "review"}}
    try:
        result, d = app.step(
            req,
            "mixed",
            complete=lambda role, q: (
                original if role == "weak" else reply(content=json.dumps(verdict))
            ),
        )
        observed = result["choices"][0]["message"]["tool_calls"]
        before = original["choices"][0]["message"]["tool_calls"]
        assert observed[1] == before[1]
        assert json.loads(observed[0]["function"]["arguments"]) == {
            "path": "calc.py",
            "oldString": "return a",
            "newString": "return total",
        }
        assert json.loads(before[0]["function"]["arguments"])["newString"] == "return b"
        saved = app.stores["live"].session_detail("mixed")["steps"][0]
        for row in (d, saved):
            assert (
                row["reviewed_segments"],
                row["accepted_segments"],
                row["repaired_segments"],
                row["noop_segments"],
                row["ignored_unchanged_arguments"],
            ) == (2, 1, 1, 1, 3)
            first, second = row["segments"]
            assert first["status"] == "repaired" and first["ignored_unchanged_arguments"] == 2
            assert (
                second["status"] == "accepted"
                and second["ignored_unchanged_arguments"] == 1
                and second["reason"] == "重复原值，无有效修改"
            )
    finally:
        for store in app.stores.values():
            store.close()


def test_noop_alone_reuses_draft_without_repair():
    d, _ = run(
        reply(edit()),
        approve=lambda _: [
            {
                "id": "tool.1",
                "reason": "No difference",
                "changes": [{"key": "path", "value": "calc.py"}],
            }
        ],
    )
    assert (d["accepted_segments"], d["noop_segments"], d["repaired_segments"]) == (1, 1, 0)


@pytest.mark.parametrize(("route", "retries"), [("auto", 0), ("auto", 1), ("review", 0)])
def test_review_cannot_replace_an_edit_with_its_own_unchanged_source(route, retries):
    request = {
        "messages": [TASK],
        "tools": [tool("edit")],
        "tool_choice": {"type": "function", "function": {"name": "edit"}},
        "spec_harness": {"route": route},
    }
    drafts = []

    def complete(role, payload):
        review = "response_format" in payload
        drafts.append((role, review))
        if review:
            new = "return a" if len(drafts) == 2 else "return repaired"
            return reply(
                content=json.dumps(
                    {
                        "repairs": [
                            {
                                "id": "tool.1",
                                "reason": "Revise exact replacement.",
                                "changes": [{"key": "newString", "value": new}],
                            }
                        ],
                    }
                )
            )
        assert payload["tool_choice"] == request["tool_choice"]
        return reply(edit(new="return draft" if role == "weak" else "return repaired"))

    options = {
        "complete": complete,
        "policy": {
            "review_mode": "selective",
            "fallback_on_invalid": True,
            "review_retries": retries,
        },
        "session_id": "review-noop",
        "step_index": 1,
    }
    if route == "review":
        with pytest.raises(StepError, match="review produced an edit without a change") as exc:
            run_step(request, **options)
        calls = exc.value.calls
        assert drafts == [("weak", False), ("strong", True)]
    else:
        result, decision = run_step(request, **options)
        calls = decision["calls"]
        assert result["choices"][0]["message"]["tool_calls"] == [edit(new="return repaired")]
        assert drafts == [("weak", False), ("strong", True), ("strong", bool(retries))]
        assert calls[-1]["phase"] == ("review" if retries else "fallback")
        assert calls[-1]["status"] == "ok"
    assert calls[1]["status"] == "invalid"
    assert calls[1]["invalid_reason"] == "review produced an edit without a change"


@pytest.mark.parametrize(
    "items,match",
    [
        ([{"id": "tool.1", "changes": [{"key": "path", "value": 3}]}], "required contract repair"),
        (
            [
                {
                    "id": "tool.1",
                    "changes": [{"key": "path", "value": 3}, {"key": "path", "value": "a.py"}],
                }
            ],
            "more than once",
        ),
        (
            [
                {"id": "tool.1", "changes": [{"key": "path", "value": 3}]},
                {"id": "tool.1", "changes": [{"key": "path", "value": "a.py"}]},
            ],
            "duplicate segment",
        ),
        (
            [{"id": "tool.1", "changes": [{"key": "path", "value": 3}, {"remove": "missing"}]}],
            "missing argument",
        ),
        (
            [{"id": "tool.2", "changes": [{"key": "path", "value": "fixed"}]}],
            "target-specific repair schema",
        ),
    ],
)
def test_noop_does_not_mask_required_or_invalid_repairs(items, match):
    schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
        "additionalProperties": False,
    }
    with pytest.raises(StepError, match=match) as exc:
        run(
            reply(action("edit", {"path": 3})),
            tools=[tool("edit", schema)],
            approve=lambda _: [{**item, "reason": "Fix"} for item in items],
        )
    assert (
        match in exc.value.calls[-1]["invalid_reason"]
        and exc.value.calls[-1]["status"] == "invalid"
    )
