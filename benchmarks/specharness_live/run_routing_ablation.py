"""Compare off/local/llm on identical OpenCode projects. Select --scripted or --live."""

import argparse
import hashlib
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import complex_tasks
import httpx
import run_coding_study as coding
import run_delegation as budget
from report_routing_ablation import ARMS, write_report
from run_study import MODELS, PRICES, now, one, trial_id

from specharness import engine, selective, task_routing

CONTROLS = ("clamp-ends", "running-balance", "page-window")
CASES = {
    **complex_tasks.CASES,
    **{cid: {**coding.CASES[cid], "task_type": "control"} for cid in CONTROLS},
}
CLASSIFIER_LIMIT = task_routing.classifier_request("")["max_completion_tokens"]


def schedule(cases, rounds):
    """Rotate the first arm across both tasks and repetitions, keeping triplets together."""
    for number in range(1, rounds + 1):
        for index, cid in enumerate(cases):
            offset = (index + number - 1) % len(ARMS)
            yield number, cid, ARMS[offset:] + ARMS[:offset]


def _fingerprint(case):
    blob = json.dumps(case, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(blob).hexdigest()


def _plan(cases, rounds, workers, limit, source):
    here = Path(__file__).parent
    files = [
        Path(module.__file__) for module in (engine, selective, task_routing, coding, budget)
    ] + [here / name for name in ("run_study.py", "opencode_trial.py", "run_routing_ablation.py")]
    if source == "scripted":
        files += [here / "scripted_routing.py", here / "complex_tasks.py"]
    return {
        "suite": "task-routing-v1",
        "study_id": uuid4().hex,
        "source": source,
        "started": now(),
        "cases": list(cases),
        "task_types": {cid: case["task_type"] for cid, case in cases.items()},
        "task_sha256": {cid: _fingerprint(case) for cid, case in cases.items()},
        "code_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        "rounds": rounds,
        "arms": list(ARMS),
        "schedule": list(schedule(cases, rounds)),
        "expected_trials": len(cases) * rounds * len(ARMS),
        "parallel_trials": workers,
        "models": MODELS,
        "usd_per_million": PRICES,
        "limit_usd": float(limit) if source == "live" else None,
        "review_mode": "selective",
        "sample_rate": 0,
        "fallback_on_invalid": True,
        "temperature": 0,
        "service_tier": "default",
        "max_completion_tokens": budget.COMPLETION_TOKENS,
        "classifier_max_completion_tokens": CLASSIFIER_LIMIT,
        "max_gateway_steps": coding.MAX_STEPS,
        "max_calls_per_trial": coding.MAX_CALLS,
        "timeout_s": coding.TIMEOUT,
        "opencode": "2.3.2",
    }


class RoutingBudget(coding.CodingBudget):
    def post(self, identity, payload):
        # Keep the product classifier's smaller output cap. Reserve at the full study cap.
        schema = (payload.get("response_format") or {}).get("json_schema", {})
        if schema.get("name") == "task_assessment":
            payload["max_completion_tokens"] = CLASSIFIER_LIMIT
        return self.send(identity, payload)

    def send(self, identity, payload):
        return super().post(identity, payload)


class ScriptedBudget(RoutingBudget):
    def send(self, identity, payload):
        from scripted_routing import scripted_completion

        cid = identity["case_id"]
        return httpx.Response(200, json=scripted_completion(cid, CASES[cid], payload))


class RoutingStudy(coding.CodingStudy):
    def __init__(self, scratch, output, cases, plan, key, cap):
        super().__init__(
            scratch,
            output,
            cases,
            key,
            cap,
            budget_class=ScriptedBudget if plan["source"] == "scripted" else RoutingBudget,
        )
        self.identities = {
            trial_id(cid, arm, number): {
                "case_id": cid,
                "round": number,
                "arm": arm,
                "source": plan["source"],
                "study_id": plan["study_id"],
            }
            for number, cid, order in plan["schedule"]
            for arm in order
        }
        self.task_steps = set()

    def step_limit(self, sid):
        # A hard trial cap must not encourage OpenCode to retry a rate-limit response.
        self.exhausted.add(sid)
        raise coding.Problem(400, "Trial step limit reached.")

    def complete(self, sid, step, role, req, *, phase=None):
        if req.get("tools"):
            self.task_steps.add((sid, step))
        return super().complete(sid, step, role, req, phase=phase)

    def result(self, row):
        result = super().result(row)
        sid = row["session_id"]
        result.update({k: self.identities[sid][k] for k in ("round", "source", "study_id")})
        detail = result["detail"]
        for step, original in zip(detail["steps"], row["detail"]["steps"], strict=True):
            step["task_assessment"] = original.get("task_assessment")
            step["task_request"] = (sid, step["index"]) in self.task_steps
            if sid in self.exhausted:
                # A local cap rejection never reached the provider. Preserve billed calls
                # on the same step. Provider failures abort the study before this hook.
                for call in step["calls"]:
                    if call["status"] == "error" and call["cost_usd"] is None:
                        call["cost_usd"] = 0
                if all(c["cost_usd"] is not None for c in step["calls"]):
                    step["cost_usd"] = sum(c["cost_usd"] for c in step["calls"])
        if sid in self.exhausted and all(s["cost_usd"] is not None for s in detail["steps"]):
            detail["cost_usd"] = sum(s["cost_usd"] for s in detail["steps"])
            detail["known_cost_usd"] = detail["cost_usd"]
        return result


def run(output, cases, *, rounds, workers, live, key="", limit=None):
    if live and (not key or limit is None or not 0 < limit <= 30):
        raise ValueError("Live runs require credentials and a budget in (0, 30]")
    plan = _plan(cases, rounds, workers, limit, "live" if live else "scripted")
    output.mkdir(parents=True, exist_ok=False)
    (output / "runs.jsonl").touch()
    budget.write_json(output / "plan.json", plan)
    # Scripted receipts run through the same accounting code without a provider request.
    cap = int(limit * budget.UNIT) if live else 1_000 * budget.UNIT
    with tempfile.TemporaryDirectory(prefix="routing-ablation-") as tmp:
        study = RoutingStudy(Path(tmp), output, cases, plan, key if live else "", cap)
        plan["escalate_after"] = study.config["escalate_after"]
        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for number, cid, order in plan["schedule"]:
                    for start in range(0, len(order), workers):
                        jobs = [
                            pool.submit(one, study, cid, arm, round_number=number, task_routing=arm)
                            for arm in order[start : start + workers]
                        ]
                        for job in jobs:
                            job.result()
                        study.record_progress(plan)
                        if study.budget.stop:
                            return 1
        finally:
            study.http.close()
            for store in study.app.stores.values():
                store.close()
            study.record_progress(plan)
            write_report(output)
    return int(plan["completed_trials"] != plan["expected_trials"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scripted", action="store_true", help="Local reference edits, no API")
    mode.add_argument("--live", action="store_true", help="Paid OpenAI calls and generated code")
    parser.add_argument("--budget-usd", type=budget._budget)
    parser.add_argument("--workers", type=int, choices=range(1, 4), default=1)
    parser.add_argument("--rounds", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES))
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("Select a new output directory.")
    if args.cases and len(set(args.cases)) != len(args.cases):
        parser.error("Duplicate task.")
    limit = args.budget_usd
    if args.live and (limit is None or not limit.is_finite() or not 0 < limit <= 30):
        parser.error("--live requires --budget-usd in (0, 30]")
    if args.scripted and limit is not None:
        parser.error("--budget-usd is only valid with --live")
    key = coding.api_key(parser) if args.live else ""
    cases = {cid: CASES[cid] for cid in args.cases or CASES}
    return run(
        args.output,
        cases,
        rounds=args.rounds,
        workers=args.workers,
        live=args.live,
        key=key,
        limit=limit,
    )


if __name__ == "__main__":
    sys.exit(main())
