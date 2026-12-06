"""Freeze the formal task set from independent baseline screening receipts."""

import argparse
import itertools
import json
import math
from pathlib import Path


def select(screenings, *, allow_smaller=False):
    cases = {}
    uncertain = {}
    for folder in screenings:
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        if plan["phase"] != "screening" or set(plan["arms"]) != {"weak_only", "strong_only"}:
            raise ValueError(f"Expected a separate two-arm screening study: {folder}")
        for cid in plan["cases"]:
            if cid in cases:
                raise ValueError(f"Repeated screening case: {cid}")
            cases[cid] = {}
        for line in (folder / "runs.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            case = cases[r["case"]]
            if r["arm"] in case or not r.get("tests_run") or not r["detail"]["steps"]:
                raise ValueError(f"Incomplete or duplicate screening session: {r['session_id']}")
            case[r["arm"]] = r["success"]
            if r["stop_reason"] not in {"completed", "tests_failed"}:
                log = folder / "trials" / r["case"] / r["arm"] / "opencode.stdout"
                if not log.exists() or "Trial exceeded its gateway step limit" not in log.read_text(
                    encoding="utf-8", errors="replace"
                ):
                    uncertain[r["case"]] = r["stop_reason"]
    if any(set(v) != {"weak_only", "strong_only"} for v in cases.values()):
        raise ValueError("Screening unfinished")
    for n in (5, 4, 3) if allow_smaller else (5,):
        best, best_score = None, None
        for group in itertools.combinations((c for c in cases if c not in uncertain), n):
            w = sum(cases[t]["weak_only"] for t in group)
            s = sum(cases[t]["strong_only"] for t in group)
            if s < math.ceil(0.6 * n) or w > math.floor(0.6 * n) or s <= w:
                continue
            score = (s - w, s)
            if best_score is None or score > best_score:
                best, best_score = group, score
        if best:
            return {
                "screening": cases,
                "uncertain_termination": uncertain,
                "formal_cases": list(best),
                "selected_size": len(best),
            }
    return {
        "screening": cases,
        "uncertain_termination": uncertain,
        "formal_cases": [],
        "selected_size": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screenings", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-smaller", action="store_true")
    args = parser.parse_args()
    result = select(args.screenings, allow_smaller=args.allow_smaller)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("Formal tasks:", *result["formal_cases"])
