"""Validate and compare recovery policies within the same fixture and round."""

import argparse
import hashlib
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path

from coverage_live import MAX_OUTPUT
from engineering_calibration import (
    calibrate,
    calibration_lines,
    coverage_metrics,
    validate_coverage,
)
from recovery_cases import ARMS, CASES, HIDDEN
from recovery_live import MAX_CALLS
from report_coverage_study import _account, _amount, _key, _read
from report_delivery_ablation import PRICES, _count, _measure, _passed, _ratio, _summary

from specharness.adaptive import level_for
from specharness.delivery import resolve_mode

SUITE = "recovery-study-v1"
REPOSITORY_SUITE = "recovery-repo-v1"
ENGINEERING_SUITE = "engineering-v1"
COVERAGE_SUITE = "engineering-v2"
ADAPTIVE_SUITE = "adaptive-v1"
MAPPED_SUITES = {COVERAGE_SUITE, ADAPTIVE_SUITE}
ENGINEERING_SUITES = {ENGINEERING_SUITE, *MAPPED_SUITES}
ADAPTIVE_ARMS = ("adaptive", "strong")
LEVELS = ("pending", "base", "challenge", "coverage")
ACTIONS = {"edit", "restore", "baseline", "independent", "suite"}


@dataclass(frozen=True)
class Catalog:
    """Keep repository replays and synthetic projects in distinct matched sets."""

    cases: dict
    hidden: dict
    suite: str = REPOSITORY_SUITE
    transfer: frozenset = frozenset()
    scripts: dict | None = None

    @property
    def arms(self):
        if self.suite == ADAPTIVE_SUITE:
            return ("F", "L", *ADAPTIVE_ARMS)
        if self.suite == COVERAGE_SUITE:
            return ("F", "K", "L", "M")
        return ("F", "I", "J", "K") if self.suite == ENGINEERING_SUITE else ARMS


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
        or set(arms) - set(catalog.arms)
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
    if catalog.suite in MAPPED_SUITES:
        inputs.extend([catalog.scripts[cid], cid in catalog.transfer])
    data = json.dumps(inputs, sort_keys=True, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def manifest(cases, arms, rounds, live=None, *, catalog=None):
    catalog = catalog or SYNTHETIC
    cases, arms = list(cases), list(arms)
    split = {}
    if catalog.suite in MAPPED_SUITES:
        split["transfer_cases"] = [c for c in cases if c in catalog.transfer]
    if catalog.suite == ADAPTIVE_SUITE:
        split["preference"] = "balanced"
        split["strategies"] = {
            arm: {
                "recovery_policy": "adaptive" if arm == "strong" else arm,
                "model_routing": "strong" if arm == "strong" else "workbench",
            }
            for arm in arms
        }
    return {
        **split,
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


def _validate_probes(row):
    if not {"challenge_status", "probe_runs"} <= row.keys():
        raise ValueError("Missing challenge receipt")
    status, runs = row["challenge_status"], row["probe_runs"]
    actions = _count(row["actions"].get("challenge", 0))
    reused = row.get("coverage", {}).get("decision") == "reuse" and status == "skipped"
    if (
        status not in ("skipped", "unverified", "declined", "passed", "failed")
        or row["declared"] != (status == "passed" or reused)
        or status in ("passed", "failed")
        and row.get("challenge_reason") is not None
        or status == "skipped"
        and row.get("challenge_reason") not in ("covered", "not_reached")
        or not isinstance(runs, list)
        or len(runs) > 3
        or status == "skipped"
        and (runs or actions)
        or status in ("passed", "failed")
        and (not runs or not actions)
    ):
        raise ValueError("Inconsistent challenge result")
    for history in runs:
        attempts = [_count(n) for n, _ in history]
        if (
            len(history) > actions
            or attempts != sorted(set(attempts))
            or any(n > row["repairs"] for n in attempts)
            or any(s not in ("passed", "failed", "error", "skipped") for _, s in history)
            or status in ("passed", "failed")
            and (len(history) != actions or attempts[-1] != row["repairs"])
            or status == "passed"
            and history[-1][1] != "passed"
        ):
            raise ValueError("Invalid challenge history")
    if status == "failed" and not any(h[-1][1] == "failed" for h in runs):
        raise ValueError("Missing failed challenge")


def _validate_adaptive(row, plan, case):
    decision = row.get("adaptive", {})
    if not isinstance(decision, dict):
        raise ValueError("Invalid adaptive verification receipt")
    reasons = decision.get("reasons")
    level = decision.get("level")
    if (
        set(decision) != {"preference", "level", "reasons"}
        or decision["preference"] != plan["preference"]
        or level not in LEVELS
        or not isinstance(reasons, list)
        or bool(reasons) != (level != "pending")
        or level == "pending"
        and row["declared"]
    ):
        raise ValueError("Invalid adaptive verification receipt")
    if reasons:
        fix = resolve_mode("adaptive", case.prompt) == "compare"
        if level_for(decision["preference"], reasons) != level or ("fix" in reasons) != fix:
            raise ValueError("Adaptive verification level disagrees with the task or signals")
        # The decision is frozen at the first green checks. A later repair triggered
        # by a failed challenge must not appear as a reason for that decision.
        if (
            ("strengthened" in reasons) != row["strengthened"]
            or "repairs" in reasons
            and not row["repairs"]
            or not all(row["actions"][k] for k in ("independent", "suite", "baseline"))
        ):
            raise ValueError("Adaptive verification lacks the required checks")
        for history in row.get("probe_runs", []):
            if history and bool(history[0][0]) != ("repairs" in reasons):
                raise ValueError("Repair signal disagrees with the first challenge attempt")
    if row["arm"] == "strong" and any(
        call["role"] != "strong" or call["phase"] != "direct" for call in row["calls"]
    ):
        raise ValueError("Strong-only trial must use the direct strong route throughout")
    return level


def _validate(row, plan, catalog):
    _, cid, arm = _key(row)
    _measure(row["elapsed_s"])
    _measure(row["judge_s"])
    actions, events = row["actions"], row["interventions"]
    level = None
    if catalog.suite == ADAPTIVE_SUITE and arm in ADAPTIVE_ARMS:
        level = _validate_adaptive(row, plan, catalog.cases[cid])
    elif "adaptive" in row:
        raise ValueError("Unexpected adaptive verification receipt")
    probes = catalog.suite in ENGINEERING_SUITES and (
        arm in ("J", "K", "L", "M") or level in ("challenge", "coverage")
    )
    if catalog.suite in MAPPED_SUITES and (arm in ("L", "M") or level == "coverage"):
        script = catalog.scripts[cid] if plan["source"] == "scripted" else None
        validate_coverage(row, script=script)
    elif "coverage" in row or row.get("challenge_reason") == "covered":
        raise ValueError("Unexpected coverage receipt")
    if probes:
        _validate_probes(row)
    elif any(key in row for key in ("challenge_status", "probe_runs", "challenge_reason")):
        raise ValueError("Unexpected challenge")
    if (
        row["source"] != plan["source"]
        or row["phase"] not in {"complete", "incomplete", "stopped"}
        or row["declared"] is not (row["phase"] == "complete")
        or row["declared"]
        and (row["suite"] != "passed" or not actions["independent"])
        or catalog.suite == ADAPTIVE_SUITE
        and row["declared"]
        and not (actions["baseline"] and actions["suite"])
        or not _count(row["hidden_run"])
        or row["hidden_run"] != len(catalog.hidden[cid])
        or _count(row["hidden_passed"]) > row["hidden_run"]
        or not _count(row["no_edit_repairs"]) <= _count(row["repairs"]) <= plan["max_repairs"]
        or type(row["handoff"]) is not bool
        or row["handoff"]
        and row["declared"]
        or _count(row["diagnoses"])
        and arm not in ("H", "I", "K", "L", "M", *ADAPTIVE_ARMS)
        or (_count(row["plans"]) or _count(row["restores"]))
        and arm not in ("I", "K", "L", "M", *ADAPTIVE_ARMS)
        or _count(row["restores"]) > actions["restore"]
        or set(actions)
        != (ACTIONS | {"challenge"} if probes and "challenge" in actions else ACTIONS)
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
    if "adaptive" in rows[0]:
        result["levels"] = dict.fromkeys(LEVELS, 0)
        result["levels"].update(Counter(r["adaptive"]["level"] for r in rows))
        result["reasons"] = dict(Counter(k for r in rows for k in r["adaptive"]["reasons"]))
        result["strong_calls"] = sum(c["role"] == "strong" for r in rows for c in r["calls"])
    if "adaptive" in rows[0] or any("challenge_status" in r for r in rows):
        result["actions"]["challenge"] = sum(r["actions"].get("challenge", 0) for r in rows)
        result["challenged"] = sum(bool(r.get("probe_runs")) for r in rows)
        caught = []
        for r in rows:
            attempts = (status for history in r.get("probe_runs", []) for _, status in history)
            if "failed" in attempts:
                caught.append(r)
        result["counterexamples"] = len(caught)
        result["recovered_after_challenge"] = sum(r["declared"] and _passed(r) for r in caught)
    mapped = [r for r in rows if "coverage" in r]
    if mapped:
        result["coverage"] = coverage_metrics(mapped)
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


def _validate_live_plan(plan):
    options = plan["live_options"]
    if (
        not isinstance(options, dict)
        or options.get("max_calls") != MAX_CALLS
        or options.get("max_output") != MAX_OUTPUT
        or plan["stop_reason"]
        not in (
            None,
            "judge_failed",
            "cancelled",
            "approval_denied",
            "unknown_action",
            "call_limit",
            "budget",
            "unsettled",
            "receipt_overrun",
        )
    ):
        raise ValueError("Unexpected live limits or stop reason")
    for role in ("weak", "strong"):
        if not all(_measure(plan["usd_per_million"][role][k]) for k in ("input", "output")):
            raise ValueError("Missing provider prices")


def summarize(folder, *, catalog=None):
    try:
        return _summarize(folder, catalog=catalog)
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("Malformed study plan, trial or ledger entry") from exc


def _summarize(folder, *, catalog=None):
    catalog = catalog or SYNTHETIC
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    cases, arms = plan["cases"], plan["arms"]
    canonical = manifest(cases, arms, plan["rounds"], catalog=catalog)
    order = canonical["schedule"]
    if plan["source"] == "live":
        _validate_live_plan(plan)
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
    extra = {}
    if catalog.suite in ENGINEERING_SUITES:
        cohorts = {}
        reconstructed = {c for c in cases if catalog.cases[c].origin == "reconstruction"}
        partitions = {"history": set(cases) - reconstructed, "reconstruction": reconstructed}
        if catalog.suite in MAPPED_SUITES:
            partitions.update(original=set(cases) - catalog.transfer, transfer=catalog.transfer)
        for cohort, members in partitions.items():
            tasks = [cid for cid in cases if cid in members]
            cohort_rows = {
                a: [r for r in items if r["case"] in tasks] for a, items in aligned.items()
            }
            cohorts[cohort] = {
                "tasks": tasks,
                "groups": {a: _metrics(items) for a, items in cohort_rows.items() if items},
            }
        extra.update(cohorts=cohorts)
        if catalog.suite in MAPPED_SUITES:
            extra["arms"] = arms
        if catalog.suite == COVERAGE_SUITE:
            extra["calibration"] = calibrate(
                cohorts,
                aligned,
                source=plan["source"],
                full=not plan["stop_reason"] and set(cases) == catalog.cases.keys(),
            )
    return {
        **extra,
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
                    **(
                        {"level": index[n, c, a]["adaptive"]["level"]} if a in ADAPTIVE_ARMS else {}
                    ),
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


def _adaptive_lines(report):
    arms = [a for a in report["groups"] if a in ADAPTIVE_ARMS]
    if not arms:
        return []
    lines = [
        "",
        "## Adaptive verification decisions",
        "",
        "A pending trial stopped before the decision. Base keeps the original checks. "
        "Challenge adds independent examples. Coverage also maps requirements to tests. "
        "The level is the chosen plan, even if the subsequent verification failed.",
        "",
        "| Arm | Pending | Base | Challenge | Coverage | Gaps passed | Strong calls |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in arms:
        group = report["groups"][arm]
        counts = " | ".join(str(group["levels"][k]) for k in LEVELS)
        mapped = group.get("coverage", {})
        gaps = _ratio(mapped.get("passed_gaps", 0), mapped.get("gaps", 0))
        calls = _ratio(group["strong_calls"], group["calls"])
        lines.append(f"| {arm} | {counts} | {gaps} | {calls} |")
    if report["source"] == "scripted":
        lines.extend(
            [
                "",
                "The study uses the same scripted replies across arms. Differences in model "
                "calls and simulated cost reflect routing, without measuring model quality.",
            ]
        )
    return lines


def markdown(report):
    engineering = report["suite"] in ENGINEERING_SUITES
    adaptive = report["suite"] == ADAPTIVE_SUITE
    coverage = report["suite"] == COVERAGE_SUITE
    replay = report["suite"] == REPOSITORY_SUITE or engineering
    scripted = report["source"] == "scripted"
    subject = "historical repository excerpts" if replay else "restricted synthetic projects"
    if engineering:
        subject = "pinned repository excerpts with historical and reconstructed starting states"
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
        "# Engineering tasks · " + " / ".join(report.get("arms", "FIJK"))
        if engineering
        else "# Paired recovery study",
        "",
        "> " + warning,
        "",
        (
            "F uses multi-scenario independent checks. L always maps requirements and adds "
            "targeted challenges after those checks pass. Adaptive chooses a verification "
            "level using the Balanced preference. Strong uses the same adaptive policy and "
            "runs every step on the strong model, including planning and verification."
            if adaptive
            else "F uses adaptive independent checks. K adds recovery and an independent "
            "challenge. L directs that challenge to requirement gaps. M may reuse low-risk "
            "evidence."
            if coverage
            else "F uses adaptive independent checks. I adds stall detection, diagnosis, "
            "replanning and approved restores. J and K add a pre-delivery challenge to F and I "
            "respectively."
            if engineering
            else "F uses multi-scenario checks with one optional expansion. "
            "G detects stalled repairs. H adds an independent diagnosis. "
            "I adds replanning and checkpoint restoration."
        ),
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
            + (
                "F has no stall detector."
                if coverage or adaptive
                else "F and J have no stall detector."
                if engineering
                else "F has no stall detector, so its zero does not establish progress."
            ),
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
    if engineering:
        lines.extend(
            [
                "",
                "## Independent challenges and task provenance",
                "",
                "Counts use matched trials. Caught means at least one failed challenge assertion. "
                "Recovered requires both a subsequent delivery and all external checks passing. "
                "Withheld passes are externally correct projects without a completion claim.",
                "",
                "| Arm | Challenged | Caught | Recovered | Withheld passes | "
                "Historical deliveries | Reconstructed deliveries |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for a, s in report["groups"].items():
            cohorts = []
            for cohort in ("history", "reconstruction"):
                g = report["cohorts"][cohort]["groups"].get(a)
                cohorts.append(_ratio(g["effective_deliveries"], g["trials"]) if g else "N/A")
            lines.append(
                f"| {a} | {s.get('challenged', '—')} | {s.get('counterexamples', '—')} | "
                f"{s.get('recovered_after_challenge', '—')} | {s['withheld_passes']} | "
                f"{cohorts[0]} | {cohorts[1]} |"
            )
    if coverage:
        lines.extend(calibration_lines(report))
    if adaptive:
        lines.extend(_adaptive_lines(report))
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
            + (" / " + row["level"] if "level" in row else "")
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
    if plan["suite"] == ADAPTIVE_SUITE:
        from run_adaptive_study import CATALOG

        write_report(folder, catalog=CATALOG)
    elif plan["suite"] in ENGINEERING_SUITES:
        from run_engineering_study import CATALOG, LEGACY

        write_report(folder, catalog=LEGACY if plan["suite"] == ENGINEERING_SUITE else CATALOG)
    elif plan["suite"] == REPOSITORY_SUITE:
        from run_repo_recovery import CATALOG

        write_report(folder, catalog=CATALOG)
    else:
        write_report(folder)
