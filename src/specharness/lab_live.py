"""Compare the built-in delegated workflow using the configured model endpoints."""

import argparse
import json
import logging
import os
import sys
import tempfile
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import __version__
from .app import Application, Problem, provider_client
from .compare import ARMS, compare, render
from .config import Settings
from .native_chat import DELEGATE_TOOL, run_turn
from .segments import InvalidStep, json_object
from .selective import turn_events

SUITE = "delegated-readonly-v1"
ROUTES = {"weak_only": "weak", "adaptive": "auto", "strong_only": "strong"}
COMPLETION_TOKENS = 1024


@dataclass(frozen=True)
class Case:
    id: str
    complexity: str
    files: dict[str, str]
    question: str
    expected: str | int

    def prompt(self):
        filenames = ", ".join(self.files)
        return (
            f"Use {DELEGATE_TOOL} once for a read-only investigation. "
            f"Ask the subagent to read and cite each of these files: {filenames}. "
            "Use its evidence to answer the question. Keep the project unchanged. "
            'Return only a JSON object with the single key "answer" and no Markdown.\n'
            + self.question
        )


CASES = (
    Case(
        "catalog-lookup",
        "routine",
        {"catalog.csv": "item,sku\nlinen,LN-408\nwool,WL-631\ncotton,CT-052\n"},
        "What is the SKU of linen? Return it as a string.",
        "LN-408",
    ),
    Case(
        "inventory-sum",
        "routine",
        {
            "inventory.csv": (
                "warehouse,item,status,count\nwest,mug,available,14\n"
                "east,mug,available,23\nnorth,mug,reserved,31\nwest,bowl,available,45\n"
            )
        },
        "How many mugs are available across all warehouses? Return an integer.",
        37,
    ),
    Case(
        "release-precedence",
        "critical",
        {
            "release-policy.txt": (
                "Use the base batch size. An exact region override wins over the base. "
                "An exact service override wins over both only if enabled for the stage.\n"
            ),
            "release.json": (
                '{"base_batch_size":40,"regions":{"west":24},"services":'
                '{"orchard":{"batch_size":8,"stages":["production"]}}}\n'
            ),
        },
        "A release operator will use this result to configure a rollout. Resolve the override "
        "precedence and stage condition before recommending a value. What batch size applies to "
        "service orchard in region west at the staging stage? Return an integer.",
        24,
    ),
)


def _evidenced_complexity(messages, case):
    for msg, name, args, issued in turn_events(messages):
        if not issued or name != DELEGATE_TOOL:
            continue
        try:
            receipt = json_object(msg.get("content"))
        except InvalidStep:
            continue
        evidence = receipt.get("evidence")
        if receipt.get("ok") is not True or not isinstance(evidence, list):
            continue
        paths = set()
        for row in evidence:
            if not isinstance(row, dict) or row.get("tool") != "read_file":
                continue
            target = row.get("target")
            if isinstance(target, str):
                path = PurePosixPath(target.replace("\\", "/")).as_posix()
                if path in case.files and row.get("result") == case.files[path]:
                    paths.add(path)
        if paths == case.files.keys():
            return args["complexity"]
    return None


class Trial:
    """Drive the existing chat loop while fixing the evaluation arm and call budget."""

    def __init__(self, app, config, provider, case, arm, call_limit):
        self.app = app
        self.settings = app.settings
        self.config = config
        self.provider = provider
        self.case = case
        self.route = ROUTES[arm]
        self.call_limit = call_limit
        self.attempts = 0
        self.exhausted = False
        self.delegate_complexity = None
        self.answer = None

    def complete(self, role, request):
        if self.attempts >= self.call_limit:
            self.exhausted = True
            raise Problem(429, "已达到本试次调用上限。")
        self.attempts += 1
        return self.provider(role, {**request, "max_completion_tokens": COMPLETION_TOKENS})

    def step(self, request, sid):
        if self.attempts >= self.call_limit:
            self.exhausted = True
            raise Problem(429, "已达到本试次调用上限。")
        hints = request.get("spec_harness", {})
        if self.route != "auto":
            request = {**request, "spec_harness": {**hints, "route": self.route}}
        response, decision = self.app.step(request, sid, complete=self.complete, config=self.config)
        message = response["choices"][0]["message"]
        if hints.get("worker") != "delegate" and not message.get("tool_calls"):
            self.delegate_complexity = _evidenced_complexity(request["messages"], self.case)
            try:
                parsed = json_object(message.get("content"))
            except InvalidStep:
                parsed = {}
            if set(parsed) == {"answer"}:
                self.answer = parsed["answer"]
        return response, decision

    def run(self, root, sid):
        root.mkdir(parents=True)
        for name, content in self.case.files.items():
            (root / name).write_text(content, encoding="utf-8", newline="\n")
        chat = {
            "id": sid,
            "project": str(root),
            "events": [{"kind": "user", "text": self.case.prompt()}],
        }
        store = self.app.stores["live"]
        store.register_session(sid)
        stopped = threading.Event()
        started = time.perf_counter()
        interrupted = False
        try:
            run_turn(self, chat, lambda *_: None, lambda _: False, stopped)
        except (Problem, ValueError):
            interrupted = True
        finally:
            stopped.set()
        elapsed_ms = (time.perf_counter() - started) * 1000
        expected = self.case.expected
        exact_answer = type(self.answer) is type(expected) and self.answer == expected
        if self.exhausted:
            verdict = "call_limit"
        elif interrupted:
            verdict = "turn_error"
        elif self.delegate_complexity is None:
            verdict = "missing_delegate_evidence"
        else:
            verdict = "passed" if exact_answer else "incorrect_answer"
        store.set_outcome(
            sid, "success" if verdict == "passed" else "failed", elapsed_ms=elapsed_ms
        )
        steps = store.session_detail(sid)["steps"]
        return {
            "session_id": sid,
            "verdict": verdict,
            "provider_attempts": self.attempts,
            "exact_answer": exact_answer,
            "delegate_evidence": self.delegate_complexity is not None,
            "delegate_complexity": self.delegate_complexity,
            "scenario_complexity": self.case.complexity,
            "delegate_routes": dict(
                Counter(step["route"] for step in steps if step.get("worker") == "delegate")
            ),
            "call_phases": dict(Counter(call["phase"] for step in steps for call in step["calls"])),
        }


