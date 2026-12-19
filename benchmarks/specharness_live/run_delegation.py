"""Run only the fixed read-only fixtures on pinned OpenAI snapshots. Requires explicit --live."""

import argparse
import copy
import json
import os
import sys
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from getpass import GetPassWarning, getpass
from pathlib import Path

import httpx

from specharness.app import Problem
from specharness.config import DEFAULT
from specharness.delegation_study import ARMS, iter_trials, manifest, run_trial
from specharness.lab_live import COMPLETION_TOKENS

MODELS = {"weak": "gpt-4.1-mini-2025-04-14", "strong": "gpt-4.1-2025-04-14"}
# Tenths of a microdollar per token: default input, cached input, output.
RATES = {"weak": (4, 1, 16), "strong": (20, 5, 80)}
UNIT = 10_000_000
WINDOW = 1_047_576
LIMIT = 12
URL = "https://api.openai.com/v1/chat/completions"


def write_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def append(path, data):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n")


def usage_cost(role, usage):
    i, cached, o = RATES[role]
    n_in, n_out = usage["prompt_tokens"], usage["completion_tokens"]
    n_cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
    if (
        any(type(n) is not int or n < 0 for n in (n_in, n_cached, n_out))
        or n_cached > n_in
        or n_in > WINDOW
        or n_out > COMPLETION_TOKENS
    ):
        raise ValueError("invalid usage")
    return ((n_in - n_cached) * i + n_cached * cached + n_out * o, n_in * i + n_out * o)


def _http_failure(response):
    result = f"http_{response.status_code}"
    try:
        code = response.json().get("error", {}).get("code")
    except (ValueError, TypeError, AttributeError):
        return result
    if code in (
        "insufficient_quota",
        "rate_limit_exceeded",
        "invalid_api_key",
        "context_length_exceeded",
        "model_not_found",
        "billing_hard_limit_reached",
    ):
        result += "_" + code
    return result


class Run:
    payload_fields = ("messages", "tools", "tool_choice", "response_format", "parallel_tool_calls")

    def __init__(self, folder, cap, http):
        self.folder = folder
        self.cap = cap
        self.http = http
        self.lock = threading.Lock()
        self.held = self.charged = self.standard = self.attempts = 0
        self.http_posts = self.rate_limited_posts = 0
        self.stop = None

    def report(self):
        with self.lock:
            return {
                "attempts": self.attempts,
                "http_posts": self.http_posts,
                "rate_limited_posts": self.rate_limited_posts,
                "estimate_usd": self.charged / UNIT,
                "standard_usd": self.standard / UNIT,
                "unresolved_upper_usd": self.held / UNIT,
                "stop_reason": self.stop,
            }

    def post(self, identity, payload):
        return self.http.post(URL, json=payload)

    def request(self, identity, role, req):
        # Reserve the full model window at uncached rates, plus the entire completion.
        # This overestimates each possible call even if a client changes its tokenizer.
        reserve = WINDOW * RATES[role][0] + COMPLETION_TOKENS * RATES[role][2]
        payload = {k: req[k] for k in self.payload_fields if k in req}
        payload.update(
            model=MODELS[role],
            temperature=0,
            stream=False,
            service_tier="default",
            max_completion_tokens=COMPLETION_TOKENS,
            store=False,
        )

        attempt = None
        connections = uncertain = limited = 0
        while True:
            with self.lock:
                if self.stop or self.charged + self.held + reserve > self.cap:
                    self.stop = self.stop or "budget_exhausted"
                    raise Problem(429, "Study stopped.")
                self.held += reserve
                if attempt is None:
                    self.attempts += 1
                    attempt = self.attempts
                self.http_posts += 1
                audit = {**identity, "seq": self.http_posts, "attempt_id": attempt, "role": role}

            retry = 0
            release = False
            failure = "transport_error"
            try:
                response = self.post(identity, payload)
                if response.status_code != 200:
                    failure = _http_failure(response)
                    if failure == "http_429_rate_limit_exceeded":
                        limited += 1
                        if limited <= 2:
                            retry = 5 * limited
                            release = True
                else:
                    failure = "invalid_receipt"
                    data = response.json()
                    if (
                        data.get("model") != MODELS[role]
                        or data.get("service_tier", "default") != "default"
                    ):
                        raise ValueError()
                    billed, standard = usage_cost(role, data["usage"])
                    if standard > reserve:
                        raise ValueError()
                    break
            except (httpx.ConnectTimeout, httpx.ConnectError, httpx.ProxyError) as exc:
                failure = type(exc).__name__
                connections += 1
                release = True
                if connections <= 3:
                    retry = connections
            except (
                httpx.ReadTimeout,
                httpx.WriteTimeout,
                httpx.ReadError,
                httpx.WriteError,
                httpx.RemoteProtocolError,
            ) as exc:
                failure = type(exc).__name__
                # The request may already have been billed. Retain its full reservation.
                uncertain += 1
                if uncertain <= 2:
                    retry = uncertain
            except httpx.HTTPError as exc:
                failure = type(exc).__name__
            except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError):
                pass

            with self.lock:
                if release:
                    self.held -= reserve
                if failure.startswith("http_429"):
                    self.rate_limited_posts += 1
                if not retry:
                    self.stop = self.stop or failure
                append(
                    self.folder / "ledger.jsonl",
                    {**audit, "error": failure, "reserved_usd": 0 if release else reserve / UNIT},
                )
                if self.stop:
                    raise Problem(502, "Provider did not return a usable receipt.") from None
            time.sleep(retry)
        with self.lock:
            self.held -= reserve
            self.charged += billed
            self.standard += standard
            append(
                self.folder / "ledger.jsonl",
                {
                    **audit,
                    "input_tokens": data["usage"]["prompt_tokens"],
                    "output_tokens": data["usage"]["completion_tokens"],
                    "cached_tokens": (data["usage"].get("prompt_tokens_details") or {}).get(
                        "cached_tokens", 0
                    ),
                    "estimate_usd": billed / UNIT,
                    "standard_usd": standard / UNIT,
                },
            )
        return data, billed

    def trial(self, job):
        number, case, arm = job
        identity = {"round": number, "case_id": case.id, "arm": arm}
        config = copy.deepcopy(DEFAULT)
        config["sample_rate"] = 0
        for role, model in MODELS.items():
            config[role].update(
                model=model, input_price=RATES[role][0] / 10, output_price=RATES[role][2] / 10
            )
        total = 0
        incomplete = False

        def complete(role, req):
            nonlocal total, incomplete
            try:
                data, cost = self.request(identity, role, req)
            except Problem:
                incomplete = True
                raise
            total += cost
            return data

        row = run_trial(case, arm, config, complete, call_limit=LIMIT)
        if incomplete:
            return None
        row.update(round=number, provider_estimate_usd=total / UNIT)
        return row


