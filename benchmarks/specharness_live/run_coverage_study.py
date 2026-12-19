"""Paired workbench study. Runs locally unless --live is explicitly selected."""

import argparse
import json
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from coverage_cases import ARMS, CASES, COUNTER, EXTRA, HIDDEN
from delivery_cases import assertion, implementation, suite
from report_delivery_ablation import PRICES
from run_delivery_ablation import _grade, _response, _units

from specharness.app import Application


def scripted_provider(cid):
    """The same implementer, ordered witness list and possible repairs for every arm."""

    def complete(role, request):
        message = _response(CASES[cid], request)
        schema = request.get("response_format", {}).get("json_schema", {})
        if schema.get("name") == "independent_tests":
            user = next(m for m in request["messages"] if m["role"] == "user")
            plan = json.loads(user["content"])
            if plan.get("coverage"):
                tests = json.loads(message["content"])["tests"]
                for test in tests:
                    test["scenario"] = "normal" if test["kind"] == "fix" else "preservation"
                if plan.get("previous"):
                    tests = []
                    extra, label = COUNTER[cid], "counterexample"
                else:
                    extra, label = EXTRA[cid], "boundary"
                tests.append(dict(id="AC1", kind="fix", scenario=label, source=assertion(extra)))
                message["content"] = json.dumps({"tests": tests})
        return {
            "model": f"scripted-{role}",
            "choices": [
                {
                    "message": message,
                    "finish_reason": ("tool_calls" if "tool_calls" in message else "stop"),
                }
            ],
            "usage": {"prompt_tokens": _units(request), "completion_tokens": _units(message)},
        }

    return complete


def wait_for_chat(chats, sid, case, *, live, task_grants=False):
    actions = {"edit": 0, "baseline": 0, "independent": 0, "suite": 0}
    deadline = time.monotonic() + (1800 if live else 90)
    while time.monotonic() < deadline:
        chat = chats.detail(sid)
        if chat["status"] == "idle" and not chat["accounting_pending"]:
            return chat, actions
        if chat["status"] != "waiting":
            time.sleep(0.005)
            continue
        event = chat["events"][-1]
        lines = event["text"].splitlines()
        if lines[0] == "修改 subject.py":
            action = "edit"
        elif lines[0].endswith("执行项目测试") and len(lines) > 1:
            action = {
                "修改前运行独立验收用例。": "baseline",
                "修改后运行独立验收用例。": "independent",
                "运行全部测试并记录每个用例的结果，用于逐项验收。": "suite",
            }.get(lines[1])
        else:
            action = None
        # For live trials, guard() has also restricted the actual tool and source.
        if action is None:
            chats.stop(sid)
            raise ValueError("Unexpected approval request")
        policy = case.approval if action == "edit" else "allow"
        if policy == "stop":
            chats.stop(sid)
        elif task_grants and policy == "allow" and event.get("scope_offer"):
            chats.answer(sid, event["permission_id"], True, scope="task")
        else:
            chats.answer(sid, event["permission_id"], policy == "allow")
        actions[action] += int(policy == "allow")
    chats.stop(sid)
    raise TimeoutError("Timed out")


def _chat(app, project, cid, arm, live, *, task_grants=False):
    case = CASES[cid]
    settings = app.settings.read()
    settings.update(sample_rate=0, task_routing="local", review_mode="selective")
    for role, prices in (live.prices if live else PRICES).items():
        # No endpoint, credentials or local config are copied to the study store.
        settings[role].update(
            model=f"study-{role}",
            base_url="http://127.0.0.1:9",
            key_env="",
            input_price=prices["input"],
            output_price=prices["output"],
        )
    app.settings.save(settings)
    with (
        patch("specharness.chats.executable", return_value=None),
        patch("specharness.app.provider_client", return_value=live or scripted_provider(cid)),
        live.guard(project) if live else nullcontext(),
    ):
        sid = app.chats.create(str(project))["id"]
        start = time.perf_counter()
        app.chats.send(
            sid,
            case.prompt.replace("Update ", "Fix ", 1),
            "coverage",
            0,
            acceptance=True,
            acceptance_mode=ARMS[arm],
        )
        chat, actions = wait_for_chat(
            app.chats, sid, case, live=bool(live), task_grants=task_grants
        )
        elapsed = time.perf_counter() - start
    if live and live.stop:
        return None
    (state,) = (e["acceptance"] for e in chat["events"] if e["kind"] == "acceptance")
    detail = app.stores["live"].session_detail(sid)
    calls = [
        {k: call[k] for k in ("role", "phase", "input_tokens", "output_tokens", "cost_usd")}
        for step in detail["steps"]
        for call in step["calls"]
    ]
    scenarios = [s for item in state["items"] for s in item.get("scenarios", [])]
    return {
        "mode": state.get("coverage") or state["mode"],
        "compare": state["mode"] == "compare",
        "phase": state["phase"],
        "declared": state["phase"] == "complete",
        "suite": state.get("suite"),
        "repairs": state.get("repairs", 0),
        "plan_source": state.get("source"),
        "scenarios": len(scenarios) or sum("kind" in item for item in state["items"]),
        "strengthened": bool(state.get("strengthened")),
        "reproduced": state["items"][0].get("reproduced") if state["items"] else None,
        "elapsed_s": round(elapsed, 6),
        "interventions": chat["interventions"],
        "actions": actions,
        "blocked": live.blocked if live else 0,
        "cost_usd": detail["cost_usd"],
        "calls": calls,
    }


