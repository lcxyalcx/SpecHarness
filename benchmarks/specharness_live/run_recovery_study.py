"""Run paired F/G/H/I workbench trials on two-module defects, offline by default."""

import argparse
import json
import subprocess
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from engineering_calibration import coverage_receipt
from recovery_cases import ARMS
from recovery_live import Live
from report_delivery_ablation import PRICES
from report_recovery_study import ACTIONS, SYNTHETIC, manifest, write_report
from run_delivery_ablation import _grade
from scripted_recovery import scripted_provider

from specharness.app import Application


class _StrongApplication(Application):
    """Pin every step, including the planner and independent agents, before routing.

    The default client and ledger still see the actual model role. Simply replacing
    the weak endpoint would also charge weak prices and allow draft-review calls.
    """

    def step(self, request, session, **kwargs):
        hints = {**request.get("spec_harness", {}), "route": "strong"}
        return super().step({**request, "spec_harness": hints}, session, **kwargs)


def _permission(text, case):
    lines = text.splitlines()
    if not lines:
        return None
    for name in case.modules:
        if lines[0] == f"修改 {name}.py":
            return "edit"
        if lines[0] == f"恢复检查点 {name}.py":
            return "restore"
    if lines[0].endswith("执行项目测试") and len(lines) > 1:
        return {
            "修改前运行独立验收用例。": "baseline",
            "修改后运行独立验收用例。": "independent",
            "运行全部测试并记录每个用例的结果，用于逐项验收。": "suite",
        }.get(lines[1])
    return None


def _wait(chats, sid, case, live, approval_policy):
    # Even reruns require individual approval. Live.guard also checks the actual
    # operation and program grammar, independently of this visible preview.
    actions = dict.fromkeys(sorted(ACTIONS), 0)
    deadline = time.monotonic() + (2100 if live else 120)
    stopping = False
    while time.monotonic() < deadline:
        chat = chats.detail(sid)
        if chat["status"] == "idle" and not chat["accounting_pending"]:
            return chat, actions
        if chat["status"] != "waiting" or stopping:
            time.sleep(0.005)
            continue
        event = chat["events"][-1]
        action = None if live and live.stop else approval_policy(event["text"], case)
        if live and live.stop:
            # An interactive refusal ends this whole study. Keep the provider
            # and tool guard installed until the in-flight work has drained.
            chats.stop(sid)
            stopping = True
            continue
        if action not in ACTIONS and action != "challenge":
            chats.stop(sid)
            raise ValueError("Unexpected approval request")
        chats.answer(sid, event["permission_id"], True)
        actions[action] = actions.get(action, 0) + 1
    chats.stop(sid)
    raise TimeoutError("Recovery trial timed out")


def _workbench(app, project, case, arm, live, *, provider=None, approval_policy=_permission):
    """Exercise the production workflow. Custom scripted clients can reuse it on other fixtures."""
    if live and (provider is not None or approval_policy is not _permission):
        raise ValueError("Live trials require the restricted study client and approval policy")
    if live:
        approval_policy = getattr(live, "approval_policy", _permission)
    client = live or provider or scripted_provider(case)
    settings = app.settings.read()
    settings.update(sample_rate=0, task_routing="local", review_mode="selective")
    for role, prices in (live.prices if live else PRICES).items():
        settings[role].update(
            model=f"study-{role}",
            base_url="http://127.0.0.1:9",
            key_env="",
            input_price=prices["input"],
            output_price=prices["output"],
        )
    app.settings.save(settings)
    policy = "adaptive" if arm == "strong" else arm
    with (
        patch("specharness.chats.executable", return_value=None),
        patch("specharness.app.provider_client", return_value=client),
        live.guard(project, case) if live else nullcontext(),
    ):
        sid = app.chats.create(str(project))["id"]
        start = time.perf_counter()
        app.chats.send(
            sid,
            case.prompt,
            "recovery",
            0,
            acceptance=True,
            acceptance_mode="adaptive",
            recovery_policy=policy,
        )
        chat, actions = _wait(app.chats, sid, case, live, approval_policy)
        elapsed = time.perf_counter() - start
    if live and live.stop:
        return None

    (state,) = (e["acceptance"] for e in chat["events"] if e["kind"] == "acceptance")
    if state.get("recovery_policy") != policy or state.get("coverage") != "adaptive":
        raise ValueError("Unexpected policy in the delivery receipt")
    # All scripted cases have a reproducer and at least one patch. A schema
    # fallback or broken script must not look like a measured failure to repair.
    # Live models, in contrast, can genuinely fail to reproduce the bug.
    if not live and (
        state["source"] != "model"
        or state["mode"] != "compare"
        or state["runner"] != "unittest"
        or not all(actions[k] for k in ("baseline", "edit", "independent", "suite"))
        or len(state["repair_edits"]) != state["repairs"]
    ):
        raise ValueError("Scripted recovery did not exercise the intended workflow")
    detail = app.stores["live"].session_detail(sid)
    calls = [
        {key: call[key] for key in ("role", "phase", "input_tokens", "output_tokens", "cost_usd")}
        for step in detail["steps"]
        for call in step["calls"]
    ]
    rounds = state.get("recovery", [])
    extra = {}
    if policy == "adaptive":
        # Persist only the host's decision codes, never text from the project or model.
        extra["adaptive"] = {k: state["adaptive"][k] for k in ("preference", "level", "reasons")}
    if "challenge" in state:
        gate = state["challenge"]
        histories = [c["runs"] for c in gate["cases"]]
        if not live and gate["status"] not in ("skipped", "passed", "failed"):
            raise ValueError("Invalid scripted challenge")
        if not live and gate.get("reason") not in (None, "not_reached", "covered"):
            raise ValueError("Scripted challenge did not run as intended")
        extra.update(
            {
                "challenge_status": gate["status"],
                "challenge_reason": gate.get("reason"),
                "probe_runs": [[(r["attempt"], r["status"]) for r in runs] for runs in histories],
            }
        )
        if "requirement_coverage" in state:
            extra["coverage"] = coverage_receipt(state)
    return {
        **extra,
        "phase": state["phase"],
        "declared": state["phase"] == "complete",
        "suite": state["suite"],
        "repairs": state["repairs"],
        "strengthened": state.get("strengthened", False),
        "no_edit_repairs": state.get("repair_edits", []).count(False),
        "diagnoses": sum(bool(r.get("diagnosis")) for r in rounds),
        "plans": sum(bool(r.get("plan")) for r in rounds),
        "restores": sum(r.get("restore") == "restored" for r in rounds),
        "stalls": sum(r.get("progress") in {"unchanged", "stalled", "regressed"} for r in rounds),
        "progress": [r.get("progress") for r in rounds],
        "handoff": bool(state.get("handoff")),
        "actions": actions,
        "interventions": chat["interventions"],
        "blocked": live.blocked if live else 0,
        "elapsed_s": round(elapsed, 6),
        "cost_usd": detail["cost_usd"],
        "calls": calls,
    }