def _budget(value):
    try:
        return Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("Expected a decimal budget.") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument(
        "--budget-usd", type=_budget, required=True, help="Per invocation. Maximum 30."
    )
    parser.add_argument("--rounds", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args(argv)
    if not args.budget_usd.is_finite() or not 0 < args.budget_usd <= 30:
        parser.error("budget must be in (0,30]")
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key and sys.stdin.isatty():
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                key = getpass("OpenAI API key (hidden, used for this run only): ").strip()
        except (GetPassWarning, EOFError, OSError):
            parser.error("Hidden input unavailable. Set OPENAI_API_KEY.")
    if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        parser.error("Set OPENAI_API_KEY to run paid trials.")
    root = args.output
    root.mkdir(parents=True, exist_ok=False)
    plan = {
        **manifest(args.rounds),
        "source": "openai_chat_completions",
        "scope": "live",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "models": MODELS,
        "price_per_million": {
            k: {"input": v[0] / 10, "cached": v[1] / 10, "output": v[2] / 10}
            for k, v in RATES.items()
        },
        "limit_usd": float(args.budget_usd),
        "max_calls_per_trial": LIMIT,
        "temperature": 0,
        "workers": args.workers,
        "review_mode": "selective",
        "sample_rate": 0,
        "fallback_on_invalid": True,
    }
    write_json(root / "manifest.json", plan)
    (root / "rows.jsonl").touch()
    try:
        client = httpx.Client(
            timeout=httpx.Timeout(60, connect=12),
            follow_redirects=False,
            headers={"Authorization": "Bearer " + key},
        )
    except (httpx.HTTPError, OSError, ValueError, RuntimeError, ImportError):
        # Client initialization can contain sensitive endpoint or proxy details.
        plan.update(stop_reason="client_setup_error", completed_trials=0)
        write_json(root / "manifest.json", plan)
        return 1
    with client as http:
        run = Run(root, int(args.budget_usd * UNIT), http)
        jobs = list(iter_trials(args.rounds))
        done = 0
        start = time.monotonic()
        try:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                for i in range(0, len(jobs), len(ARMS)):
                    batch = jobs[i : i + len(ARMS)]
                    for row in pool.map(run.trial, batch):
                        if row is not None:
                            append(root / "rows.jsonl", row)
                            done += 1
                    print(f"{batch[0][1].id} {done}/{len(jobs)} {run.report()}", flush=True)
                    if run.stop:
                        break
        finally:
            plan.update(
                run.report(), completed_trials=done, wall_seconds=round(time.monotonic() - start, 3)
            )
            write_json(root / "manifest.json", plan)
    return int(done != len(jobs) or bool(run.stop))


if __name__ == "__main__":
    sys.exit(main())
