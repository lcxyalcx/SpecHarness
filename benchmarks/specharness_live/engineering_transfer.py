"""Twenty additional SpecHarness source tasks for the transfer cohort.

The first eleven snapshots include both Git revisions. The other nine specify
exact edits below that reconstruct a bug in a pinned source function. Stand-ins
isolate databases, processes and other dependencies. Only the named function
carries a provenance claim. Proposed edits, coverage maps and probes are scripted
offline responses, never inputs to the live model.
"""

from pathlib import Path
from textwrap import dedent

from engineering_case import EngineeringCase

_ROOT = Path(__file__).with_name("engineering_fixtures") / "transfer"


def _variant(source, changes):
    for old, new in changes:
        if source.count(old) != 1:
            raise ValueError(f"Ambiguous change in transfer fixture: {old!r}")
        source = source.replace(old, new)
    return source


def _case(
    name, requirement, adapter, smoke, checks, probe, hidden, hint, *, initial=(), proposal=()
):
    header, body = (_ROOT / f"{name}.txt").read_text(encoding="utf-8").split("\n\n", 1)
    fields = dict(row[2:].split(": ", 1) for row in header.splitlines())
    context, fixed = body.split("# --- After ---\n")
    if initial:
        if fields["Base"] != "reconstruction":
            raise ValueError("Cannot mutate historical starting code")
        base = _variant(fixed, initial)
    else:
        context, base = context.split("# --- Before ---\n")
        base = base.removesuffix("\n")
    return EngineeringCase(
        path=fields["File"],
        symbol=fields["Symbol"],
        origin=fields["Base"],
        revision=fields["Fixed"],
        requirement=requirement,
        adapter="from core import target\n\n" + dedent(adapter).strip() + "\n",
        initial=context + base,
        proposal=context + _variant(fixed, proposal),
        reference=context + fixed,
        smoke=smoke,
        checks=checks,
        probe=probe,
        hidden=hidden,
        hint=hint,
    )


