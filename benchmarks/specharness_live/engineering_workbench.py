"""Fifteen workbench tasks anchored to the actual before/after symbols in SpecHarness.

The fixed context in each snapshot contains imports, helper functions and small
stand-ins for external resources. Only the named historical function differs
between the base and reference. Candidate mistakes are simulated for offline runs.
"""

from pathlib import Path

from engineering_case import EngineeringCase

_ROOT = Path(__file__).with_name("engineering_fixtures") / "workbench"


def _case(name, requirement, adapter, smoke, checks, probe, hidden, hint, substitutions=()):
    snapshot = (_ROOT / f"{name}.txt").read_text(encoding="utf-8")
    metadata, body = snapshot.split("\n\n", 1)
    fields = dict(row[2:].split(": ", 1) for row in metadata.splitlines())
    common, variants = body.split("# --- Before ---\n")
    base, fixed = variants.split("\n\n# --- After ---\n")
    proposal = fixed
    for old, new in substitutions:
        if proposal.count(old) != 1:
            raise ValueError(f"Ambiguous scripted change in {name}")
        proposal = proposal.replace(old, new)
    return EngineeringCase(
        path=fields["File"],
        symbol=fields["Symbol"],
        origin=fields["Base"],
        revision=fields["Fixed"],
        requirement=requirement,
        adapter=adapter,
        initial=common + base,
        proposal=common + proposal,
        reference=common + fixed,
        smoke=smoke,
        checks=checks,
        probe=probe,
        hidden=hidden,
        hint=hint,
    )


