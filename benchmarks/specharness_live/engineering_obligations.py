"""Frozen public behavior maps for the original 30 engineering tasks.

Each pair names the behavior exercised by the two initial checks and by the
preservation check. Additional entries describe a gap and supply a public
challenge example. With no gap L stress-tests the first behavior. This is a
scripted coverage designer, never a detector trained on live model behavior.
"""

# An omitted third entry means no known gap. A string reuses the K probe for
# that gap. An explicit (behavior, example) pair changes the tested branch.
MAPS = {
    "_read_text": (
        "Use the offset and retain empty output.",
        "Keep plain text intact.",
        "A next_offset key makes even the first page partial.",
        ("Retain numbered lines.", ("Read file y.py\n  1: one\n  2: two", "full:one\ntwo")),
    ),
    "_confirmed": (
        "Reject all-skipped runs and contradictory output.",
        "Allow partial skips.",
        "Reject explicit error counts.",
        ("Accept plain successful summaries.", ("8 passed", "pass")),
    ),
    "_valid_delegation_receipt": (
        "Reject blank targets and results.",
        "Keep valid read evidence.",
        "Check all entries, even after a valid one.",
        ("Disallow unrelated tools.", ('[["write_file","notes","done"]]', "invalid")),
    ),
    "_policy_matches": (
        "Require stable roles and reject parent IDs.",
        "Permit a valid parent and delegate.",
        "Retain identity across interleaved calls.",
        ("Require positive IDs.", ('[["delegate",0,"critical"]]', "invalid")),
    ),
    "resolve_mode": (
        "Select the new automatic modes by task intent.",
        "Preserve automatic bug comparison.",
        ("Respect manual selection.", ("independent|repair sorting", "independent")),
    ),
    "parse_cases": (
        "Reject empty arrays and duplicate case names.",
        "Accept valid manifests.",
        "Name duplicate sessions across cases.",
        ("Explain invalid IDs.", ('[{"id":""}]', "Each case needs a valid ID.")),
        (
            "Identify invalid arm sessions.",
            ('[{"id":"t","adaptive":false}]', "Invalid adaptive session ID for t."),
        ),
    ),
    "_runner": (
        "Infer pytest from file selectors.",
        "Default ordinary methods to unittest.",
        ("Recognize parameterized methods without paths.", ("Run test_decode[latin]", "pytest")),
        ("Honor explicit names over selectors.", ("unittest test_items.py::test_add", "unittest")),
    ),
    "_diagnostics": (
        "Keep only failed or errored cases.",
        "Keep both non-passing examples.",
        "Preserve a skipped case from the latest attempt.",
        ("Retain only the last two failures.", ("SEPF", "EF")),
    ),
    "_telemetry": (
        "Retain initial route assessment fields.",
        "Leave missing assessments absent.",
        (
            "Drop any unlisted field.",
            ('{"extra":"discard","kind":"plan"}', "simple|2|weak|plan|[]|local"),
        ),
    ),
    "_check": (
        "A missing error or skipped failure blocks delivery.",
        "A later pass of the same test resolves it.",
        "Require the exact parameterized ID.",
        ("Exclude collection errors.", ("Esetup|Ptest_data", "passed")),
    ),
    "eligible": (
        "Skip bare named runs.",
        "Plan implementation requests.",
        ("Plan follow-up fixes.", ("Run test_parse and fix the parser", "plan")),
    ),
    "Handler.handle_request": (
        "Do not reply to aborted or broken clients.",
        "Keep reset clients silent.",
        "Bad requests produce a 400.",
        ("Preserve unrelated connection failures.", ("refused|remote API offline", "500")),
    ),
    "within": (
        "Normalize resolution errors from the OS.",
        "Keep valid paths.",
        "Chain runtime symlink loops.",
    ),
    "extract": (
        "Retain original lines with named selectors.",
        "Use planner text for unnamed checks.",
    ),
    "DemoModels.complete": (
        "Retain each draft by path across turns.",
        "Ignore non-write actions.",
        "Use the original, uncorrected text.",
    ),
    "cached_input_tokens": (
        "Separate sessions and exclude verification candidates.",
        "Reuse earlier nested prefixes within a session.",
        "Process requests in index order.",
        ("Exclude the repair note.", ('[["a",0,"repair",305],["a",1,"repair",312]]', "[0,5]")),
    ),
    "transport_attempt_count": (
        "Count charged attempts and anonymous records.",
        "Keep a single charged attempt.",
        "Count repeated dispatches separately.",
    ),
    "_has_external_reference": (
        "Find nested ordinary and dynamic links.",
        "Allow local references.",
        (
            "Detect recursive references inside lists.",
            ('{"anyOf":[{"$recursiveRef":"defs.json#item"}]}', "external"),
        ),
        ("Ignore non-string references.", ('{"$ref":42,"label":"foo.json"}', "local")),
    ),
    "_coerce_verdict_object": (
        "Keep verdict objects when fenced or truncated at the optional replacement.",
        "Preserve plain objects.",
        ("Reject scalar JSON.", ("42", "invalid")),
        ("Reject unrelated truncations.", ('{"answer":', "invalid")),
    ),
    "_filter_tool_calls": (
        "Clear reasoning_content and text on filtered calls.",
        "Leave unfiltered messages intact.",
        "Remove reasoning on filtered messages.",
    ),
    "apply_sglang_cache_report": (
        "Fill missing live cache usage only, excluding truncated usage.",
        "Respect other providers.",
        "Do not rewrite summary provenance.",
        (
            "Keep existing cache measurements.",
            ("Qwen3.5-4B|openai_usage|measured|4", "sglang_prefix_cache:measured:4"),
        ),
    ),
    "request_session_identity": (
        "Resolve header casing and prefer system identity.",
        "Fall back to user identity.",
        "Prefer the specific session header.",
        ("Reject absent identity.", ("[{},[]]", "missing")),
    ),
    "render_step": (
        "Preserve pending and enforce private note visibility.",
        "Hide notes by default.",
        "Include notes for mixed thinking.",
        (
            "Force notes across consumers.",
            ("weak strong action_observation_only 1 1 why", "pending/why"),
        ),
        ("Do not invent a forced note.", ("weak weak private_thinking 1 1 -", "pending/-")),
    ),
    "unique_routed_expert_bounds": (
        "Cap routed experts and handle dense models.",
        "Respect the single-token lower bound.",
        "Do not invert bounds when experts are scarce.",
        ("Empty prefill uses no experts.", ("moe 1 16 0", "0..0")),
    ),
    "_standard_cost": (
        "Distinguish synthetic and unpriced real costs.",
        "Preserve historical totals.",
        "Reject invalid per-step prices.",
        (
            "Reject an empty zero trace.",
            ('[false,{"steps":[],"known_cost_usd":0,"unpriced_steps":0}]', "null"),
        ),
    ),
    "_load": (
        "Reject v2 action lists and preserve valid v3 call limits.",
        "Preserve valid v2 success.",
        "Reject premature call limits.",
    ),
    "check_subject": (
        "Accept literal hashes but reject comments.",
        "Preserve valid expressions.",
        ("Honor custom multiplier limits.", ("110|value * 108", "accepted")),
    ),
    "CodingStudy.record_progress": (
        "Track multi-round completion with opaque IDs.",
        "Leave unfinished sessions pending.",
    ),
    "_finish_reason": (
        "Clear previous finishes and check exit status.",
        "Accept a successful stop.",
        ("Treat aborted steps as incomplete.", ("0 error/aborted", "cli_incomplete")),
        ("Treat output limits as incomplete.", ("0 start error/output-limit", "cli_incomplete")),
        ("Distinguish unrelated errors.", ("0 bad error/service", "cli_error")),
    ),
    "pairs": (
        "Group by both dimensions and exclude missing prices only from spend.",
        "Count an individual priced win.",
    ),
}
