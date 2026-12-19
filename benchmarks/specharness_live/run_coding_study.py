"""Opt-in, capped three-arm OpenCode study of the local task_types fixtures."""

import argparse
import hashlib
import os
import sys
import tempfile
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from getpass import GetPassWarning, getpass
from pathlib import Path

import httpx
import run_delegation as budget
from run_study import ARMS, MODELS, PRICES, Study, now, one
from task_types import CASES, TYPES

from specharness.app import Problem

MAX_STEPS = MAX_CALLS = 24
TIMEOUT = 270
REASONS = {
    "completed",
    "cli_timeout",
    "cli_error",
    "cli_incomplete",
    "tests_timeout",
    "tests_failed",
}


class CodingBudget(budget.Run):
    payload_fields = (*budget.Run.payload_fields, "stop")


def prepare(req):
    """Keep OpenCode tool contracts. The local gateway streams the upstream non-streamed reply."""
    payload = {key: req[key] for key in CodingBudget.payload_fields if req.get(key) is not None}
    if not payload.get("tools"):
        for field in ("tools", "tool_choice", "parallel_tool_calls"):
            payload.pop(field, None)
    if not payload.get("stop"):
        payload.pop("stop", None)
    return payload


def trace(step):
    return {
        **{
            key: step.get(key)
            for key in (
                "index",
                "route",
                "requested_route",
                "status",
                "duration_ms",
                "cost_usd",
            )
        },
        "calls": [
            {
                key: call.get(key)
                for key in (
                    "role",
                    "phase",
                    "status",
                    "attempt",
                    "input_tokens",
                    "output_tokens",
                    "cost_usd",
                )
            }
            for call in step["calls"]
        ],
    }


class CodingStudy(Study):
    def __init__(self, scratch, output, cases, key, cap, *, budget_class=CodingBudget):
        # The inherited HTTP client belongs only to this process. The original complete()
        # and its independent cutoff are never used.
        super().__init__(
            scratch,
            "",
            cases,
            "selective",
            timeout_s=TIMEOUT,
            max_steps=MAX_STEPS,
            fallback_on_invalid=True,
        )
        self.http.headers["Authorization"] = "Bearer " + key
        self.budget = budget_class(output, cap, self.http)
        self.identities = {
            f"{cid}--{arm}": {"case_id": cid, "arm": arm} for cid in cases for arm in ARMS
        }
        self.usage = Counter()
        self.cost = Counter()
        self.omitted = set()
        self.exhausted = set()
        self.finished = set()

    def complete(self, sid, step, role, req, *, phase=None):
        # run_study.Endpoint serializes all steps for a given session, including auxiliary calls.
        identity = self.identities[sid]
        if self.usage[sid] >= MAX_CALLS:
            self.exhausted.add(sid)
            raise Problem(400, "Trial call limit reached.")
        self.usage[sid] += 1
        try:
            result, charged = self.budget.request(
                {**identity, "step": step, "session_id": sid}, role, prepare(req)
            )
        except Problem:
            self.omitted.add(sid)
            raise
        self.cost[sid] += charged
        return result

    def append(self, file, row):
        # one() also prints the stop reason after this hook. Never print runner exception text.
        sid = row["session_id"]
        if row.get("stop_reason") not in REASONS:
            row["stop_reason"] = "runner_error"
        if sid in self.omitted:
            row["stop_reason"] = "study_stopped"
            return
        if row["stop_reason"] == "runner_error" or not self.usage[sid]:
            with self.budget.lock:
                self.budget.stop = self.budget.stop or "runner_error"
            return
        if sid in self.exhausted:
            row.update(success=False, stop_reason="call_limit")
        result = self.result(row)
        with self.append_lock:
            budget.append(self.budget.folder / "runs.jsonl", result)
            self.finished.add(sid)

    def result(self, row):
        sid = row["session_id"]
        detail = row["detail"]
        return {
            **{
                key: row[key]
                for key in (
                    "session_id",
                    "case",
                    "arm",
                    "success",
                    "tests_run",
                    "tests_passed",
                    "stop_reason",
                    "elapsed_s",
                    "wall_elapsed_ms",
                )
            },
            "task_type": self.cases[row["case"]]["task_type"],
            "provider_attempts": self.usage[sid],
            "provider_estimate_usd": self.cost[sid] / budget.UNIT,
            "detail": {
                "steps": [trace(step) for step in detail["steps"]],
                "known_cost_usd": detail.get("known_cost_usd"),
                "cost_usd": detail.get("cost_usd"),
            },
        }

    def record_progress(self, plan):
        remaining = {
            job["case_id"] for sid, job in self.identities.items() if sid not in self.finished
        }
        plan.update(
            **self.budget.report(),
            completed_trials=len(self.finished),
            complete_cases=[cid for cid in self.cases if cid not in remaining],
        )
        path = self.budget.folder / "plan.json"
        budget.write_json(path.with_suffix(".tmp"), plan)
        path.with_suffix(".tmp").replace(path)


