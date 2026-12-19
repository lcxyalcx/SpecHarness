"""Paired OpenCode evaluation against the official OpenAI Chat Completions endpoint."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from getpass import getpass
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
from cases import CASES

from specagent.server import OpenAIBackend
from specharness.app import Application, Handler, Problem

MODELS = {"weak": "gpt-4.1-mini-2025-04-14", "strong": "gpt-4.1-2025-04-14"}
PRICES = {
    "weak": {"input": 0.4, "cached": 0.1, "output": 1.6},
    "strong": {"input": 2, "cached": 0.5, "output": 8},
}
ARMS = ["weak_only", "adaptive", "strong_only"]
OFFICIAL = "https://api.openai.com/v1"


def now():
    return datetime.now(timezone.utc).isoformat()


class Study:
    def __init__(
        self, output, key, cases, mode, *, timeout_s, max_steps, fallback_on_invalid=False
    ):
        self.output = output
        self.key = key
        self.http = httpx.Client(timeout=85)
        self.app = Application(output / "db")
        self.config = self.app.settings.read()
        self.config["review_mode"] = mode
        self.config["fallback_on_invalid"] = fallback_on_invalid
        if mode == "selective":
            self.config["sample_rate"] = 0
        self.cases = cases
        self.timeout_s = timeout_s
        self.max_steps = max_steps
        for role, model in MODELS.items():
            self.config[role].update(
                model=model, input_price=PRICES[role]["input"], output_price=PRICES[role]["output"]
            )
        self.append_lock = threading.Lock()
        self.total_usd = 0.0

    def append(self, file, data):
        with self.append_lock, (self.output / file).open("a", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False) + "\n")

    def step_limit(self, sid):
        raise Problem(429, "Trial exceeded its gateway step limit.")

    def complete(self, sid, step, role, req, *, phase=None):
        if self.total_usd >= 10:
            raise Problem(429, "Study cost cutoff reached.")
        model = MODELS[role]
        payload = OpenAIBackend(OFFICIAL, "", 85).prepare_request(req, model=model)
        payload["temperature"] = 0
        payload.pop("max_tokens", None)
        payload["max_completion_tokens"] = (
            min(req.get("max_tokens", 4096), 4096) if phase == "postcheck_repair" else 4096
        )
        payload["service_tier"] = "default"
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        entry = {
            "session_id": sid,
            "step": step,
            "role": role,
            "model": model,
            "time": now(),
            "payload_sha256": digest,
        }
        if phase:
            entry["phase"] = phase
        if role == "strong" and req.get("response_format", {}).get("type") in {
            "json_object",
            "json_schema",
        }:
            # Record review targets on the outbound call, even if receipt validation fails.
            try:
                review = json.loads(req["messages"][-1]["content"])
            except (TypeError, ValueError, KeyError):
                review = {}
            if isinstance(review, dict) and "target_ids" in review:
                entry["review_targets"] = review["target_ids"]
                entry["review_chars"] = sum(len(m["content"]) for m in req["messages"])
                entry["review_protocol"] = req["response_format"]["type"]
        for attempt in range(4):
            try:
                raw = self.http.post(
                    OFFICIAL + "/chat/completions",
                    headers={"Authorization": "Bearer " + self.key},
                    json=payload,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                # Connection establishment precedes sending the POST. Other transport
                # errors can happen after sending it, so we do not retry them here.
                if attempt < 3:
                    self.append(
                        "connect-retries.jsonl",
                        {
                            **entry,
                            "error": type(exc).__name__,
                            "attempt": attempt + 1,
                        },
                    )
                    time.sleep(2**attempt)
                    continue
                self.append("ledger.jsonl", {**entry, "error": type(exc).__name__})
                raise Problem(502, "OpenAI connection establishment failed") from None
            except httpx.TransportError as exc:
                self.append("ledger.jsonl", {**entry, "error": type(exc).__name__})
                raise Problem(502, "OpenAI transport failure") from None
            if raw.status_code != 429 or attempt == 3:
                break
            err = raw.json().get("error", {})
            if err.get("code") == "insufficient_quota":
                break
            self.append("throttles.jsonl", {**entry, "status": 429, "attempt": attempt + 1})
            try:
                wait = float(raw.headers.get("retry-after", ""))
            except ValueError:
                wait = 3 * 2**attempt
            time.sleep(max(1, min(30, wait)))
        if not raw.is_success:
            try:
                err = raw.json().get("error", {})
            except ValueError:
                err = {}
            reason = str(err.get("message", ""))[:400].replace(self.key, "[redacted]")
            self.append(
                "ledger.jsonl",
                {
                    **entry,
                    "error": f"HTTP {raw.status_code}",
                    "code": err.get("code"),
                    "message": reason,
                    "request_id": raw.headers.get("x-request-id"),
                },
            )
            raise Problem(
                502,
                f"OpenAI HTTP {raw.status_code}: {err.get('code')}",
                upstream_status=raw.status_code,
            ) from None
        result = raw.json()
        usage = result["usage"]
        prompt, output = usage["prompt_tokens"], usage["completion_tokens"]
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
        price = PRICES[role]
        cost = (
            (prompt - (cached or 0)) * price["input"]
            + (cached or 0) * price["cached"]
            + output * price["output"]
        ) / 1_000_000
        with self.append_lock:
            self.total_usd += cost
        self.append(
            "ledger.jsonl",
            {
                **entry,
                "id": result["id"],
                "model": result["model"],
                "finish_reason": result["choices"][0].get("finish_reason"),
                "service_tier": result.get("service_tier"),
                "request_id": raw.headers.get("x-request-id"),
                "prompt_tokens": prompt,
                "cached_tokens": cached,
                "completion_tokens": output,
            },
        )
        return result


class Endpoint:
    """A loopback port per trial keeps every OpenCode auxiliary call in its assigned arm."""

    def __init__(self, study, arm, sid, *, task_routing=None):
        self.study, self.arm, self.sid = study, arm, sid
        self.config = study.config
        if task_routing is not None:
            if task_routing not in ("off", "local", "llm") or arm != task_routing:
                raise ValueError("Unknown or inconsistent task routing arm")
            # All three interventions use the same adaptive policy after task assessment.
            self.arm = "adaptive"
            self.config = {**study.config, "task_routing": task_routing}
        self.stores = study.app.stores
        self.settings = study.app.settings
        self.lock = threading.Lock()
        self.closed = False
        self.patch_host = None

    def step(self, req, _native_id, *, request_id=None):
        with self.lock:
            if self.closed:
                raise Problem(410, "Trial ended.")
            store = self.stores["live"]
            idx = store.next_step(self.sid)
            if idx > self.study.max_steps:
                self.study.step_limit(self.sid)

            def call(role, body):
                return self.study.complete(self.sid, idx, role, body)

            def repair(role, body):
                return self.patch_host.complete(idx, role, body)

            workspace = self.patch_host.workspace if self.patch_host else None
            role = "weak" if self.arm == "weak_only" else "strong"
            if self.arm == "adaptive" or workspace:
                if self.arm != "adaptive":
                    req = {
                        **req,
                        "spec_harness": {**req.get("spec_harness", {}), "route": role},
                    }
                return self.study.app.step(
                    req,
                    self.sid,
                    complete=call,
                    config=self.config,
                    request_id=request_id,
                    workspace=workspace,
                    repair_complete=repair if workspace else None,
                )
            decision = {
                "route": role,
                "requested_route": role,
                "reason": f"explicit {role} route",
                "index": idx,
                "drafted_segments": 0,
                "reviewed_segments": 0,
                "accepted_segments": 0,
                "repaired_segments": 0,
                "segments": [],
            }
            start = time.monotonic()
            try:
                result = call(role, req)
            except Problem:
                decision.update(
                    status="failed",
                    calls=[{"role": role, "phase": "direct", "status": "error"}],
                )
                store.record(
                    self.sid, idx, decision, round((time.monotonic() - start) * 1000), PRICES
                )
                raise
            usage = result["usage"]
            decision["calls"] = [
                {
                    "role": role,
                    "phase": "direct",
                    "model": result["model"],
                    "status": "ok",
                    "input_tokens": usage["prompt_tokens"],
                    "output_tokens": usage["completion_tokens"],
                }
            ]
            store.record(self.sid, idx, decision, round((time.monotonic() - start) * 1000), PRICES)
            return dict(result, model="specharness"), decision


def trial_id(case_id, arm, number=None):
    return f"{case_id}--{arm}" if number is None else f"{case_id}--r{number}--{arm}"


def one(study, case_id, arm, *, round_number=None, task_routing=None):
    from opencode_trial import run_trial

    sid = trial_id(case_id, arm, round_number)
    endpoint = Endpoint(study, arm, sid, task_routing=task_routing)
    root = study.output / "trials"
    if round_number is not None:
        root = root / f"round-{round_number}"
    if getattr(study, "patch_validation", False):
        from patch_trials import TrialChecks

        endpoint.patch_host = TrialChecks(endpoint, case_id)
    started = time.monotonic()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        httpd.app = endpoint
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.1})
        thread.start()
        print(f"START {sid}", flush=True)
        try:
            row = run_trial(
                root=root,
                case_id=case_id,
                arm=arm,
                case=copy.deepcopy(study.cases[case_id]),
                session_id=sid,
                base_url=f"http://127.0.0.1:{httpd.server_port}/v1",
                timeout_s=study.timeout_s,
                patch_host=endpoint.patch_host,
            )
        except Exception as exc:
            row = {
                "case": case_id,
                "arm": arm,
                "session_id": sid,
                "success": False,
                "exit_code": None,
                "tests_run": 0,
                "tests_passed": 0,
                "elapsed_s": round(time.monotonic() - started, 2),
                "stop_reason": "runner_error:" + str(exc)[:220],
            }
        finally:
            httpd.shutdown()
            thread.join()
            with endpoint.lock:
                endpoint.closed = True
    store = study.app.stores["live"]
    if store.session_detail(sid):
        store.set_outcome(
            sid, "success" if row["success"] else "failed", elapsed_ms=row.get("wall_elapsed_ms")
        )
    row["detail"] = store.session_detail(sid) or {"steps": []}
    study.append("runs.jsonl", row)
    print(
        f"END {sid} success={row['success']} tests={row['tests_passed']}/{row['tests_run']} "
        f"steps={len(row['detail']['steps'])} {row['stop_reason']}",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--suite", choices=("original", "repositories", "middle", "middleplus"), default="original"
    )
    parser.add_argument("--review-mode", choices=("broad", "selective"), default="broad")
    parser.add_argument("--fallback-on-invalid", action="store_true")
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    parser.add_argument("--cases", nargs="+", metavar="CASE_ID")
    parser.add_argument("--phase", choices=("regression", "screening", "formal"))
    args = parser.parse_args()
    if args.suite != "original":
        if args.suite in {"middle", "middleplus"}:
            from repo_middle import load_cases
        else:
            from repo_cases import load_cases

        cases = load_cases()
        if args.suite == "middleplus":
            from repo_middle_reserve import load_cases as load_reserve

            reserve = load_reserve()
            if cases.keys() & reserve.keys():
                raise ValueError("Duplicate task ID in reserve pool")
            cases.update(reserve)
        timeout_s, max_steps = 480, 42
    else:
        cases = CASES
        timeout_s, max_steps = 270, 24
    if len(set(args.arms)) != len(args.arms):
        parser.error("Duplicate arm")
    if args.cases:
        if len(set(args.cases)) != len(args.cases) or set(args.cases) - cases.keys():
            parser.error("Unknown or duplicate case ID")
        cases = {cid: cases[cid] for cid in args.cases}
    if args.phase == "screening" and "adaptive" in args.arms:
        parser.error("Screening only uses single-model baselines")
    out = args.directory.resolve()
    out.mkdir(parents=True, exist_ok=False)
    key = os.environ.get("OPENAI_API_KEY") or getpass("OpenAI project key (hidden): ").strip()
    if not key:
        raise SystemExit("No key provided")
    study = Study(
        out,
        key,
        cases,
        args.review_mode,
        timeout_s=timeout_s,
        max_steps=max_steps,
        fallback_on_invalid=args.fallback_on_invalid,
    )
    tasks = list(cases)
    plan = {
        "started": now(),
        "cases": tasks,
        "suite": args.suite,
        "review_mode": args.review_mode,
        "fallback_on_invalid": args.fallback_on_invalid,
        "arms": args.arms,
        "phase": args.phase,
        "models": MODELS,
        "usd_per_million": PRICES,
        "sample_rate": study.config["sample_rate"],
        "escalate_after": study.config["escalate_after"],
        "timeout_s": timeout_s,
        "max_gateway_steps": max_steps,
        "temperature": 0,
        "max_completion_tokens": 4096,
        "service_tier": "default",
        "parallel_trials": 3,
        "cost_cutoff_usd": 10,
    }
    fixture = {
        "middle": "repo_middle.py",
        "middleplus": "repo_middle.py",
        "repositories": "repo_cases.py",
        "original": "cases.py",
    }[args.suite]
    plan["fixture_sha256"] = hashlib.sha256(
        Path(__file__).with_name(fixture).read_bytes()
    ).hexdigest()
    if args.suite == "middleplus":
        plan["reserve_fixture_sha256"] = hashlib.sha256(
            Path(__file__).with_name("repo_middle_reserve.py").read_bytes()
        ).hexdigest()
    from specharness import engine

    src = Path(engine.__file__).parent
    plan["policy_files_sha256"] = {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted(src.glob("*.py"))
        if f.name in {"selective.py", "engine.py", "segments.py"}
    }
    if args.suite != "original":
        plan["sources"] = {
            cid: {
                k: case[k]
                for k in ("revision", "gold_revision", "url", "archive_sha256")
                if k in case
            }
            for cid, case in cases.items()
        }
    plan["prompt_sha256"] = {
        cid: hashlib.sha256(case["prompt"].encode("utf-8")).hexdigest()
        for cid, case in cases.items()
    }
    plan["transport_connect_retries"] = 3
    plan["runner_sha256"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (Path(__file__), Path(__file__).with_name("opencode_trial.py"))
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    with ThreadPoolExecutor(max_workers=3) as pool:
        ordered = [
            (tasks[(i + j) % len(tasks)], arm)
            for i in range(len(tasks))
            for j, arm in enumerate(args.arms)
        ]
        for start in range(0, len(ordered), 3):
            wave = [pool.submit(one, study, cid, arm) for cid, arm in ordered[start : start + 3]]
            for future in as_completed(wave):
                future.result()
    for store in study.app.stores.values():
        store.close()
    study.http.close()
    print(f"COMPLETE {out}", flush=True)


if __name__ == "__main__":
    main()
