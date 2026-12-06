"""Repeat the fixed five repository tasks through OpenCode with post-edit checks."""

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from getpass import getpass
from pathlib import Path

from patch_trials import PUBLIC_NOTE
from repo_middle import load_cases
from run_study import ARMS, MODELS, PRICES, Study, now, one
from visible_checks import source

from specharness import __version__

TASKS = ["click-3152", "packaging-1246", "packaging-1316", "click-3068", "packaging-1332"]
PARALLEL = 3


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def code_hashes():
    from specharness import engine

    package = Path(engine.__file__).parent
    research = Path(__file__).parent
    files = [
        package / n
        for n in (
            "__init__.py",
            "engine.py",
            "selective.py",
            "localization.py",
            "segments.py",
            "postcheck.py",
            "workspace_checks.py",
            "app.py",
        )
    ] + [
        research / n
        for n in (
            "run_study.py",
            "opencode_trial.py",
            "patch_trials.py",
            "visible_checks.py",
            "repo_middle.py",
            "validated_study.py",
        )
    ]
    return {f.name: sha(f.read_bytes()) for f in files}


def run_round(folder, cases, key, number, frozen, *, fallback_on_invalid=False, arms=ARMS):
    if frozen != code_hashes():
        raise ValueError("Study code changed after freeze")
    folder.mkdir(exist_ok=False)
    study = Study(
        folder,
        key,
        cases,
        "selective",
        timeout_s=480,
        max_steps=42,
        fallback_on_invalid=fallback_on_invalid,
    )
    study.patch_validation = True
    shift = number - 1
    tasks = TASKS[shift:] + TASKS[:shift]
    offset = shift % len(arms)
    dispatch_arms = arms[offset:] + arms[:offset]
    ordered = [
        (tasks[(i + j) % len(tasks)], arm)
        for i in range(len(tasks))
        for j, arm in enumerate(dispatch_arms)
    ]
    plan = {
        "started": now(),
        "specharness_version": __version__,
        "round": number,
        "phase": "formal",
        "suite": "middle",
        "cases": TASKS,
        "arms": arms,
        "models": MODELS,
        "usd_per_million": PRICES,
        "review_mode": "selective",
        "fallback_on_invalid": fallback_on_invalid,
        "sample_rate": 0,
        "temperature": 0,
        "service_tier": "default",
        "max_completion_tokens": 4096,
        "local_repair_completion_cap": 2500,
        "max_gateway_steps": 42,
        "timeout_s": 480,
        "parallel_trials": PARALLEL,
        "cost_cutoff_usd": 10,
        "max_repairs_per_patch": 2,
        "max_repairs_per_task": 4,
        "public_note": PUBLIC_NOTE,
        "code_sha256": frozen,
        "python": sys.version,
        "opencode": "2.3.2",
        "dispatch": ordered,
        "prompt_sha256": {k: sha(v["prompt"].encode()) for k, v in cases.items()},
        "public_check_sha256": {k: sha(source(k).encode()) for k in cases},
        "sources": {
            k: {f: v[f] for f in ("revision", "gold_revision", "archive_sha256", "url")}
            for k, v in cases.items()
        },
    }
    (folder / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    try:
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            futures = [pool.submit(one, study, cid, arm) for cid, arm in ordered]
            for future in as_completed(futures):
                future.result()
    finally:
        for store in study.app.stores.values():
            store.close()
        study.http.close()
    print(f"ROUND COMPLETE {number}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rounds", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--fallback-on-invalid", action="store_true")
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    args = parser.parse_args()
    if len(set(args.arms)) != len(args.arms):
        parser.error("Duplicate arm")
    root = args.directory.resolve()
    root.mkdir(exist_ok=True, parents=True)
    folders = [root / f"round-{n}" for n in range(1, args.rounds + 1)]
    if any(p.exists() for p in folders):
        parser.error("A planned round already exists")
    fixtures = load_cases()
    cases = {k: fixtures[k] for k in TASKS}
    frozen = code_hashes()
    key = os.environ.get("OPENAI_API_KEY") or getpass("OpenAI project key (hidden): ").strip()
    if not key:
        raise SystemExit("No API key")
    for number, folder in enumerate(folders, 1):
        run_round(
            folder,
            cases,
            key,
            number,
            frozen,
            fallback_on_invalid=args.fallback_on_invalid,
            arms=args.arms,
        )


if __name__ == "__main__":
    main()