CASES = {
    "transfer-schedule": _case(
        "schedule",
        "Validate trial arms against the selected catalog. Keep distinct arms, round limits "
        "and rotating start positions for every case and round. Catalogs may omit default arms "
        "as well as add custom ones.",
        """
        from types import SimpleNamespace

        def apply(value):
            # catalog arms | requested arms | rounds. Two case ids per round.
            allowed, arms, rounds = value.split("|")
            catalog = SimpleNamespace(arms=allowed, cases=dict(a=1, b=2), hidden=dict(a=1, b=2))
            try:
                rows = target.schedule("ab", arms, int(rounds), catalog=catalog)
                return "".join(row[2] for row in rows)
            except ValueError:
                return "invalid"
        """,
        ("FGHI|FG|1", "FGGF"),
        (("FIJK|KJ|1", "KJJK"), ("XYZ|XY|2", "XYYXYXXY")),
        ("FIJK|FG|1", "invalid"),
        (("AB|BA|2", "BAABABBA"), ("FG|HI|1", "invalid"), ("FIJK|JJ|2", "invalid")),
        "A catalog can also remove arms present in the global defaults.",
        proposal=(("set(catalog.arms)", "(set(catalog.arms) | set(ARMS))"),),
    ),
    "transfer-metrics": _case(
        "metrics",
        "Count challenged trials, trials with at least one failed probe and recovered trials "
        "in challenge reports. Recovery requires a failed probe, a completion claim and external "
        "success. Count each challenge action. Preserve the legacy report when probes are absent.",
        """
        def apply(value):
            # Each word is probe history (f=fail, p=pass, -=none), claim bit, external pass bit.
            rows = []
            for word in value.split():
                row = dict.fromkeys(["handoff", "elapsed_s", "no_edit_repairs", "stalls",
                                     "diagnoses", "plans", "restores", "blocked"], 0)
                row.update(calls=[], actions=dict.fromkeys(target.ACTIONS, 0),
                           declared=word[-2]=="1", passed=word[-1]=="1")
                if word[:-2] != "legacy":
                    row["challenge_status"] = "completed"
                    row["probe_runs"] = [
                        [("test", "failed" if c == "f" else "passed")]
                        for c in word[:-2] if c != "-"
                    ]
                    row["actions"]["challenge"] = len(row["probe_runs"])
                rows.append(row)
            result = target._metrics(rows)
            if "challenged" not in result:
                return "legacy"
            return ",".join(str(n) for n in [result["actions"]["challenge"],
                        result["challenged"], result["counterexamples"],
                        result["recovered_after_challenge"]])
        """,
        ("legacy11", "legacy"),
        (("fp11", "2,1,1,1"), ("p11 -00 ff10", "3,2,1,0")),
        ("fp01", "2,1,1,0"),
        (("ffp11 fp01", "5,2,2,1"), ("-10", "0,0,0,0"), ("p11 fp10 f00", "4,3,2,0")),
        "A correct but undeclared repair is not a delivery.",
        proposal=(('r["declared"] and _passed(r) for r in caught', "_passed(r) for r in caught"),),
    ),
    "transfer-consult": _case(
        "consult",
        "For policy K request a replacement plan after diagnosis just like I. H stays "
        "diagnosis-only. Do not continue after a failed diagnosis. Preserve the failed-stage "
        "handoff and pass the previous advice to the planner.",
        """
        from types import SimpleNamespace

        def apply(value):
            policy, failure = value.split("|")
            state = dict(recovery_policy=policy, recovery=[{}])
            calls = []

            def model(key, payload):
                stage = key.removeprefix("recovery_")
                calls.append(stage)
                if stage == failure or stage == "plan" and "diagnosis" not in payload:
                    raise ValueError(stage)
                return "ok"

            target.consult(model, "id", SimpleNamespace(is_set=lambda:False),
                           lambda *args:None, state, {})
            return ",".join(calls) + "/" + state.get("handoff", "ok")
        """,
        ("I|", "diagnosis,plan/ok"),
        (("K|", "diagnosis,plan/ok"), ("H|", "diagnosis/ok")),
        ("K|diagnosis", "diagnosis/diagnosis_failed"),
        (
            ("K|plan", "diagnosis,plan/plan_failed"),
            ("I|plan", "diagnosis,plan/plan_failed"),
            ("H|diagnosis", "diagnosis/diagnosis_failed"),
        ),
        "Use the replan policy set and short-circuit failed diagnosis.",
    ),
    "transfer-queue": _case(
        "queue",
        "In Chats.list, enrich every queued chat with _queue_info(id) under self.lock after "
        "the database context exits. Preserve the database order and skip all other statuses.",
        """
        from contextlib import contextmanager
        from types import SimpleNamespace

        def apply(value):
            # Comma-separated statuses. Report queue ids, '-' for other rows.
            rows = [dict(id=i, status=x) for i,x in enumerate(value.split(","), 1)]
            chats = target.Chats()
            active = set()

            @contextmanager
            def scope(name, obj=None):
                active.add(name)
                yield obj
                active.remove(name)

            chats.db = lambda: scope("db", SimpleNamespace(execute=lambda sql:rows))
            chats.lock = scope("lock")
            chats._queue_info = lambda i: dict(queue=str(i) if active == {"lock"} else "unsafe")
            return ",".join(row.get("queue", "-") for row in chats.list())
        """,
        ("idle,running", "-,-"),
        (("queued", "1"), ("running,queued", "-,2")),
        ("queued,idle,queued", "1,-,3"),
        (("queued,queued", "1,2"), ("idle,queued,running,queued", "-,2,-,4"), ("running", "-")),
        "Do not stop iterating after finding one queued chat.",
        proposal=(
            (
                'chat.update(self._queue_info(chat["id"]))',
                'chat.update(self._queue_info(chat["id"]))\n                    break',
            ),
        ),
    ),
    "transfer-title": _case(
        "title",
        "In the review selector suppress unsupported claims only for tool-free title "
        "generation identified by history.is_title. Instruction text may mention titles "
        "without requesting one. Keep the review signals for normal final messages.",
        """
        from types import SimpleNamespace

        def apply(value):
            # is_title bit | tools bit | instruction | reply. No tests or edits were recorded.
            title, tools, instruction, reply = value.split("|")
            history = SimpleNamespace(is_title=title=="1", instructions=[instruction],
                                      task="", tested=False, edited=False)
            part = SimpleNamespace(kind="text", value=reply, id="1", must_repair=False)
            signals = target.select([part], dict(content=reply), dict(tools=tools=="1"),
                                    history, set(), 0)
            return signals.get("1","skip")
        """,
        ("0|0|describe|done", "completion without successful action"),
        (
            ("0|0|create title|tests passed", "unsupported test claim"),
            ("1|0|summarize|completed", "skip"),
        ),
        ("1|1|write title|tests passed", "unsupported test claim"),
        (
            ("1|1|write title|fixed", "completion without successful action"),
            ("0|0|generate a short title|finished", "completion without successful action"),
            ("1|0|summarize|tests green", "skip"),
        ),
        "A request containing tools never qualifies for the title exemption.",
        proposal=(('not request.get("tools") and history.is_title', "history.is_title"),),
    ),
    "transfer-currency": _case(
        "currency",
        "Display unknown USD values as n/a, negative values with minus before the dollar sign "
        "and other values with a leading dollar sign. Use six significant digits.",
        """
        def apply(value):
            return target._usd(None if value == "unknown" else float(value))
        """,
        ("1", "$1"),
        (("unknown", "n/a"), ("-2.3456789", "-$2.34568")),
        ("-0.003", "-$0.003"),
        (("-0.09", "-$0.09"), ("0", "$0"), ("1.234567", "$1.23457")),
        "Handle unknown values first, then format the sign and absolute amount.",
    ),
    "transfer-accounting": _case(
        "accounting",
        "Track chat model steps with chats.track_step(sid) before checking stop. Always leave "
        "the context on completion, cancellation or exceptions. Preserve standalone calls when "
        "the app has no chats object. Propagate step exceptions.",
        """
        from contextlib import contextmanager
        from types import SimpleNamespace

        def apply(value):
            mode, action = value.split("|")
            events = []

            @contextmanager
            def track(sid):
                events.append("enter")
                try:
                    yield
                finally:
                    events.append("leave")

            def step(request, sid):
                events.append("step")
                if action == "error":
                    raise ValueError()
                return "ok", None

            app = SimpleNamespace(step=step)
            if mode == "chat":
                app.chats = SimpleNamespace(track_step=track)
            try:
                result = target.model_step(app, {}, "sid",
                                           SimpleNamespace(is_set=lambda: action == "stop"))
            except ValueError:
                result = "error"
            return ",".join(events + [str(result)])
        """,
        ("lab|ok", "step,ok"),
        (("chat|ok", "enter,step,leave,ok"), ("chat|error", "enter,step,leave,error")),
        ("lab|error", "step,error"),
        (
            ("chat|stop", "enter,leave,None"),
            ("lab|stop", "None"),
            ("chat|reply", "enter,step,leave,ok"),
        ),
        "A stopped chat still needs to register before it can decide to skip the request.",
        proposal=(
            (
                'chats = getattr(app, "chats", None)',
                'chats = None if stopped.is_set() else getattr(app, "chats", None)',
            ),
        ),
    ),
    "transfer-browse": _case(
        "browse",
        "Map RuntimeError from user expansion to the existing Chinese user-directory error "
        "(无法找到该用户的主目录。). Convert resolution loops to the same directory-read error "
        "as missing directories. Keep successful absolute paths and reject relative paths.",
        """
        def apply(value):
            # ~ indicates an unknown user. Last component loop/missing simulates resolution errors.
            try:
                return target.browse(value)["path"]
            except RuntimeError:
                return "unhandled"
            except ValueError as exc:
                return {"无法找到该用户的主目录。":"home", "请输入目录的绝对路径。":"relative",
                        "无法读取该目录，请检查路径和访问权限。":"read"}.get(str(exc), "other")
        """,
        ("/src", "/src"),
        (("~someone", "home"), ("/missing", "read")),
        ("/src/loop", "read"),
        (("/loop", "read"), ("~other/src", "home"), ("src", "relative")),
        "A RuntimeError can also occur during strict path resolution.",
        proposal=(("except (OSError, RuntimeError) as exc:", "except OSError as exc:"),),
    ),
    "transfer-executable": _case(
        "executable",
        "On POSIX pass only absolute PATH directories to shutil.which for opencode. Preserve "
        "order and repetitions. Keep an empty search string if there are no absolute entries. "
        "Use the existing Windows lookup behavior.",
        """
        def apply(value):
            # The POSIX which stub returns its exact search path string.
            target.os.get_exec_path = lambda: value.split(":")
            target.shutil.which = lambda name, path=None: value if path is None else path
            return target.executable()
        """,
        ("/bin:/usr/bin", "/bin:/usr/bin"),
        ((".:/usr/bin:tools", "/usr/bin"), ("bin:./local", "")),
        (":/a::/a:", "/a:/a"),
        (("/z:.:/a:/z", "/z:/a:/z"), ("::", ""), ("tmp:/a b", "/a b")),
        "Filter using is_absolute before joining, without sorting or deduplicating entries.",
    ),
    "transfer-recovery": _case(
        "recovery",
        "Escalate skipped and multiple failing scenarios. Treat a failing independent test "
        "that previously passed or has regression kind as a regression. Preserve automatic "
        "routing for a single new assertion, and prioritize runtime errors over regressions.",
        """
        def apply(value):
            # Space-separated kind:before:status triples for an otherwise green first attempt.
            scenarios, events = [], []
            for i, word in enumerate(value.split()):
                kind, before, status = word.split(":")
                scenarios.append(dict(test=str(i), kind=kind, before=before))
                events.append(dict(runner="unittest", attempt=0, independent=True,
                                   test="Test."+str(i), status=status))
            state = dict(items=[dict(scenarios=scenarios, evidence=events)])
            result = target.recovery_decision(state, dict(outstanding=[], suite="passed"), 1)
            return result["reason"] + "/" + result["route"]
        """,
        ("fix:failed:failed", "assertion/auto"),
        (
            ("fix:failed:skipped", "skipped/strong"),
            ("regression:passed:failed", "regression/strong"),
        ),
        ("fix:failed:failed fix:failed:failed", "assertion/strong"),
        (
            ("fix:failed:passed fix:passed:failed", "regression/strong"),
            ("fix:passed:error", "runtime/strong"),
            ("fix:failed:failed fix:failed:skipped", "skipped/strong"),
        ),
        "Check the pre-edit status of each individual scenario even in mixed groups.",
        proposal=((' or row["before"] == "passed"', ""),),
    ),
    "transfer-feedback": _case(
        "feedback",
        "Export accounting_pending as a boolean in chat feedback. While accounting is pending "
        "withhold the session cost. Never expose costs for zero steps or invalid prices. "
        "Keep the priced step count independent of pending status.",
        """import json
from contextlib import nullcontext
from types import SimpleNamespace

def apply(value):
    pending, steps, cost = json.loads(value)
    chat = target.Chats()
    chat.lock = nullcontext()
    chat.detail = lambda sid: dict(status="idle", events=[1], feedback={},
        policy="balanced", interventions={}, accounting_pending=pending)
    session = dict(steps=[dict(cost_usd=n) for n in steps], cost_usd=cost)
    chat.app = SimpleNamespace(stores={"live":SimpleNamespace(session_detail=lambda sid:session)})
    row = chat.feedback_report("id")
    # Legacy reports lacked this flag, and the adapter defaults to false.
    return json.dumps([row.get("accounting_pending",False), row["priced_steps"],
                       row["cost_usd"]], separators=(",",":"))
""",
        ("[false,[1],1]", "[false,1,1]"),
        (("[true,[2],2]", "[true,1,null]"), ("[false,[],0]", "[false,0,null]")),
        ("[false,[0],0]", "[false,1,0]"),
        (
            ("[false,[1],-1]", "[false,1,null]"),
            ("[true,[0,null],2]", "[true,1,null]"),
            ("[true,[],0]", "[true,0,null]"),
        ),
        "A settled charge must still be a finite nonnegative number.",
        proposal=((" or cost < 0", ""),),
    ),
    "transfer-route": _case(
        "route",
        "Route high complexity to strong. Also start with strong for medium tasks requiring "
        "6+ steps in design, refactor or migration. Other tasks start weak.",
        """
        def apply(value):
            complexity, steps, kind = value.split()
            fields = dict(complexity=complexity, estimated_steps=steps, kind=kind)
            return target._assessment(fields, "local")["initial_route"]
        """,
        ("high 1-2 lookup", "strong"),
        (("medium 6+ design", "strong"), ("medium 3-5 design", "weak")),
        ("low 6+ migration", "weak"),
        (
            ("medium 6+ migration", "strong"),
            ("medium 6+ refactor", "strong"),
            ("medium 6+ diagnosis", "weak"),
        ),
        "Migration belongs in the same long-task group as refactor and design.",
        initial=(('("design", "refactor", "migration")', "()"),),
        proposal=(('("design", "refactor", "migration")', '("design", "refactor")'),),
    ),
    "transfer-selectors": _case(
        "selectors",
        "For a bare parametrized selector compare only the last :: component of a full test id. "
        "For qualified selectors preserve the full path. A target without brackets can match "
        "all parameterizations of that exact name. An empty target matches everything.",
        """
        def apply(value):
            test, selector = value.split("|")
            return "match" if target._matches(test, selector) else "miss"
        """,
        ("test_x|test_x", "match"),
        (("a.py::test_a[1]|test_a[1]", "match"), ("test_a[1]|test_a", "match")),
        ("b.py::test_a[0]|a.py::test_a[0]", "miss"),
        (
            ("file.py::Test::test_b[1]|test_b[1]", "match"),
            ("a.py::test_z[x]|a.py::test_z", "match"),
            ("test_b[0]|", "match"),
        ),
        "Only the final component may be used for a bare selector, even with a class qualifier.",
        initial=(('if "::" not in target and "[" in target:', "if False:"),),
        proposal=(('test.rsplit("::", 1)', 'test.split("::", 1)'),),
    ),
    "transfer-progress": _case(
        "progress",
        "A lost pass or new failed, missing or error check is a regression. Simultaneous "
        "loss and gain is stalled. Only a nonpassing existing check becoming passed counts "
        "as a gain. Report improved for a pure gain and stalled for no progress.",
        """
        import json

        def apply(value):
            # JSON array of two mappings (test name to status) before and after repair.
            return target.compare(*json.loads(value))
        """,
        ('[{"a":"failed"},{"a":"passed"}]', "improved"),
        (
            ('[{"a":"passed"},{}]', "regressed"),
            ('[{"a":"error","b":"passed"},{"a":"passed"}]', "stalled"),
        ),
        ('[{},{"x":"failed"}]', "regressed"),
        (
            ('[{},{"x":"missing"}]', "regressed"),
            ('[{},{"e":"error"}]', "regressed"),
            ('[{},{"new":"passed"}]', "stalled"),
        ),
        "A newly missing receipt is itself a regression.",
        initial=(('after.get(k) != "passed"', 'after.get(k) == "failed"'),),
        proposal=(('("failed", "error", "missing")', '("failed", "error")'),),
    ),
    "transfer-usage": _case(
        "usage",
        "Read token usage from input_tokens first and then prompt_tokens. Accept only "
        "nonnegative integers, never booleans or floats. A valid zero takes precedence. "
        "Return null when neither field is usable.",
        """
        import json

        def apply(value):
            return json.dumps(target._usage(json.loads(value), "input_tokens", "prompt_tokens"))
        """,
        ('{"input_tokens":5}', "5"),
        (
            ('{"input_tokens":-1,"prompt_tokens":4}', "4"),
            ('{"input_tokens":0,"prompt_tokens":10}', "0"),
        ),
        ('{"input_tokens":true}', "null"),
        (
            ('{"input_tokens":false,"prompt_tokens":4}', "4"),
            ('{"prompt_tokens":1.5}', "null"),
            ('{"input_tokens":-1}', "null"),
        ),
        "Exclude booleans explicitly because bool subclasses int.",
        initial=((" and usage[k] >= 0", ""),),
        proposal=(("type(usage.get(k)) is int", "isinstance(usage.get(k), int)"),),
    ),
    "transfer-hunk": _case(
        "hunk",
        "Validate unified diff hunks. Missing counts mean one, context counts on both sides, "
        "and a backslash No newline at end of file marker counts on neither. Reject an empty "
        "body, invalid line prefixes and count mismatches.",
        r"""
        def apply(value):
            try:
                return ",".join(map(str, target._unified_hunk(value.splitlines(True))))
            except ValueError:
                return "invalid"
        """,
        ("@@ -1 +1 @@\n-old\n+new", "1,1,1,1"),
        (("@@ -3,2 +4,2 @@\n same\n-a\n+b", "3,2,4,2"), ("@@ -0,0 +1 @@\n+line", "0,0,1,1")),
        ("@@ -5 +5 @@\n-x\n+y\n\\ No newline at end of file", "5,1,5,1"),
        (
            ("@@ -1 +1 @@\n-a", "invalid"),
            ("@@ -0,0 +0,0 @@", "invalid"),
            ("@@ -1 +2 @@\n unchanged\n\\ No newline at end of file", "1,1,2,1"),
        ),
        "Skip newline metadata without adding it to either line count.",
        initial=(('right += line[0] in " +"', 'right += line[0] == "+"'),),
        proposal=((r'if line.rstrip("\r\n") == "\\ No newline at end of file":', "if False:"),),
    ),
    "transfer-outcome": _case(
        "outcome",
        "Report zero tests with exit 0 or 5 as empty. Other nonzero exits or explicit "
        "failures mean failed. On clean runs distinguish missing pass counts (unconfirmed), "
        "zero passes (no_pass) and positive passes (passed).",
        """
        import json

        def apply(value):
            code, ran, passed, failures = json.loads(value)
            return target._test_outcome("pytest", code, "", ran, passed, 0,
                                        failures=failures)["outcome"]
        """,
        ("[0,3,3,false]", "passed"),
        (("[5,0,0,false]", "empty"), ("[0,3,0,false]", "no_pass")),
        ("[0,3,2,true]", "failed"),
        (
            ("[0,2,null,false]", "unconfirmed"),
            ("[2,0,0,false]", "failed"),
            ("[0,1,1,true]", "failed"),
        ),
        "A zero exit must not override an explicit failure.",
        initial=(("code in (0, 5)", "code == 0"),),
        proposal=(("code != 0 or failures", "code != 0"),),
    ),
    "transfer-receipt": _case(
        "receipt",
        "Validate every item of the JSON test list. Require exactly test, status and detail "
        "keys, nonblank test names, allowed statuses and string details up to 500 characters. "
        "Reject the entire list on malformed entries or JSON.",
        """
        from types import SimpleNamespace

        def apply(value):
            result = target.read_cases(SimpleNamespace(read_text=lambda encoding:value))
            return "invalid" if result is None else str(len(result))
        """,
        ('[{"test":"a","status":"passed","detail":""}]', "1"),
        (
            ('[{"test":" ","status":"failed","detail":"x"}]', "invalid"),
            ('[{"test":"x","status":"unknown","detail":""}]', "invalid"),
        ),
        ('[{"test":"a","status":"passed","detail":"ok"},{}]', "invalid"),
        (
            ('[{"test":"b","status":"skipped","detail":"ok"},null]', "invalid"),
            ('[{"test":"z","status":"error","detail":"x","other":1}]', "invalid"),
            ('[{"test":"z","status":"passed","detail":""}', "invalid"),
        ),
        "Return success only after every entry passes.",
        initial=(('not item["test"].strip()', 'not item["test"]'),),
        proposal=(("for item in cases:", "for item in cases[:1]:"),),
    ),
    "transfer-pairs": _case(
        "pairs",
        "Report whether paired success is preserved only for a complete cohort. Ties count "
        "as preserved. Otherwise use wins minus losses over matched pairs for the delta and "
        "leave the delta null when no pairs are available.",
        """
        import json

        def apply(value):
            # expected sample size | results. W=arm only, L=baseline only, B=both, N=neither.
            count, results = value.split("|")
            def status(ok):
                return dict(status="success" if ok else "failed")
            pairs = [(i,status(x in "WB"),status(x in "LB")) for i,x in enumerate(results)]
            row = target._paired_outcomes(pairs, int(count))
            return json.dumps([row["success_rate_preserved"], row["success_rate_delta"]])
        """,
        ("1|W", "[true, 1.0]"),
        (("3|WL", "[null, 0.0]"), ("2|LB", "[false, -0.5]")),
        ("2|WN", "[true, 0.5]"),
        (("4|WLBN", "[true, 0.0]"), ("2|", "[null, null]"), ("2|B", "[null, 0.0]")),
        "The observed delta and the complete-cohort claim have different eligibility rules.",
        initial=((" if len(pairs) == case_count else None", ""),),
    ),
    "transfer-files": _case(
        "files",
        "Classify test*.py and *_test.py, known runner configs and every Python module "
        "under a test or tests directory as test inputs. Look at whole path components "
        "and leave ordinary source files and unrelated data alone.",
        """
        from pathlib import PurePosixPath

        def apply(value):
            return "test" if target._is_test(PurePosixPath(value)) else "source"
        """,
        ("src/test_math.py", "test"),
        (("src/tests/support.py", "test"), ("src/core.py", "source")),
        ("tests/fixtures/data.json", "source"),
        (
            ("lib/test/nested/helpers.py", "test"),
            ("src/contest/data.py", "source"),
            ("src/tox.ini", "test"),
        ),
        "Check every ancestor for either test directory spelling.",
        initial=(('{"tests", "test"}', "set()"),),
        proposal=(("path.parts[:-1]", "path.parts[-2:-1]"),),
    ),
}