def run_live(config, *, rounds=1, call_limit=16, timeout=30, complete=None):
    """Run matched trials in temporary workspaces and return the canonical report."""
    if not 1 <= rounds <= 5 or not 1 <= call_limit <= 40 or not 1 <= timeout <= 120:
        raise ValueError(
            "Use 1 to 5 rounds, 1 to 40 calls per trial and a timeout of 1 to 120 seconds."
        )
    scope = "live" if complete is None else "demo"
    if complete is None:
        for role in ("weak", "strong"):
            key_env = config[role]["key_env"]
            if key_env and not os.environ.get(key_env):
                raise ValueError(
                    f"Set {key_env} in this terminal for the {role} model before running the study."
                )
        complete = provider_client(config, timeout=timeout)
    manifest, trials = {"cases": []}, []
    with tempfile.TemporaryDirectory(prefix="specharness-lab-") as folder:
        root = Path(folder)
        app = Application(root / "runtime")
        try:
            for round_index in range(rounds):
                for case_index, case in enumerate(CASES):
                    case_id = f"{case.id}-r{round_index + 1}"
                    match = {"id": case_id}
                    rotation = (round_index + case_index) % len(ARMS)
                    for arm in ARMS[rotation:] + ARMS[:rotation]:
                        sid = f"{case_id}-{arm}"
                        match[arm] = sid
                        trial = Trial(app, config, complete, case, arm, call_limit)
                        trial_report = trial.run(root / "fixtures" / sid, sid)
                        trials.append({"case_id": case_id, "arm": arm, **trial_report})
                    manifest["cases"].append(match)
            report = compare(manifest, app.stores["live"].session_detail, scope=scope)
        finally:
            for store in app.stores.values():
                store.close()
    report["study"] = {
        "suite": SUITE,
        "specharness_version": __version__,
        "rounds": rounds,
        "fixtures": len(CASES),
        "call_limit_per_trial": call_limit,
        "request_timeout_seconds": timeout,
        "max_completion_tokens": COMPLETION_TOKENS,
        "review_mode": config["review_mode"],
        "fallback_on_invalid": config["fallback_on_invalid"],
        "escalate_after": config["escalate_after"],
        "sample_rate": config["sample_rate"],
        "models": {
            role: {k: config[role][k] for k in ("model", "input_price", "output_price")}
            for role in ("weak", "strong")
        },
        "trials": trials,
    }
    report["source"] = "configured_model_endpoints" if scope == "live" else "injected_completions"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="specharness lab --live",
        description="Compare read-only delegation on saved endpoints. API charges may apply.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path.home() / ".specharness",
        help="Folder containing config.json (default ~/.specharness).",
    )
    parser.add_argument(
        "--rounds", type=int, default=1, help="Rounds per scenario, 1 to 5 (default 1)."
    )
    parser.add_argument(
        "--calls-per-trial",
        type=int,
        default=16,
        help="Model call limit per trial, 1 to 40 (default 16).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Timeout per request in seconds, 1 to 120 (default 30).",
    )
    parser.add_argument(
        "--json", action="store_true", dest="as_json", help="Print the report as JSON."
    )
    parser.add_argument(
        "--require-lab-targets",
        action="store_true",
        help="Exit with code 1 unless the live study meets all three targets.",
    )
    args = parser.parse_args(argv)
    logging.getLogger("specagent.server").setLevel(logging.CRITICAL)
    try:
        if not (args.data_dir / "config.json").is_file():
            raise ValueError(
                "No saved endpoints. Save them in Model settings or specify --data-dir."
            )
        config = Settings(args.data_dir).read()
        report = run_live(
            config, rounds=args.rounds, call_limit=args.calls_per_trial, timeout=args.timeout
        )
    except (OSError, ValueError) as exc:
        print(f"Live study failed. {exc}", file=sys.stderr)
        return 2
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(render(report))
        attempts = sum(row["provider_attempts"] for row in report["study"]["trials"])
        print(
            f"\nLive read-only study | Scenarios {len(CASES)} | Rounds {args.rounds}"
            f" | Strategies 3 | Requests {attempts}"
        )
    return int(args.require_lab_targets and report["lab_targets"]["status"] != "passed")


if __name__ == "__main__":
    sys.exit(main())