def trial(cid, arm, number=1, live=None, *, task_grants=False):
    if live and task_grants:
        raise ValueError("Task grants are limited to offline replays")
    case = CASES[cid]
    identity = {"case": cid, "arm": arm, "round": number, "source": "live" if live else "scripted"}
    with tempfile.TemporaryDirectory(prefix="coverage-") as scratch:
        root = Path(scratch)
        project = root / "project"
        project.mkdir()
        subject = project / "subject.py"
        subject.write_text(implementation(case.initial), encoding="utf-8")
        (project / "test_smoke.py").write_text(
            suite([("test_existing", case.smoke)]), encoding="utf-8"
        )
        app = Application(root / "state")
        try:
            if live:
                live.begin(identity)
            row = _chat(app, project, cid, arm, live, task_grants=task_grants)
        finally:
            for store in app.stores.values():
                store.close()
        if row is None:
            return None
        text = subject.read_text(encoding="utf-8")
        if not live:
            versions = [implementation(expr) for expr in (case.initial, *case.attempts)]
            row["candidate"] = versions.index(text)
        else:
            live.verify_subject(text, case.initial)
        start = time.perf_counter()
        grade = live.grade if live else _grade
        result = grade(root, project, HIDDEN[cid])
        return {**identity, **row, **result, "judge_s": round(time.perf_counter() - start, 6)}


def record(folder, cases, *, arms=tuple(ARMS), rounds=1, live=None):
    from report_coverage_study import manifest

    plan = manifest(cases, list(arms), rounds, live)
    folder.mkdir(parents=True, exist_ok=False)
    plan_path = folder / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8", newline="\n")
    if live:
        live.ledger = folder / "ledger.jsonl"
        live.ledger.touch()
    with (folder / "runs.jsonl").open("x", encoding="utf-8", newline="\n") as log:
        for number, cid, arm in plan["schedule"]:
            row = trial(cid, arm, number, live)
            if row is None:
                plan["stop_reason"] = live.stop
                plan_path.write_text(
                    json.dumps(plan, indent=2) + "\n", encoding="utf-8", newline="\n"
                )
                break
            log.write(json.dumps(row, allow_nan=False) + "\n")
            log.flush()
            print(
                number,
                cid,
                arm,
                row["phase"],
                row["hidden_passed"],
                "/",
                row["hidden_run"],
                flush=True,
            )


def run(folder, cases, **options):
    from report_coverage_study import write_report

    record(folder, cases, **options)
    return write_report(folder)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES))
    parser.add_argument("--arms", nargs="+", choices=tuple(ARMS), default=list(ARMS))
    parser.add_argument("--rounds", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--live", action="store_true", help="Use paid configured models")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--budget-usd")
    args = parser.parse_args(argv)
    live = None
    if args.live:
        from coverage_live import Live

        if not (args.config and args.budget_usd and args.cases):
            parser.error("--live requires --config, --budget-usd and explicit --cases")
        live = Live(args.config, args.budget_usd)
    elif args.config or args.budget_usd is not None:
        parser.error("Select --live to use a provider")
    result = run(
        args.folder, args.cases or list(CASES), arms=args.arms, rounds=args.rounds, live=live
    )
    return int(not result["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