def trial(
    cid, arm, number=1, live=None, *, catalog=SYNTHETIC, provider=None, approval_policy=_permission
):
    case = catalog.cases[cid]
    identity = {"case": cid, "arm": arm, "round": number, "source": "live" if live else "scripted"}
    with tempfile.TemporaryDirectory(prefix="recovery-") as scratch:
        root = Path(scratch).resolve()
        project = root / "project"
        project.mkdir()
        for name, text in case.files.items():
            relative = Path(name)
            if relative.anchor or ".." in relative.parts:
                raise ValueError("Fixture files must stay inside the trial project")
            target = project / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
        app = (_StrongApplication if arm == "strong" else Application)(root / "state")
        try:
            if live:
                live.begin(identity)
            row = _workbench(
                app, project, case, arm, live, provider=provider, approval_policy=approval_policy
            )
        finally:
            for store in app.stores.values():
                store.close()
        if row is None:
            return None
        if live:
            live.verify_project(project, case)

        # Hidden vectors never enter the project or either agent's context.
        # Even withheld answers are graded in the same isolated interpreter.
        start = time.perf_counter()
        grade = live.grade if live else _grade
        try:
            result = grade(root, project, catalog.hidden[cid])
        except (OSError, subprocess.SubprocessError, ValueError):
            if not live:
                raise
            # Retain prior pairs and all charges. A missing judge receipt cannot
            # establish whether the candidate passed or failed.
            live.stop = live.stop or "judge_failed"
            return None
        if live and live.stop:
            return None
        return {**identity, **row, **result, "judge_s": round(time.perf_counter() - start, 6)}


def run(folder, cases, *, arms=ARMS, rounds=1, live=None, catalog=SYNTHETIC, trial_fn=trial):
    plan = manifest(cases, arms, rounds, live, catalog=catalog)
    folder.mkdir(parents=True, exist_ok=False)

    def save_plan():
        (folder / "plan.json").write_text(
            json.dumps(plan, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
        )

    save_plan()
    if live:
        live.ledger = folder / "ledger.jsonl"
        live.ledger.touch()
    with (folder / "runs.jsonl").open("x", encoding="utf-8", newline="\n") as log:
        for number, cid, arm in plan["schedule"]:
            row = trial_fn(cid, arm, number, live)
            if row is None:
                if not live or not live.stop:
                    raise ValueError("Recovery trial did not return an outcome")
                plan["stop_reason"] = live.stop
                save_plan()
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
    return write_report(folder, catalog=catalog)


def main(argv=None, *, catalog=SYNTHETIC, trial_fn=trial, live_cls=Live, description=__doc__):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--list-cases", action="store_true", help="List task IDs and exit")
    parser.add_argument("--cases", nargs="+", choices=tuple(catalog.cases))
    parser.add_argument("--arms", nargs="+", choices=catalog.arms, default=catalog.arms)
    parser.add_argument("--rounds", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--live", action="store_true", help="Use paid configured models")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--budget-usd")
    args = parser.parse_args(argv)
    if args.list_cases:
        print("\n".join(catalog.cases))
        return 0
    if not args.folder:
        parser.error("Supply a fresh output folder")
    live = None
    if args.live:
        if not (args.config and args.budget_usd and args.cases):
            parser.error("--live requires --config, --budget-usd and explicit --cases")
        live = live_cls(args.config, args.budget_usd)
    elif args.config or args.budget_usd is not None:
        parser.error("Select --live to use a provider")
    result = run(
        args.folder,
        args.cases or list(catalog.cases),
        arms=args.arms,
        rounds=args.rounds,
        live=live,
        catalog=catalog,
        trial_fn=trial_fn,
    )
    return int(not result["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