# First two entries describe the initial checks and preservation example.
# Each remaining entry names a gap and supplies a distinct public assertion.
# A string alone reuses the fixed K probe for the corresponding gap.
MAPS = {
    "schedule": (
        "Allow catalog-specific arms and rotate the order by round.",
        "Keep standard arms available in the standard catalog.",
        "Reject arms absent from the selected catalog.",
        ("Reject duplicate arms.", ("XYZ|XX|1", "invalid")),
        ("Reject rounds above the allowed range.", ("FG|GF|6", "invalid")),
    ),
    "_metrics": (
        "Account for actions, challenged trials and unique failed histories.",
        "Preserve legacy reports without a challenge block.",
        "Do not count undeclared deliveries as recoveries.",
    ),
    "consult": (
        "Request a plan for K but stop at diagnosis for H.",
        "Continue to request a plan for I.",
        "Do not continue after a failed diagnosis.",
        ("Retain the stage of failure.", ("I|diagnosis", "diagnosis/diagnosis_failed")),
    ),
    "Chats.list": (
        "Add queue metadata under the lock after closing the database.",
        "Skip non-queued chats.",
        "Update all queued rows in their original order.",
    ),
    "select": (
        "Recognize title requests independently of instruction wording.",
        "Keep unsupported completion signals for ordinary replies.",
        "Do not exempt requests that include tools.",
    ),
    "_usd": (
        "Format unknown amounts and negative amounts with six significant digits.",
        "Keep a leading dollar sign for positive amounts.",
    ),
    "model_step": (
        "Track a chat request and exit the context even after a step exception.",
        "Allow standalone requests.",
        "Preserve standalone exceptions.",
    ),
    "browse": (
        "Identify expansion errors and missing directories.",
        "Preserve absolute paths.",
        "Report resolution loops as read errors.",
        ("Still reject relative paths.", ("project/tests", "relative")),
    ),
    "executable": (
        "Remove relative entries, including when no absolute directories remain.",
        "Pass absolute search paths to which in the original order.",
    ),
    "recovery_decision": (
        "Escalate skipped tests and regression scenarios.",
        "Leave a single new assertion on automatic routing.",
        "Escalate multiple distinct failures.",
        ("Protect a previously passing fix.", ("fix:passed:failed", "regression/strong")),
        ("Prioritize runtime errors.", ("regression:passed:error", "runtime/strong")),
    ),
    "Chats.feedback_report": (
        "Hide incomplete and empty-session costs while reporting pending status.",
        "Keep valid settled charges and priced step counts.",
        ("Reject negative costs.", ("[false,[0],-2]", "[false,1,null]")),
        ("Count priced steps only.", ("[true,[null,1,2],3]", "[true,2,null]")),
    ),
    "_assessment": (
        "Distinguish long and short medium design tasks.",
        "Route high complexity to strong regardless of length.",
        "Do not escalate low-complexity migrations.",
        ("Keep unrelated long tasks weak.", ("medium 6+ lookup", "weak")),
    ),
    "_matches": (
        "Match a bare parameter and an unqualified method.",
        "Allow exact matches.",
        "Preserve the full path when the selector includes it.",
        (
            "Allow class and file qualifiers in test ids.",
            ("a.py::Case::test_x[0]|test_x[0]", "match"),
        ),
        ("Accept all ids when no target was given.", ("test_none|", "match")),
    ),
    "compare": (
        "A lost pass is a regression unless accompanied by a gain.",
        "A newly passing existing test is progress.",
        "Treat a new failure as a regression.",
        ("Handle newly missing tests.", ('[{},{"other":"missing"}]', "regressed")),
        ("Do not count new passes as gains.", ('[{},{"b":"passed"}]', "stalled")),
    ),
    "_usage": (
        "Use the fallback for invalid negatives but preserve a valid zero.",
        "Use a valid primary count.",
        "Reject booleans even though they are integer subclasses.",
        ("Reject fractional token counts.", ('{"input_tokens":3.2}', "null")),
    ),
    "_unified_hunk": (
        "Count context on both sides and accept a zero-line old span.",
        "Default omitted counts to one.",
        "Ignore missing-newline markers.",
        ("Validate both counts.", ("@@ -2 +3 @@\n+only", "invalid")),
        ("Reject unsupported prefixes.", ("@@ -1 +1 @@\n?bad\n ok", "invalid")),
    ),
    "_test_outcome": (
        "Distinguish an empty suite from executed tests with no passes.",
        "Preserve clean passes.",
        "An explicit failure overrides a clean exit.",
        ("Missing pass totals are unconfirmed.", ("[0,9,null,false]", "unconfirmed")),
        ("Other nonzero exits indicate failure.", ("[1,0,0,false]", "failed")),
    ),
    "read_cases": (
        "Reject blank names and unsupported test outcomes.",
        "Accept valid entries.",
        "Validate every entry after the first.",
        ("Reject malformed JSON.", ('[{"test":', "invalid")),
        (
            "Reject non-string detail values.",
            ('[{"test":"ok","status":"passed","detail":1}]', "invalid"),
        ),
    ),
    "_paired_outcomes": (
        "Withhold incomplete claims while computing success deltas.",
        "Count complete cohorts with more wins as preserved.",
        ("Include complete ties.", ("2|WL", "[true, 0.0]")),
        ("Avoid a delta with no matches.", ("1|", "[null, null]")),
    ),
    "_is_test": (
        "Recognize Python modules inside tests and leave source files alone.",
        "Keep test-prefixed filenames.",
        "Exclude unrelated non-Python data.",
        ("Inspect all ancestor directories.", ("test/lib/fixture.py", "test")),
        ("Recognize runner configs.", ("src/pytest.ini", "test")),
    ),
}
