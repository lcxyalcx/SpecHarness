"""Fifteen isolated SpecAgent and benchmark-tool repairs.

Each reference contains the source symbol at REVISION, with just its local
dependencies and standard-library imports. Three tasks have historical starting
points. For the others, the exact edits below reconstruct a missing behavior.
"""

from pathlib import Path
from textwrap import dedent

from engineering_case import EngineeringCase

REVISION = "2c08d0a7a5423e1949bacf1a1fae5fc65a8fb954"
SNAPSHOTS = Path(__file__).with_name("engineering_fixtures") / "tools"
PROTOCOL = "src/specagent/protocol/"
BENCH = "benchmarks/specharness_live/"


def _variant(reference, edits):
    for old, new in edits:
        if reference.count(old) != 1:
            raise ValueError(f"Ambiguous engineering fixture edit: {old!r}")
        reference = reference.replace(old, new)
    return reference


def _task(
    snapshot,
    path,
    symbol,
    requirement,
    adapter,
    smoke,
    checks,
    probe,
    hidden,
    hint,
    *,
    initial=(),
    proposal=(),
    origin="reconstruction",
):
    reference = (SNAPSHOTS / f"{snapshot}.txt").read_text(encoding="utf-8")
    if origin == "reconstruction":
        baseline = _variant(reference, initial)
    else:
        baseline = (SNAPSHOTS / f"{snapshot}.base.txt").read_text(encoding="utf-8")
    return EngineeringCase(
        path=path,
        revision=REVISION,
        symbol=symbol,
        requirement=requirement,
        adapter="import json\nfrom core import target\n\n" + dedent(adapter).strip() + "\n",
        initial=baseline,
        proposal=_variant(reference, proposal),
        reference=reference,
        smoke=smoke,
        checks=checks,
        probe=probe,
        hidden=hidden,
        origin=origin,
        hint=hint,
    )