_TASKS = {
    "read-pages": _case(
        "read-pages",
        "When extracting file contents from read receipts, only a complete file can prove "
        "that an edit is unique. Mark the receipt partial on any next_offset key or a "
        "nonzero offset. Preserve empty file content, numbered lines and ordinary text.",
        """from core.target import _read_text


def apply(value):
    result = _read_text(value)
    return "partial" if result is None else "full:" + result
""",
        ('{"text":"alpha"}', "full:alpha"),
        (
            ('{"text":"beta","offset":18}', "partial"),
            ('{"output":"","offset":0}', "full:"),
        ),
        ('{"content":"gamma","next_offset":30}', "partial"),
        (
            ('{"output":"a","offset":0,"next_offset":1}', "partial"),
            ('{"text":"tail","next_offset":null}', "partial"),
            ("Read file x.py\n  1: a\n  2: b", "full:a\nb"),
        ),
        "A first page can advertise a continuation even when its own offset is zero.",
        (('"next_offset" in obj or obj.get("offset")', 'obj.get("offset")'),),
    ),
    "test-verdict": _case(
        "test-verdict",
        "Reject test success from an OK receipt when its captured output contradicts "
        "the pass, it contains explicit nonzero failure or error counts, or every test "
        "was skipped. Preserve valid partial skips and plain successful test summaries.",
        r"""from core.target import _confirmed


def apply(value):
    return "pass" if _confirmed(value, r"\bpassed\b|^OK\b", test=True) else "reject"
""",
        ('{"ok":true,"tests_run":2,"skipped":1}', "pass"),
        (
            ('{"ok":true,"tests_run":2,"tests_skipped":2}', "reject"),
            ('{"success":true,"output":"1 failed"}', "reject"),
        ),
        ('{"exit_code":0,"errors":2}', "reject"),
        (
            ('{"ok":true,"tests_failed":1}', "reject"),
            ('{"success":true,"tests_run":5,"skipped":5}', "reject"),
            ("15 passed", "pass"),
        ),
        "A clean exit or text verdict cannot override a contradictory numeric receipt.",
        (
            (
                '            if any(obj.get(key) for key in ("tests_failed", '
                '"failed", "failures", "errors")):\n'
                "                return False\n"
                '            skipped = obj.get("skipped", obj.get("tests_skipped"))\n'
                '            if type(skipped) is int and "tests_run" in obj '
                'and skipped >= obj["tests_run"]:\n'
                "                return False\n",
                "",
            ),
        ),
    ),
    "delegate-proof": _case(
        "delegate-proof",
        "Reject a completed delegation if any evidence target or result is empty or "
        "whitespace-only. Keep nonblank strings with surrounding whitespace valid and "
        "allow evidence from read_file or glob only.",
        """import json
from core.target import _valid_delegation_receipt


def apply(value):
    # One [tool, target, result] triple for each observation.
    rows = [dict(tool=t, target=p, result=r) for t, p, r in json.loads(value)]
    reply = dict(ok=True, status="completed", output="found", evidence=rows)
    return "valid" if _valid_delegation_receipt(json.dumps(reply)) else "invalid"
""",
        ('[["read_file","src/core.py","def main()"]]', "valid"),
        (
            ('[["glob","   ","main.py"]]', "invalid"),
            ('[["read_file","core.py","\\t"]]', "invalid"),
        ),
        ('[["glob","*.py","a.py"],["read_file","a.py","\\n  "]]', "invalid"),
        (
            ('[["read_file","  a.py "," text  "]]', "valid"),
            ('[["glob","*.py","a.py"],["glob","  ","b.py"]]', "invalid"),
            ('[["edit","a.py","ok"]]', "invalid"),
        ),
        "Validate both evidence strings after trimming them in every observation.",
    ),
    "cohort-roles": _case(
        "cohort-roles",
        "Validate worker identity on every adaptive-policy step. Parent steps have neither "
        "a delegate ID nor complexity. Delegates need positive integer IDs, a routine or "
        "critical complexity, and stable complexity across all calls for the same ID.",
        """import json
from core.target import _policy_matches


def apply(value):
    # Input triples give [worker, delegate_id, delegate_complexity].
    steps = [
        dict(worker=w, delegate_id=i, delegate_complexity=c,
             requested_route="auto", route="weak", calls=[dict(role="weak")])
        for w, i, c in json.loads(value)
    ]
    return "valid" if _policy_matches("adaptive", steps) else "invalid"
""",
        ('[["parent",null,null],["delegate",1,"critical"]]', "valid"),
        (
            ('[["delegate",1,"routine"],["delegate",1,"critical"]]', "invalid"),
            ('[["parent",4,null]]', "invalid"),
        ),
        ('[["delegate",2,"routine"],["parent",null,null],["delegate",2,"critical"]]', "invalid"),
        (
            ('[["delegate",3,"critical"],["delegate",3,"routine"]]', "invalid"),
            ('[["delegate",1,"routine"],["delegate",2,"critical"]]', "valid"),
            ('[["delegate",true,"critical"]]', "invalid"),
        ),
        "Remember the first complexity for each child independently of the routing arm.",
        (("            or complexities.setdefault(child, complexity) != complexity\n", ""),),
    ),
    "delivery-mode": _case(
        "delivery-mode",
        "Resolve coverage and adaptive modes just like auto. Use compare when the "
        "prompt describes a bug, otherwise independent. Preserve manual modes.",
        """from core.target import resolve_mode


def apply(value):
    mode, prompt = value.split("|", 1)
    return resolve_mode(mode, prompt)
""",
        ("auto|repair parser", "compare"),
        (("coverage|fix a regression", "compare"), ("adaptive|add exports", "independent")),
        ("adaptive|修复启动崩溃", "compare"),
        (
            ("coverage|implement pagination", "independent"),
            ("adaptive|broken install", "compare"),
            ("standard|fix race", "standard"),
        ),
        "Keep the existing multilingual bug detector and expand its automatic modes.",
    ),
    "case-errors": _case(
        "case-errors",
        "Localize manifest validation errors for English CLI users. Use 'The manifest "
        "must include a nonempty cases array.', 'Each case needs a valid ID.', 'Duplicate "
        "case ID X.', 'Invalid ARM session ID for X.' and 'Duplicate "
        "session ID SID.' with actual identifiers. Keep validation order and scope.",
        """import json
from core.target import parse_cases


def apply(value):
    try:
        return "ok:" + str(len(parse_cases({"cases": json.loads(value)})))
    except ValueError as error:
        return str(error)
""",
        ('[{"id":"a","adaptive":"S1"}]', "ok:1"),
        (
            ("[]", "The manifest must include a nonempty cases array."),
            ('[{"id":"a"},{"id":"a"}]', "Duplicate case ID a."),
        ),
        (
            '[{"id":"a","weak_only":"s"},{"id":"b","adaptive":"s"}]',
            "Duplicate session ID s.",
        ),
        (
            (
                '[{"id":"o","strong_only":"s3","weak_only":"s3"}]',
                "Duplicate session ID s3.",
            ),
            ('[{"id":"b","adaptive":" "}]', "Invalid adaptive session ID for b."),
            ("[{}]", "Each case needs a valid ID."),
        ),
        "Check the reuse error across strategies as well as within a single case.",
        (("Duplicate session ID {sid}.", "重复使用 session：{sid}"),),
    ),
    "runner-selector": _case(
        "runner-selector",
        "When the plan omitted a named test, still infer pytest from a pytest node ID "
        "or a parametrized test in the prompt. Respect explicit runner names first. "
        "Assume an empty project when there are no other clues.",
        """from core.target import _runner


class EmptyProject:
    def __truediv__(self, name):
        return self

    def glob(self, pattern):
        return []

    def exists(self):
        return False

    is_file = exists


def apply(value):
    return _runner(EmptyProject(), value, [])
""",
        ("Fix test_empty", "unittest"),
        (
            ("Repair test_cache.py::test_merge", "pytest"),
            ("Run src/test_app.py::TestStart::test_args", "pytest"),
        ),
        ("Check ./tests/test_files.py::test_path[utf8]", "pytest"),
        (
            ("Fix test_counts[negative]", "pytest"),
            ("Run test_files[ascii-0]", "pytest"),
            ("Use unittest for test_parts[1]", "unittest"),
        ),
        "Look at each selector itself, including bracket arguments without a module path.",
        (('or "[" in target for target in acceptance_plan', "for target in acceptance_plan"),),
    ),
    "failure-evidence": _case(
        "failure-evidence",
        "Keep only non-passing case receipts in each outstanding criterion's repair "
        "examples. Filter to the current attempt before taking its last two examples "
        "and include skipped or errored cases as well as assertion failures.",
        """from core.target import _diagnostics


def apply(value):
    # Each group is an attempt. Each character is a separate case receipt.
    codes = {"P": "passed", "F": "failed", "E": "error", "S": "skipped"}
    groups = value.split("/")
    rows = [dict(attempt=i, status=codes[ch], code=ch)
            for i, group in enumerate(groups) for ch in group]
    item = dict(id="AC1", status="failed", reason=None, evidence=rows)
    state = dict(items=[item], suite="failed", unverified_tests=[], repairs=len(groups)-1)
    report = _diagnostics(state, {"cases": [], "output": ""}, {})
    return "".join(r["code"] for r in report["outstanding"][0]["examples"])
""",
        ("FE", "FE"),
        (("FPP", "F"), ("PEP", "E")),
        ("FP/PSP", "S"),
        (("EPFS", "FS"), ("E/FS", "FS"), ("S/EPF", "EF")),
        "Exclude only passed rows. An unexecuted case still matters for the next repair.",
        (('e["status"] != "passed"', 'e["status"] in ("failed", "error")'),),
    ),
    "task-telemetry": _case(
        "task-telemetry",
        "Preserve the initial task assessment in route telemetry whenever present. "
        "Copy only source, kind, complexity, estimated_steps, signals and initial_route. "
        "Keep the assessment absent when none was supplied.",
        """import json
from core.target import _telemetry


def apply(value):
    assessment = None
    if value != "none":
        assessment = dict(source="local", kind="edit", complexity="simple",
                          estimated_steps=2, signals=[], initial_route="weak")
        assessment.update(json.loads(value))
    report, _ = _telemetry({"task_assessment": assessment}, {})
    if "task_assessment" not in report:
        return "absent"
    return "|".join(str(v) for _, v in sorted(report["task_assessment"].items()))
""",
        ("none", "absent"),
        (
            ('{"source":"llm"}', "simple|2|weak|edit|[]|llm"),
            ('{"kind":"fix","estimated_steps":4}', "simple|4|weak|fix|[]|local"),
        ),
        ('{"initial_route":"strong","complexity":"hard"}', "hard|2|strong|edit|[]|local"),
        (
            ('{"raw_prompt":"omit"}', "simple|2|weak|edit|[]|local"),
            ('{"kind":"test","other":1}', "simple|2|weak|test|[]|local"),
        ),
        "Use an explicit allowlist for the stable assessment fields.",
        (
            (
                """report["task_assessment"] = {
            key: assessment[key]
            for key in (
                "source",
                "kind",
                "complexity",
                "estimated_steps",
                "signals",
                "initial_route",
            )
        }""",
                'report["task_assessment"] = dict(assessment)',
            ),
        ),
    ),
    "suite-regressions": _case(
        "suite-regressions",
        "Track previously failing project tests even outside the named checklist. A "
        "later green run is unverified if a previous failure or test error disappeared "
        "or only skipped. Require an actual pass of the same full ID. Exclude "
        "unittest loader placeholders or collection errors.",
        """from core.target import _check


def apply(value):
    # Two runs. A named check passes in both. Extra tests use F, E, S or P and a full ID.
    statuses = {"F": "failed", "E": "error", "S": "skipped", "P": "passed"}
    expected = {}
    item = dict(id="AC1", test="test_key", evidence=[])
    state = dict(items=[item], runner="pytest")
    for i, group in enumerate(value.split("|")):
        state["repairs"] = i
        cases = [dict(test="test_key", status="passed")]
        for token in group.split():
            cases.append(dict(test=token[1:], status=statuses[token[0]]))
        outcome = "failed" if i == 0 else "passed"
        _check(state, dict(cases=cases, outcome=outcome), expected)
    return state["suite"]
""",
        ("Ftest_a|Ptest_a", "passed"),
        (
            ("Etest_cache|", "unverified"),
            ("Ftest_code|Stest_code", "unverified"),
        ),
        ("Etests::test_code[0]|Ptests::test_code[1]", "unverified"),
        (
            ("Etest_a|Stest_a", "unverified"),
            ("Eunittest.loader._FailedTest.label|", "passed"),
            ("Ecollect|Ptest_order", "passed"),
        ),
        "Remember real test errors as well as failed assertions, excluding synthetic loader rows.",
        ((' or (case["status"] == "error" and name.startswith("test"))', ""),),
    ),
    "run-only": _case(
        "run-only",
        "Exclude requests that simply run a named Python test from planning. Bare "
        "requests to run a single test method are not edits. Preserve explicit "
        "implementation requests and follow-up fixes, and keep read-only requests excluded.",
        """from core.target import eligible


def apply(value):
    return "plan" if eligible(value) else "skip"
""",
        ("Fix the parser", "plan"),
        (("Run test_merge", "skip"), ("Please run test_append", "skip")),
        ("run test_simple[slow]", "skip"),
        (
            ("Could you run test_args", "skip"),
            ("Run test_args then fix parsing", "plan"),
            ("Only run test_imports", "skip"),
        ),
        "Use the existing action matcher. A named test selector alone is not a coding request.",
    ),
    "disconnect": _case(
        "disconnect",
        "When the client closes an HTTP connection during dispatch, handle "
        "ConnectionAbortedError like BrokenPipeError and ConnectionResetError. Do not "
        "reply to the vanished client. Preserve 400 for bad requests and 500 for "
        "unrelated server failures including failed outbound connections.",
        """from core.target import Handler


class Request(Handler):
    headers = {"Host": "localhost:8080"}
    result = "silent"

    def __init__(self, error):
        self.error = error

    def dispatch(self):
        raise self.error

    def reply(self, status, payload):
        self.result = str(status)


def apply(value):
    code, detail = value.split("|", 1)
    types = {"abort": ConnectionAbortedError, "reset": ConnectionResetError,
             "pipe": BrokenPipeError, "refused": ConnectionRefusedError,
             "connection": ConnectionError, "invalid": ValueError}
    req = Request(types[code](detail))
    req.handle_request()
    return req.result
""",
        ("reset|peer reset", "silent"),
        (("abort|tab closed", "silent"), ("pipe|disconnected", "silent")),
        ("invalid|bad json", "400"),
        (
            ("refused|service unavailable", "500"),
            ("connection|upstream error", "500"),
            ("abort|cancelled upload", "silent"),
        ),
        "Catch only the three peer disconnect exceptions in the silent return branch.",
        (("BrokenPipeError, ConnectionResetError, ConnectionAbortedError", "ConnectionError"),),
    ),
    "resolve-errors": _case(
        "resolve-errors",
        "Normalize failures while resolving project-relative paths. Both OS errors "
        "and symlink loop runtime errors should surface as ValueError chained from "
        "the original cause. Keep valid relative paths working.",
        """from core.target import within


class Project:
    # In-memory resolution outcomes, without manipulating real filesystem links.
    def __init__(self, kind):
        self.kind = kind

    def __truediv__(self, name):
        return self

    def resolve(self):
        if self.kind == "valid":
            return Child()
        error = {"denied": PermissionError, "loop": RuntimeError,
                 "missing": FileNotFoundError}[self.kind]
        raise error("cannot resolve")


class Child:
    def is_relative_to(self, root):
        return True


def apply(value):
    kind, name = value.split("|", 1)
    try:
        within(Project(kind), name)
        return "ok"
    except ValueError as exc:
        return "invalid:" + type(exc.__cause__).__name__
    except (OSError, RuntimeError) as exc:
        return "raw:" + type(exc).__name__
""",
        ("valid|notes.md", "ok"),
        (
            ("denied|src/main.py", "invalid:PermissionError"),
            ("missing|src/config.py", "invalid:FileNotFoundError"),
        ),
        ("loop|src/pkg/tool.py", "invalid:RuntimeError"),
        (
            ("loop|src/lib.py", "invalid:RuntimeError"),
            ("denied|src/weird name.py", "invalid:PermissionError"),
            ("valid|src/app.py", "ok"),
        ),
        "Resolution can raise RuntimeError for a link loop even when no OSError occurs.",
        (("except (OSError, RuntimeError)", "except OSError"),),
    ),
    "selector-binding": _case(
        "selector-binding",
        "When an explicit acceptance list names Python tests on any line, keep the "
        "original lines so that a same-length model paraphrase cannot silently drop "
        "selectors or attach them to the wrong item. Otherwise retain model wording.",
        """from core.target import extract


def apply(value):
    # Pipe-separated criteria. The simulated model paraphrases every line.
    criteria = value.split("|")
    prompt = "Fix parsing. Acceptance criteria: " + "; ".join(criteria)
    plan = extract(prompt, lambda task: [f"model {i}" for i in range(len(criteria))])
    return "|".join(row["text"] for row in plan)
""",
        ("Accept decimals|Reject invalid", "model 0|model 1"),
        (
            ("Accept test_plus", "Accept test_plus"),
            ("Accept zero|Reject test_empty", "Accept zero|Reject test_empty"),
        ),
        ("Accept decimals|Reject test_minus", "Accept decimals|Reject test_minus"),
        (
            ("Accept one|Reject two|Ignore test_gap", "Accept one|Reject two|Ignore test_gap"),
            ("Zero|Reject a.py::test_neg", "Zero|Reject a.py::test_neg"),
            ("Preserve fractions", "model 0"),
        ),
        "Look for a named selector on every listed line, not just the first one.",
        (("any(_references(line) for line in listed)", "(listed and _references(listed[0]))"),),
    ),
    "demo-drafts": _case(
        "demo-drafts",
        "Retain the original draft text for every write_file action in the offline "
        "demo, keyed by path. Capture the small model's actual draft before any review "
        "correction, preserve it on later turns and ignore reads and test commands.",
        """from core.target import DemoModels


def apply(value):
    # Run the specified number of demo turns, then inspect one draft or list paths.
    turns, name = value.split("|", 1)
    count = int(turns)
    if count not in range(8):
        raise ValueError("invalid turn count")
    models = DemoModels()
    for _ in range(count):
        models.complete("weak", {})
    if name == "*":
        return ",".join(sorted(models.drafts))
    return models.drafts.get(name, "missing").strip()
""",
        ("1|test_math.py", "missing"),
        (
            ("2|*", "double_value.py,triple_value.py"),
            ("2|double_value.py", "def double(n):\n    return n * 2"),
        ),
        ("2|triple_value.py", "def triple(n):\n    return n * 2"),
        (
            ("7|triple_value.py", "def triple(n):\n    return n * 2"),
            ("6|pytest.ini", "missing"),
            ("5|*", "double_value.py,triple_value.py"),
        ),
        "Collect writes from the message actually emitted, before the review fixes triple.",
    ),
}

CASES = {f"wb-{name}": case for name, case in _TASKS.items()}
