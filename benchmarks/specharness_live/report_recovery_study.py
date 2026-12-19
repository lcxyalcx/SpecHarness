"""Validate and compare recovery policies within the same fixture and round."""

import argparse
import hashlib
import json
import math
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path

from recovery_cases import ARMS, CASES, HIDDEN
from recovery_live import MAX_CALLS
from report_coverage_study import _account, _amount, _key, _read
from report_delivery_ablation import PRICES, _count, _measure, _passed, _ratio, _summary

SUITE = "recovery-study-v1"
REPOSITORY_SUITE = "recovery-repo-v1"
ACTIONS = {"edit", "restore", "baseline", "independent", "suite"}


@dataclass(frozen=True)
class Catalog:
    """Keep repository replays and synthetic projects in distinct matched sets."""

    cases: dict
    hidden: dict
    suite: str = REPOSITORY_SUITE


SYNTHETIC = Catalog(CASES, HIDDEN, SUITE)


def schedule(cases, arms, rounds, *, catalog=None):
    catalog = catalog or SYNTHETIC
    if (
        not cases
        or len(set(cases)) != len(cases)
        or set(cases) - catalog.cases.keys()
        or set(cases) - catalog.hidden.keys()
        or len(arms) < 2
        or len(set(arms)) != len(arms)
        or set(arms) - set(ARMS)
        or type(rounds) is not int
        or not 1 <= rounds <= 5
    ):
        raise ValueError("Use distinct cases, at least two distinct arms and 1 to 5 rounds")
    for number in range(1, rounds + 1):
        for index, cid in enumerate(cases):
            start = (index + number - 1) % len(arms)
            for arm in arms[start:] + arms[:start]:
                yield [number, cid, arm]