CASES = {
    "tools-radix-sessions": _task(
        "radix",
        PROTOCOL + "prefix_reuse.py",
        "cached_input_tokens",
        "Isolate prefixes by session, with separate nested, verification and repair "
        "backbones. Process each session in request order, keeping the original input order "
        "in the returned counts. Exclude fresh candidates and repair notes from reuse.",
        """
        def apply(value):
            # Each JSON row is [session, order, family, input_tokens, optional candidate].
            rows = [target.ReuseRequest(s, (i,), f, n, *extra)
                    for s, i, f, n, *extra in json.loads(value)]
            return json.dumps(target.cached_input_tokens(rows), separators=(",", ":"))
        """,
        ('[["a",0,"nested",4],["a",1,"nested",7]]', "[0,4]"),
        (
            ('[["a",0,"nested",8],["b",0,"nested",5]]', "[0,0]"),
            ('[["a",0,"verify",9,2],["b",0,"verify",8,1],["a",1,"verify",10,2]]', "[0,0,7]"),
        ),
        ('[["a",2,"nested",8],["a",1,"nested",3]]', "[3,0]"),
        (
            ('[["a",3,"repair",315],["a",1,"repair",310],["a",2,"nested",8]]', "[10,0,0]"),
            ('[["a",1,"verify",9,3],["b",1,"verify",10,3],["a",0,"verify",5,2]]', "[3,0,0]"),
        ),
        "Group by session, compute maxima by each request's order and store by original index.",
        initial=(
            ("by_session[request.session]", "by_session[request.family]"),
            ("sorted(indices, key=lambda i: (requests[i].order, i))", "indices"),
        ),
        proposal=(("sorted(indices, key=lambda i: (requests[i].order, i))", "indices"),),
    ),
    "tools-retry-billing": _task(
        "attempts",
        PROTOCOL + "accounting.py",
        "transport_attempt_count",
        "Recover missing charged dispatch attempts from the highest recorded attempt index "
        "for each request. A repeated index must not erase an observed dispatch. Count "
        "anonymous charged spans individually, skipping uncharged records.",
        """
        from types import SimpleNamespace

        def apply(value):
            # Each JSON row is [request id, attempt index, 1 if charged].
            spans = [SimpleNamespace(request_id=key, transport_attempt_index=index,
                                     charge_inference=bool(billed))
                     for key, index, billed in json.loads(value)]
            return str(target.transport_attempt_count(spans))
        """,
        ('[["a",1,1]]', "1"),
        (('[["a",3,1],["a",1,1]]', "3"), ('[["b",4,0],["z",2,1],[null,9,1]]', "3")),
        ('[["a",1,1],["a",1,1]]', "2"),
        (('[["z",1,1],["z",1,1],["c",4,1]]', "6"), ('[["a",2,1],["a",1,1],["a",1,1]]', "3")),
        "A request's count is bounded below by both the row count and highest index.",
        initial=(
            ("max(len(group), max(item.transport_attempt_index for item in group))", "len(group)"),
        ),
        proposal=(
            (
                "max(len(group), max(item.transport_attempt_index for item in group))",
                "group[-1].transport_attempt_index",
            ),
        ),
    ),
    "tools-schema-links": _task(
        "schema",
        PROTOCOL + "evidence.py",
        "_has_external_reference",
        "Detect external JSON Schema links at every nesting depth, including lists, for "
        "$ref, $dynamicRef and $recursiveRef. A string starting with # is local. Ignore "
        "non-string references and unrelated fields.",
        """
        def apply(value):
            return "external" if target._has_external_reference(json.loads(value)) else "local"
        """,
        ('{"$ref":"#/definitions/Item"}', "local"),
        (
            ('{"oneOf":[{"$ref":"other.json"}]}', "external"),
            ('{"properties":{"nested":{"$dynamicRef":"data.json#thing"}}}', "external"),
        ),
        ('{"allOf":[{"$ref":"#x"},{"$dynamicRef":"lib.json"}]}', "external"),
        (
            ('{"items":{"$recursiveRef":"sibling.json"}}', "external"),
            ('[{"$recursiveRef":"../defs.json"},{"$ref":"#a"}]', "external"),
            ('{"description":"x.json","$recursiveRef":null}', "local"),
        ),
        "Inspect all three reference keywords recursively in objects and arrays.",
        initial=(
            ('("$ref", "$dynamicRef", "$recursiveRef")', '("$ref",)'),
            (
                "return isinstance(schema, list) and "
                "any(_has_external_reference(value) for value in schema)",
                "return False",
            ),
        ),
        proposal=(('("$ref", "$dynamicRef", "$recursiveRef")', '("$ref", "$dynamicRef")'),),
    ),
    "tools-verdict-framing": _task(
        "verdict",
        PROTOCOL + "verifier.py",
        "_coerce_verdict_object",
        "Parse plain and fenced verifier JSON objects. If a truncated optional final "
        "replacement_action spoils otherwise valid JSON, keep the complete verdict and "
        "report the dropped suffix. Reject scalar roots and other malformed data.",
        """
        def apply(value):
            try:
                data, dropped = target._coerce_verdict_object(value)
            except ValueError:
                return "invalid"
            return ("dropped:" if dropped else "intact:") + json.dumps(
                data, sort_keys=True, separators=(",", ":"))
        """,
        ('{"ok":true}', 'intact:{"ok":true}'),
        (
            ('{"ok":false,"replacement_action":{"tool":', 'dropped:{"ok":false}'),
            ('```json\n{"ok":false}\n```', 'intact:{"ok":false}'),
        ),
        ('{"steps":1, "replacement_action" :[', 'dropped:{"steps":1}'),
        (
            ('```json\n{"keep":2, "replacement_action":\n```', 'dropped:{"keep":2}'),
            ('{"steps":1,"other":', "invalid"),
            ("[1,2]", "invalid"),
        ),
        "On parse failure, retry only the complete object preceding the optional final action.",
        initial=(
            (
                "matches = list(re.finditer(r',\\s*\"replacement_action\"\\s*:', text))",
                "matches = []",
            ),
        ),
    ),
    "tools-filtered-response": _task(
        "filter",
        "src/specagent/runtime/gateway.py",
        "_filter_tool_calls",
        "When the gateway removes a tool call, clear the batch's content and both "
        "reasoning fields from the filtered copy. Retain the original message unchanged, "
        "keep approved calls in order and preserve content on unfiltered batches.",
        """
        def apply(value):
            # JSON [call IDs, allowed IDs, provider-specific reasoning key].
            ids, allowed, key = json.loads(value)
            message = {"tool_calls": [{"id": i} for i in ids], key: "brief", "content": "draft"}
            response = {"choices": [{"message": message}]}
            result = target._filter_tool_calls(response, set(allowed))
            filtered = result["choices"][0]["message"]
            if len(message["tool_calls"]) != len(ids) or key not in message:
                return "mutated"
            return json.dumps([[call["id"] for call in filtered["tool_calls"]],
                               filtered.get("content"), key in filtered], separators=(",", ":"))
        """,
        ('[["r"],["r"],"reasoning"]', '[["r"],"draft",true]'),
        (
            ('[["r","w"],["r"],"reasoning_content"]', '[["r"],null,false]'),
            ('[["m"],[],"reasoning_content"]', "[[],null,false]"),
        ),
        ('[["w","r"],["r"],"reasoning"]', '[["r"],null,false]'),
        (
            ('[[1,2,3],["3","1"],"reasoning"]', "[[1,3],null,false]"),
            ('[["x"],[],"reasoning"]', "[[],null,false]"),
        ),
        "Apply both provider-specific removals whenever any call is filtered out.",
        initial=(
            ('        message.pop("reasoning", None)\n', ""),
            ('        message.pop("reasoning_content", None)\n', ""),
        ),
        proposal=(('        message.pop("reasoning", None)\n', ""),),
    ),
    "tools-cache-provenance": _task(
        "cache",
        PROTOCOL + "cache_report.py",
        "apply_sglang_cache_report",
        "For supported SGLang models, treat missing cache details as a measured zero only "
        "on live openai_usage records with known input usage. Preserve missing or "
        "truncated metadata, other providers and already measured cache values.",
        """
        from dataclasses import dataclass

        @dataclass
        class Usage:
            provenance: str
            input_status: target.QuantityStatus
            cached_status: target.QuantityStatus
            cached_input_tokens: int

        def apply(value):
            # model | usage source | input status | cache hits (? for missing)
            model, origin, status, hits = value.split("|")
            cached = "unknown" if hits == "?" else "measured"
            item = Usage(origin, target.QuantityStatus(status), target.QuantityStatus(cached),
                         0 if hits == "?" else int(hits))
            mapped = target.apply_sglang_cache_report(item, model_id=model)
            return f"{mapped.provenance}:{mapped.cached_status.value}:{mapped.cached_input_tokens}"
        """,
        ("other|openai_usage|measured|?", "openai_usage:unknown:0"),
        (
            ("Qwen3.5-4B|openai_usage|measured|?", "sglang_prefix_cache:measured:0"),
            ("Qwen3.5-4B|truncated|measured|?", "truncated:unknown:0"),
        ),
        ("Qwen3.5-397B-A17B|summary|measured|?", "summary:unknown:0"),
        (
            ("Qwen3.5-4B|replayed|measured|?", "replayed:unknown:0"),
            ("Qwen3.5-397B-A17B|openai_usage|measured|8", "sglang_prefix_cache:measured:8"),
            ("Qwen3.5-4B|openai_usage|unknown|?", "openai_usage:unknown:0"),
        ),
        "Separate the absence of a cache field in live usage from a truncated log.",
        initial=(('if parsed.provenance != "openai_usage":', "if parsed.provenance:"),),
        proposal=(
            ('        if parsed.provenance != "openai_usage":\n            return parsed\n', ""),
        ),
    ),
    "tools-session-source": _task(
        "identity",
        "src/specagent/server.py",
        "request_session_identity",
        "Resolve gateway session identity case-insensitively using x-specagent-session-id "
        "before x-session-id. With no usable header, prefer the first non-null system "
        "message over user messages regardless of their order. Reject missing identity.",
        """
        def apply(value):
            # JSON [headers, [[role, content], ...]]. Return the selected source.
            headers, rows = json.loads(value)
            request = {"messages": [{"role": role, "content": content} for role, content in rows]}
            try:
                return target.request_session_identity(request, headers)[1]
            except ValueError:
                return "missing"
        """,
        ('[{},[["user","a"]]]', "user_message_hash"),
        (
            ('[{"X-Session-ID":"s"},[["system","sys"]]]', "x-session-id"),
            ('[{},[["user","q"],["system","role"]]]', "system_message_hash"),
        ),
        ('[{"x-session-id":"a","X-SpecAgent-Session-ID":"b"},[]]', "x-specagent-session-id"),
        (
            ('[{},[["system",null],["user","q"],["system","d"]]]', "system_message_hash"),
            ('[{"X-SESSION-ID":"z"},[]]', "x-session-id"),
            ('[{},[["assistant","a"]]]', "missing"),
        ),
        "Normalize header names before checking precedence and loop over roles before messages.",
        initial=(
            ("key.lower(): value", "key: value"),
            ('("system", "user")', '("user", "system")'),
        ),
    ),
    "tools-context-view": _task(
        "projection",
        PROTOCOL + "context.py",
        "render_step",
        "Keep a pending step marked pending in projected history. Include the step's "
        "optional note for mixed thinking, for a private view consumed by the same actor "
        "or on explicit force. Suppress absent notes even on force.",
        """
        from enum import Enum
        from types import SimpleNamespace

        Role = Enum("Role", {"weak": "weak", "strong": "strong"})

        def apply(value):
            # actor, consumer, ContextPolicy, pending flag, force flag, note (- if absent)
            actor, consumer, policy, pending, force, note = value.split()
            step = SimpleNamespace(actor=Role(actor), action="read", terminal=False,
                                   observation="ok", metadata={"pending": bool(int(pending))},
                                   reasoning="" if note == "-" else note)
            record = target.render_step(step, consumer=Role(consumer),
                                        policy=target.ContextPolicy(policy),
                                        force_reasoning=bool(int(force)))
            state = "pending" if record.get("pending") else "final"
            return state + "/" + record.get("reasoning", "-")
        """,
        ("weak strong action_observation_only 0 0 msg", "final/-"),
        (
            ("weak weak private_thinking 1 0 memo", "pending/memo"),
            ("weak strong private_thinking 1 0 note", "pending/-"),
        ),
        ("strong weak mixed_thinking 1 0 hint", "pending/hint"),
        (
            ("strong weak action_observation_only 0 1 memo", "final/memo"),
            ("weak strong private_thinking 1 1 msg", "pending/msg"),
            ("strong weak mixed_thinking 0 1 -", "final/-"),
        ),
        "The pending marker and note visibility are independent. Force overrides the view policy.",
        initial=(
            (
                '    if (step.metadata or {}).get("pending"):\n        record["pending"] = True\n',
                "",
            ),
            ("force_reasoning or _include_reasoning", "_include_reasoning"),
        ),
        proposal=(("force_reasoning or _include_reasoning", "_include_reasoning"),),
    ),
    "tools-moe-prefill": _task(
        "experts",
        PROTOCOL + "hbm.py",
        "unique_routed_expert_bounds",
        "Estimate a prefill interval of unique routed experts per layer. Dense models and "
        "empty prefill read no routed experts. For MoE, use top-k as the lower bound and "
        "cap top-k times tokens at available experts without inverting the interval.",
        """
        from types import SimpleNamespace

        def apply(value):
            # model family, top-k, total experts, prefill tokens
            family, top, count, tokens = value.split()
            arch = SimpleNamespace(is_moe=family == "moe", num_experts_per_tok=int(top),
                                   num_experts=int(count))
            lower, upper = target.unique_routed_expert_bounds(arch, int(tokens))
            return f"{lower}..{upper}"
        """,
        ("moe 2 16 1", "2..2"),
        (("moe 10 512 60", "10..512"), ("dense 2 8 12", "0..0")),
        ("moe 8 4 3", "8..8"),
        (("moe 2 5 3", "2..5"), ("moe 3 7 0", "0..0"), ("moe 4 64 7", "4..28")),
        "Saturate the upper estimate at expert capacity, then enforce a nonempty MoE interval.",
        initial=(("upper = min(n_exp, topk * tokens)", "upper = topk * tokens"),),
    ),
    "tools-usage-pricing": _task(
        "cost",
        BENCH + "report_task_types.py",
        "_standard_cost",
        "Report only reliable full costs for real coding trials. An unpriced step, "
        "invalid explicit step price or empty zero-cost trace leaves the cost unknown. "
        "Allow historical known-only totals and synthetic estimates. Validate numeric amounts.",
        """
        def apply(value):
            # JSON [is_synthetic, detail]. Output JSON number or null.
            synthetic, detail = json.loads(value)
            return json.dumps(target._standard_cost({"detail": detail}, synthetic))
        """,
        ('[false,{"known_cost_usd":2}]', "2"),
        (
            ('[false,{"unpriced_steps":1,"known_cost_usd":5}]', "null"),
            ('[true,{"unpriced_steps":2,"known_cost_usd":6}]', "6"),
        ),
        ('[false,{"steps":[{"cost_usd":null}],"cost_usd":3}]', "null"),
        (
            ('[false,{"steps":[{"cost_usd":-1}],"known_cost_usd":1}]', "null"),
            ('[false,{"steps":[{}],"cost_usd":7,"known_cost_usd":2}]', "7"),
            ('[false,{"steps":[],"known_cost_usd":0}]', "null"),
        ),
        "Validate the price on every step before trusting a non-null aggregate.",
        initial=(
            ('detail.get("unpriced_steps") or (', "("),
            ('steps = detail.get("steps")', "steps = None"),
        ),
        proposal=(('steps = detail.get("steps")', "steps = None"),),
    ),
    "tools-delegation-index": _task(
        "delegation",
        BENCH + "compare_delegation.py",
        "_load",
        "Validate the frozen delegation study before pairing runs. V2 cannot include "
        "delegate_actions, even an empty list. A call_limit verdict must have exactly "
        "12 provider attempts in either version. Preserve valid V3 rows and other verdicts.",
        """
        import io

        def apply(value):
            # A single normalized trial, no disk access. Format:
            # version, attempts, verdict, whether delegate_actions is present (0/1)
            version, calls, verdict, actions = value.split()
            row = dict(case_id="example", round=1, arm="adaptive", provider_attempts=int(calls),
                       cost_usd=1, verdict=verdict, pricing_complete=True, elapsed_ms=30)
            if actions == "1":
                row["delegate_actions"] = []

            class Folder:
                def __truediv__(self, name):
                    return self

                def open(self, **kwargs):
                    return io.StringIO(json.dumps(row))

            design = dict.fromkeys(target.DESIGN)
            design["max_calls_per_trial"] = 12
            target._manifest = lambda _: dict(design, suite="delegated-readonly-" + version,
                                              completed_trials=1, attempts=int(calls),
                                              standard_usd=1)
            target._summaries = lambda _: 0
            target.build_report = lambda plan, rows: {
                "study": {"expected_trials": 1}, "paired_vs_fixed": {"adaptive": {}},
                "cases": [{"id": "a", "fixture_id": "example", "round": 1,
                           "arms": {"adaptive": rows[0]}}]}
            try:
                target._load(Folder(), version, design)
            except ValueError:
                return "invalid"
            return "valid"
        """,
        ("v2 6 success 0", "valid"),
        (("v2 4 success 1", "invalid"), ("v3 12 call_limit 1", "valid")),
        ("v3 7 call_limit 1", "invalid"),
        (
            ("v2 11 call_limit 0", "invalid"),
            ("v3 5 success 1", "valid"),
            ("v3 13 success 0", "invalid"),
        ),
        "Validate version-specific columns and check the verdict against the exact call budget.",
        origin="209c1195c78d98b32e15d5b24a9b956d874c38c0",
        proposal=(
            (
                '                or (trial["verdict"] == "call_limit" and '
                'trial["provider_attempts"] != 12)\n',
                "",
            ),
        ),
    ),
    "tools-hash-literals": _task(
        "grammar",
        BENCH + "coverage_live.py",
        "check_subject",
        "The expression checker rejects valid strings containing a hash sign. Accept "
        "literal hashes without permitting Python comments. Preserve the expression rules "
        "and multiplier limit, accepting a caller-specified positive limit when supplied.",
        """
        def apply(value):
            # Format: limit|expression. Parse only, never execute the submitted expression.
            limit, expression = value.split("|", 1)
            options = {} if limit == "100" else {"max_multiplier": int(limit)}
            try:
                target.check_subject("def apply(value): return " + expression, **options)
            except (TypeError, ValueError, SyntaxError):
                return "rejected"
            return "accepted"
        """,
        ("100|value.lower()", "accepted"),
        (("100|value.removeprefix('#')", "accepted"), ("100|value # comment", "rejected")),
        ("100|value.count('#') # note", "rejected"),
        (
            ("120|value * 120", "accepted"),
            ("100|value * 101", "rejected"),
            ('100|value.split("#")', "accepted"),
        ),
        "Check actual Python comment tokens instead of searching raw characters.",
        origin="4bfdd4aedc4537cb4763ed2efbefc9f49b138d25",
    ),
    "tools-study-progress": _task(
        "progress",
        BENCH + "run_coding_study.py",
        "CodingStudy.record_progress",
        "Use the scheduled session-to-case mapping for progress. Session IDs can be "
        "opaque and a case can have multiple rounds. A case is complete only once all "
        "its sessions are finished. Keep the case order and report the finished count.",
        """
        from types import SimpleNamespace

        class MemoryPath:
            def __truediv__(self, name):
                return self

            def with_suffix(self, suffix):
                return self

            def replace(self, path):
                pass

        def apply(value):
            # Each JSON entry is [session id, case id, finished (0/1)] in plan order.
            rows = json.loads(value)
            run = SimpleNamespace(cases=list(dict.fromkeys(r[1] for r in rows)),
                                  identities={s: {"case_id": c} for s, c, _ in rows},
                                  finished={s for s, _, done in rows if done},
                                  budget=SimpleNamespace(folder=MemoryPath(), report=lambda: {}))
            target.budget = SimpleNamespace(write_json=lambda path, data: None)
            plan = {}
            target.record_progress(run, plan)
            return str(plan["completed_trials"]) + ":" + ",".join(plan["complete_cases"])
        """,
        ('[["s1","a",0]]', "0:"),
        (
            ('[["s1","a",1],["s2","b",0]]', "1:a"),
            ('[["x1","x",1],["x2","x",0]]', "1:"),
        ),
        ('[["q","b",1],["w","a",1],["r","b",0]]', "2:a"),
        (
            ('[["1","a",0],["2","a",1],["3","c",1]]', "2:c"),
            ('[["1","b",1],["2","a",1],["3","b",1]]', "3:b,a"),
        ),
        "Compute the set of unfinished case IDs from the entire schedule, then exclude them.",
        origin="658e9b32a8a9a24e6e4e8269c6d75458ece822ed",
        proposal=(
            (
                "if cid not in remaining",
                'if any(j["case_id"] == cid and s in self.finished '
                "for s, j in self.identities.items())",
            ),
        ),
    ),
    "tools-cli-finish": _task(
        "finish",
        BENCH + "opencode_trial.py",
        "_finish_reason",
        "Track CLI exit. Each step_start clears any "
        "previous finish. A final stop and zero exit mean completed. Aborts and output "
        "limits mean cli_incomplete, other errors or a nonzero exit mean cli_error. "
        "Ignore malformed log lines.",
        """
        from types import SimpleNamespace

        def apply(value):
            # Exit code followed by events. start, stop, tool-calls, bad (malformed line),
            # or error/KIND. The adapter provides a read-only in-memory log.
            code, *events = value.split()
            lines = []
            for event in events:
                if event == "bad":
                    lines.append("non-json")
                elif event == "start":
                    lines.append(json.dumps({"type": "step_start"}))
                elif event.startswith("error/"):
                    lines.append(json.dumps({"type": "error", "error": {"type": event[6:]}}))
                else:
                    lines.append(json.dumps({"type": "step_finish", "part": {"reason": event}}))
            path = SimpleNamespace(read_text=lambda **kwargs: chr(10).join(lines))
            return target._finish_reason(path, int(code))
        """,
        ("0 start stop", "completed"),
        (("0 start stop start", "cli_incomplete"), ("2 stop", "cli_error")),
        ("0 bad stop start tool-calls", "cli_incomplete"),
        (
            ("0 start error/aborted", "cli_incomplete"),
            ("1 error/output-limit", "cli_incomplete"),
            ("0 error/provider", "cli_error"),
        ),
        "Track the current step only and distinguish handled interruptions from provider errors.",
        initial=(
            ('        if event.get("type") == "step_start":\n            reason = None\n', ""),
            (
                '            if kind in {"output-limit", "aborted"}:\n'
                '                return "cli_incomplete"\n',
                "",
            ),
        ),
        proposal=(
            (
                '            if kind in {"output-limit", "aborted"}:\n'
                '                return "cli_incomplete"\n',
                "",
            ),
        ),
    ),
    "tools-paired-cost": _task(
        "pairing",
        BENCH + "report_v3.py",
        "pairs",
        "Compare strategy outcomes within each distinct (round, case) cell. Cases "
        "in different rounds and cases in one round stay distinct. "
        "Count wins and losses even when pricing is unavailable, but exclude such pairs "
        "from paired spend.",
        """
        def apply(value):
            # JSON rows [round,case,adaptive success,weak success,adaptive price or null].
            # Output n, wins, losses, priced pairs and priced adaptive spend, in that order.
            records = []
            for n, case, adaptive, weak, cost in json.loads(value):
                arms = (("adaptive", adaptive), ("weak_only", weak), ("strong_only", 1))
                for arm, passed in arms:
                    amount = cost if arm == "adaptive" else 1
                    records.append(dict(round=n, case=case, arm=arm,
                                        counters=dict(success=passed, unpriced=amount is None,
                                                      cost_units=amount)))
            result = target.pairs(records)[0]
            fields = ("n", "win", "loss", "priced_pairs", "left_priced_cost_units")
            return ",".join(str(result.get(k, 0)) for k in fields)
        """,
        ('[[1,"a",1,0,3]]', "1,1,0,1,3"),
        (
            ('[[1,"a",1,0,2],[2,"a",0,1,4]]', "2,1,1,2,6"),
            ('[[1,"a",1,0,null],[1,"b",1,1,2]]', "2,1,0,1,2"),
        ),
        ('[[2,"b",0,0,4],[2,"c",0,1,null],[2,"a",1,0,3]]', "3,1,1,2,7"),
        (
            ('[[1,"x",1,1,3],[1,"y",0,1,4],[2,"y",1,0,2]]', "3,1,1,3,9"),
            ('[[2,"p",1,0,null],[2,"q",0,1,null]]', "2,1,1,0,0"),
        ),
        "Key the comparison by the pair of round and case identifiers.",
        initial=(('cells[r["round"], r["case"]]', 'cells[r["case"]]'),),
        proposal=(('cells[r["round"], r["case"]]', 'cells[r["round"]]'),),
    ),
}
