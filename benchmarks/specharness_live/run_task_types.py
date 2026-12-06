"""Run one paired round across the eight coding task types.

Calls the official OpenAI endpoint and spends money. OpenCode itself only talks to
the local gateway. Set OPENAI_API_KEY before starting; this command does not prompt.
"""

import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from run_study import ARMS, MODELS, PRICES, Study, now, one
from task_types import CASES, TYPES

TIMEOUT_S = 270
MAX_STEPS = 24
PARALLEL = 3


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: run_task_types.py OUTPUT_DIRECTORY")
    root = Path(sys.argv[1]).resolve()
    root.mkdir(parents=True, exist_ok=False)
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    study = Study(root, key, CASES, "selective", timeout_s=TIMEOUT_S, max_steps=MAX_STEPS)
    ordered = [(case_id, arm) for case_id in CASES for arm in ARMS]
    plan = {
        "started": now(),
        "suite": "task-types",
        "task_types": {case_id: case["task_type"] for case_id, case in CASES.items()},
        "type_labels": TYPES,
        "cases": list(CASES),
        "arms": ARMS,
        "review_mode": "selective",
        "models": MODELS,
        "usd_per_million": PRICES,
        "temperature": 0,
        "service_tier": "default",
        "max_completion_tokens": 4096,
        "max_gateway_steps": MAX_STEPS,
        "timeout_s": TIMEOUT_S,
        "parallel_trials": PARALLEL,
        "cost_cutoff_usd": 10,
        "python": sys.version,
        "opencode": "2.3.2",
        "source_sha256": hashlib.sha256(
            Path(__file__).with_name("task_types.py").read_bytes()
        ).hexdigest(),
    }
    (root / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    try:
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            futures = [pool.submit(one, study, case_id, arm) for case_id, arm in ordered]
            for future in as_completed(futures):
                future.result()
    finally:
        for store in study.app.stores.values():
            store.close()
        study.http.close()
    print(f"TASK TYPES COMPLETE {len(ordered)}", flush=True)


if __name__ == "__main__":
    main()