def _fingerprint(cid, catalog):
    case = catalog.cases[cid]
    inputs = [asdict(case), case.prompt, case.files, catalog.hidden[cid]]
    data = json.dumps(inputs, sort_keys=True, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def manifest(cases, arms, rounds, live=None, *, catalog=None):
    catalog = catalog or SYNTHETIC
    cases, arms = list(cases), list(arms)
    return {
        "suite": catalog.suite,
        "source": "live" if live else "scripted",
        "arms": arms,
        "cases": cases,
        "rounds": rounds,
        "schedule": list(schedule(cases, arms, rounds, catalog=catalog)),
        "fixture_sha256": {cid: _fingerprint(cid, catalog) for cid in cases},
        "policy": "builtin / adaptive checks / local / selective / sample 0 / per-action approval",
        "max_calls": MAX_CALLS,
        "max_repairs": 2,
        "usd_per_million": live.prices if live else PRICES,
        "usage": "provider receipts"
        if live
        else "ceil(compact JSON bytes / 4) per input and output",
        "live_options": live.options if live else None,
        "stop_reason": None,
    }


def _validate(row, plan, catalog):
    _, cid, arm = _key(row)
    _measure(row["elapsed_s"])
    _measure(row["judge_s"])
    actions, events = row["actions"], row["interventions"]
    if (
        row["source"] != plan["source"]
        or row["phase"] not in {"complete", "incomplete", "stopped"}
        or row["declared"] is not (row["phase"] == "complete")
        or row["declared"]
        and (row["suite"] != "passed" or not actions["independent"])
        or not _count(row["hidden_run"])
        or row["hidden_run"] != len(catalog.hidden[cid])
        or _count(row["hidden_passed"]) > row["hidden_run"]
        or not _count(row["no_edit_repairs"]) <= _count(row["repairs"]) <= plan["max_repairs"]
        or type(row["handoff"]) is not bool
        or row["handoff"]
        and row["declared"]
        or _count(row["diagnoses"])
        and arm not in ("H", "I")
        or (_count(row["plans"]) or _count(row["restores"]))
        and arm != "I"
        or _count(row["restores"]) > actions["restore"]
        or set(actions) != ACTIONS
        or sum(map(_count, actions.values())) != _count(events["allowed"])
        or events["complete"] is not True
        or _count(events["denied"])
        or _count(events["interrupted"])
        or _count(row["blocked"])
        and plan["source"] != "live"
    ):
        raise ValueError("Inconsistent study outcome, recovery or intervention count")
    _count(row["stalls"])
    calls = row["calls"]
    if not 0 < len(calls) <= MAX_CALLS:
        raise ValueError("Missing calls or exceeded call limit")
    for call in calls:
        if call["role"] not in ("strong", "weak") or not math.isclose(
            _measure(call["cost_usd"]),
            float(_amount(plan["usd_per_million"], call)),
            abs_tol=1e-12,
        ):
            raise ValueError("Invalid call cost")
    if not math.isclose(
        math.fsum(c["cost_usd"] for c in calls), _measure(row["cost_usd"]), abs_tol=1e-12
    ):
        raise ValueError("Invalid trial cost")


def _metrics(rows):
    result = _summary(rows)
    delivered, repairs = result["effective_deliveries"], result["repairs"]
    result.update(
        cost_per_effective_delivery_usd=result["cost_usd"] / delivered if delivered else None,
        p95_elapsed_s=sorted(r["elapsed_s"] for r in rows)[math.ceil(0.95 * len(rows)) - 1],
        action_count=sum(result["interventions"].values()),
        actions={k: sum(r["actions"][k] for r in rows) for k in sorted(ACTIONS)},
        calls=sum(len(r["calls"]) for r in rows),
        handoffs=sum(r["handoff"] for r in rows),
        incomplete=sum(not r["declared"] for r in rows),
        blocked_trials=sum(r["blocked"] > 0 for r in rows),
    )
    for key in ("no_edit_repairs", "stalls", "diagnoses", "plans", "restores", "blocked"):
        result[key] = sum(r[key] for r in rows)
    result["no_edit_repair_rate"] = result["no_edit_repairs"] / repairs if repairs else None
    return result


def _contrast(lhs, rhs):
    """Matched changes in delivery, including losses hidden by aggregate success rates."""
    pairs = [
        (a["declared"] and _passed(a), b["declared"] and _passed(b))
        for a, b in zip(lhs, rhs, strict=True)
    ]
    return {
        "gained": pairs.count((False, True)),
        "lost": pairs.count((True, False)),
        "both": pairs.count((True, True)),
        "neither": pairs.count((False, False)),
        "extra_calls": sum(len(r["calls"]) for r in rhs) - sum(len(r["calls"]) for r in lhs),
    }


def summarize(folder, *, catalog=None):
    catalog = catalog or SYNTHETIC
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    cases, arms = plan["cases"], plan["arms"]
    canonical = manifest(cases, arms, plan["rounds"], catalog=catalog)
    order = canonical["schedule"]
    if plan["source"] == "live":
        if plan["live_options"]["max_calls"] != MAX_CALLS:
            raise ValueError("Unexpected model call limit")
        for role in ("weak", "strong"):
            if not all(_measure(plan["usd_per_million"][role][k]) for k in ("input", "output")):
                raise ValueError("Missing provider prices")
        canonical.update(
            source="live",
            usage="provider receipts",
            live_options=plan["live_options"],
            usd_per_million=plan["usd_per_million"],
            stop_reason=plan["stop_reason"],
        )
    if canonical != plan:
        raise ValueError("Study settings or fixture changed")
    rows = list(_read(folder, "runs.jsonl"))
    if [list(_key(r)) for r in rows] != order[: len(rows)]:
        raise ValueError("Duplicate, missing or unplanned trial")
    if (len(rows) < len(order)) != bool(plan["stop_reason"]):
        raise ValueError("Study incomplete or stop reason inconsistent")
    for row in rows:
        _validate(row, plan, catalog)
    # Include charges for partial blocks and any interrupted trial in total spend.
    settled, pending = _account(folder, plan, rows)
    index = {_key(row): row for row in rows}
    pairs = [(n, c) for n, c, a in order if a == arms[0] and all((n, c, b) in index for b in arms)]
    aligned = {a: [index[n, c, a] for n, c in pairs] for a in arms} if pairs else {}
    groups = {a: _metrics(items) for a, items in aligned.items()}
    return {
        "suite": plan["suite"],
        "source": plan["source"],
        "complete": len(rows) == len(order),
        "stop_reason": plan["stop_reason"],
        "expected": len(order),
        "recorded": len(rows),
        "paired_trials": len(pairs) * len(arms),
        "settled_usd": settled,
        "unresolved_upper_usd": pending,
        "groups": groups,
        "contrasts": {
            f"{a} to {b}": _contrast(aligned[a], aligned[b]) for a, b in combinations(aligned, 2)
        },
        "outcomes": {
            f"{c} r{n}": {
                a: {
                    "declared": index[n, c, a]["declared"],
                    "hidden_pass": _passed(index[n, c, a]),
                    "repairs": index[n, c, a]["repairs"],
                    "handoff": index[n, c, a]["handoff"],
                }
                for a in arms
            }
            for n, c in pairs
        },
    }


def markdown(report):
    replay = report["suite"] == REPOSITORY_SUITE
    scripted = report["source"] == "scripted"
    subject = "historical repository excerpts" if replay else "restricted synthetic projects"
    warning = (
        f"**Scripted offline study on {subject}.** Replies, usage and prices are simulated. "
        "This study exercises control flow and cannot predict live model performance."
        if scripted
        else f"**Live study on {subject}.** Estimates use token receipts "
        "and configured prices. Blocked actions include out-of-scope edits and checks."
    )
    approvals = (
        "Times include manual approval waits."
        if replay and not scripted
        else "Test and edit approvals are simulated."
    )
    lines = [
        "# Paired recovery study",
        "",
        "> " + warning,
        "",
        "F uses multi-scenario checks with one optional expansion. G detects stalled repairs. "
        "H adds an independent diagnosis. I adds replanning and checkpoint restoration.",
        "",
        f"Recorded {report['recorded']}/{report['expected']} trials. "
        f"Matched {report['paired_trials']} trials by task and round. "
        f"Total spend including unmatched calls is USD {report['settled_usd']:.6f}.",
        "",
    ]
    if not report["complete"]:
        lines.extend(
            [
                f"**Incomplete ({report['stop_reason']}).** "
                f"Unsettled reservation USD {report['unresolved_upper_usd']:.6f}. "
                "Only complete sets are compared below.",
                "",
            ]
        )
    if not report["groups"]:
        return "\n".join(lines)
    lines.extend(
        [
            "Success requires all hidden checks. Delivery also requires a completion claim. "
            f"False claims are divided by all claims. {approvals} "
            "Times exclude the external judge. P95 uses the nearest rank. "
            "Costs include unsuccessful trials.",
            "",
            "No-edit repairs use file comparisons in every arm. Stalls count detected events. "
            "F has no stall detector, so its zero does not establish progress.",
            "",
            "| Arm | Success | Delivery | False claims | No claim | Handoffs | "
            "Repairs | No edit / repairs | Stalls | Diagnoses | Plans | Restores |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for a, s in report["groups"].items():
        lines.append(
            f"| {a} | {_ratio(s['true_successes'], s['trials'])} | "
            f"{_ratio(s['effective_deliveries'], s['trials'])} | "
            f"{_ratio(s['false_completions'], s['declared'])} | "
            f"{s['incomplete']} | {s['handoffs']} | {s['repairs']} | "
            f"{_ratio(s['no_edit_repairs'], s['repairs'])} | {s['stalls']} | "
            f"{s['diagnoses']} | {s['plans']} | {s['restores']} |"
        )
    lines.extend(
        [
            "",
            "| Arm | USD | USD/delivery | Mean s | P95 s | Judge s | Calls | "
            "Actions | Actions/task | Blocked actions | Affected trials |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for a, s in report["groups"].items():
        unit = s["cost_per_effective_delivery_usd"]
        unit = f"{unit:.6f}" if unit is not None else "N/A"
        lines.append(
            f"| {a} | {s['cost_usd']:.6f} | {unit} | {s['mean_elapsed_s']:.3f} | "
            f"{s['p95_elapsed_s']:.3f} | {s['mean_judge_s']:.3f} | {s['calls']} | "
            f"{s['action_count']} | {s['interventions_per_trial']:.2f} | "
            f"{s['blocked']} | {s['blocked_trials']} |"
        )
    lines.extend(
        [
            "",
            "## Matched changes in delivery",
            "",
            "| Comparison | Gained | Lost | Both | Neither | Change in calls |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for label, d in report["contrasts"].items():
        lines.append(
            f"| {label} | {d['gained']} | {d['lost']} | {d['both']} | {d['neither']} | "
            f"{d['extra_calls']:+d} |"
        )
    lines.extend(
        [
            "",
            "## Task outcomes",
            "",
            "| Task | " + " | ".join(report["groups"]) + " |",
            "|---|" + "---|" * len(report["groups"]),
        ]
    )
    for label, items in report["outcomes"].items():
        cells = [
            ("claim" if row["declared"] else "hold")
            + " / "
            + ("pass" if row["hidden_pass"] else "fail")
            for row in items.values()
        ]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_report(folder, *, catalog=None):
    report = summarize(folder, catalog=catalog)
    (folder / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
    )
    (folder / "report.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    if plan["suite"] == REPOSITORY_SUITE:
        from run_repo_recovery import CATALOG

        write_report(folder, catalog=CATALOG)
    else:
        write_report(folder)