def run(output, cases, key, limit, workers):
    plan = {
        "suite": "task-types",
        "started": now(),
        "cases": list(cases),
        "task_types": {cid: case["task_type"] for cid, case in cases.items()},
        "type_labels": TYPES,
        "arms": ARMS,
        "review_mode": "selective",
        "models": MODELS,
        "usd_per_million": PRICES,
        "parallel_trials": workers,
        "service_tier": "default",
        "temperature": 0,
        "sample_rate": 0,
        "fallback_on_invalid": True,
        "max_completion_tokens": budget.COMPLETION_TOKENS,
        "max_gateway_steps": MAX_STEPS,
        "max_calls_per_trial": MAX_CALLS,
        "timeout_s": TIMEOUT,
        "limit_usd": float(limit),
        "expected_trials": len(cases) * len(ARMS),
        "opencode": "2.3.2",
        "source_sha256": hashlib.sha256(
            Path(__file__).with_name("task_types.py").read_bytes()
        ).hexdigest(),
    }
    output.mkdir(parents=True, exist_ok=False)
    (output / "runs.jsonl").touch()
    budget.write_json(output / "plan.json", plan)
    with tempfile.TemporaryDirectory(prefix="coding-study-") as tmp:
        study = CodingStudy(Path(tmp), output, cases, key, int(limit * budget.UNIT))
        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for i, cid in enumerate(cases):
                    k = i % len(ARMS)
                    for start in range(0, len(ARMS), workers):
                        arms = (ARMS[k:] + ARMS[:k])[start : start + workers]
                        jobs = [pool.submit(one, study, cid, arm) for arm in arms]
                        for job in jobs:
                            job.result()
                        study.record_progress(plan)
                        if study.budget.stop:
                            return 1
        finally:
            study.record_progress(plan)
            study.http.close()
            for store in study.app.stores.values():
                store.close()
    return int(plan["completed_trials"] != plan["expected_trials"])


def api_key(parser):
    key = os.environ.pop("OPENAI_API_KEY", "").strip()
    if not key and sys.stdin.isatty():
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                key = getpass("OpenAI API key (hidden): ").strip()
        except (GetPassWarning, EOFError, OSError):
            parser.error("Hidden input unavailable.")
    if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        parser.error("Set OPENAI_API_KEY.")
    return key


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--budget-usd", type=budget._budget, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 4), default=3)
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES))
    args = parser.parse_args(argv)
    if not args.budget_usd.is_finite() or not 0 < args.budget_usd <= 30:
        parser.error("budget must be in (0,30]")
    if args.cases and len(set(args.cases)) != len(args.cases):
        parser.error("Duplicate task.")
    if args.output.exists():
        parser.error("Select a new output directory.")
    cases = {cid: CASES[cid] for cid in args.cases or CASES}
    key = api_key(parser)
    try:
        return run(args.output, cases, key, args.budget_usd, args.workers)
    except (httpx.HTTPError, OSError, ValueError, RuntimeError, ImportError):
        print("Study stopped. Check the saved plan and ledger.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
