"""Rebuild coverage study reports from complete within-task, within-round pairs."""

import argparse
import hashlib
import json
import math
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from coverage_cases import ARMS, CASES, COUNTER, EXTRA, HIDDEN
from report_delivery_ablation import PRICES, _count, _measure, _ratio, _summary


def schedule(cases, arms, rounds):
    if (
        not cases
        or len(cases) != len(set(cases))
        or set(cases) - CASES.keys()
        or len(arms) < 2
        or len(arms) != len(set(arms))
        or set(arms) - ARMS.keys()
        or type(rounds) is not int
        or not 1 <= rounds <= 5
    ):
        raise ValueError("Choose distinct cases and at least two distinct arms")
    for number in range(1, rounds + 1):
        for index, cid in enumerate(cases):
            k = (number + index - 1) % len(arms)
            for arm in arms[k:] + arms[:k]:
                yield [number, cid, arm]


def fingerprint(cid):
    fixture = [asdict(CASES[cid]), EXTRA[cid], COUNTER.get(cid), HIDDEN[cid]]
    return hashlib.sha256(json.dumps(fixture, sort_keys=True).encode()).hexdigest()


def manifest(cases, arms, rounds, live):
    order = list(schedule(cases, arms, rounds))
    return {
        "suite": "coverage-study-v1",
        "source": "live" if live else "scripted",
        "arms": arms,
        "cases": cases,
        "rounds": rounds,
        "schedule": order,
        "fixture_sha256": {cid: fingerprint(cid) for cid in cases},
        "policy": "builtin / local / selective / sampling 0 / per-action approval",
        "usd_per_million": live.prices if live else PRICES,
        "usage": "provider receipts"
        if live
        else "ceil(compact JSON bytes / 4) per input and output",
        "live_options": live.options if live else None,
        "stop_reason": None,
    }


def _read(folder, name):
    for line in (folder / name).read_text(encoding="utf-8").splitlines():
        yield json.loads(line)


def _key(row):
    return _count(row["round"]), row["case"], row["arm"]


def _amount(prices, call):
    p = prices[call["role"]]
    return (
        sum(Decimal(str(p[k])) * _count(call[f"{k}_tokens"]) for k in ("input", "output")) / 10**6
    )


def _account(folder, plan, rows):
    """An interrupted trial may have billable calls even without a final chat result."""
    if plan["source"] == "scripted":
        return math.fsum(row["cost_usd"] for row in rows), 0
    settled = Decimal(0)
    pending = None
    receipts = {}
    limit = Decimal(plan["live_options"]["limit_usd"])
    if not limit.is_finite() or not 0 < limit <= 30:
        raise ValueError("Invalid study limit")
    for item in _read(folder, "ledger.jsonl"):
        key = _key(item)
        amount = Decimal(item["usd"])
        if (
            list(key) not in plan["schedule"]
            or item["source"] != "live"
            or not amount.is_finite()
            or amount < 0
        ):
            raise ValueError("Invalid ledger entry")
        if item["event"] == "reserved":
            if pending or settled + amount > limit:
                raise ValueError("Invalid reservation")
            pending = key, item["role"], amount
        elif (
            item["event"] == "settled"
            and pending
            and pending[:2] == (key, item["role"])
            and amount == _amount(plan["usd_per_million"], item)
            and (amount <= pending[2] or plan["stop_reason"] == "receipt_overrun")
        ):
            pending = None
            settled += amount
            receipts.setdefault(key, []).append(item)
        else:
            raise ValueError("Unmatched receipt")
    for row in rows:
        actual = receipts.pop(_key(row), [])
        for call, entry in zip(row["calls"], actual, strict=True):
            if any(call[k] != entry[k] for k in ("input_tokens", "output_tokens", "role")):
                raise ValueError("Receipt inconsistent with trial")
    if (pending or receipts) and not plan["stop_reason"]:
        raise ValueError("Unattributed receipts")
    return float(settled), float(pending[2]) if pending else 0


def _validate(row, plan):
    _, cid, arm = _key(row)
    actions, events = row["actions"], row["interventions"]
    _measure(row["elapsed_s"])
    _measure(row["judge_s"])
    if (
        row["source"] != plan["source"]
        or row["mode"] != ARMS[arm]
        or row["compare"] is not (arm != "C")
        or _count(row["hidden_run"]) != len(HIDDEN[cid])
        or _count(row["hidden_passed"]) > row["hidden_run"]
        or _count(row["repairs"]) > 2
        or _count(row["scenarios"]) > 32
        or type(row["strengthened"]) is not bool
        or row["strengthened"]
        and arm != "F"
        or row["phase"] not in ("complete", "incomplete", "stopped")
        or row["declared"] is not (row["phase"] == "complete")
        or row["declared"]
        and (row["suite"] != "passed" or not actions["independent"])
        or events["complete"] is not True
        or set(actions) != {"edit", "baseline", "independent", "suite"}
        or sum(map(_count, actions.values())) != _count(events["allowed"])
        or _count(events["denied"]) > 1
        or _count(events["interrupted"]) > 1
    ):
        raise ValueError("Invalid coverage result or approval counts")
    if plan["source"] == "scripted":
        case = CASES[cid]
        expected = len(case.criteria) + int(arm in "EF") + int(row["strengthened"])
        if (
            row["plan_source"] != "model"
            or row["scenarios"] != expected
            or actions["baseline"] != int(arm != "C") + int(row["strengthened"])
            or events["denied"] != int(case.approval == "deny")
            or events["interrupted"] != int(case.approval == "stop")
            or _count(row["candidate"]) != actions["edit"]
            or case.approval != "allow"
            and (row["declared"] or row["candidate"])
        ):
            raise ValueError("Unexpected scripted behavior")
    prices = plan["usd_per_million"]
    for call in row["calls"]:
        if not math.isclose(
            float(_amount(prices, call)), _measure(call["cost_usd"]), abs_tol=1e-12
        ):
            raise ValueError("Unexpected call charge")
    if not row["calls"] or not math.isclose(
        math.fsum(c["cost_usd"] for c in row["calls"]), _measure(row["cost_usd"]), abs_tol=1e-12
    ):
        raise ValueError("Unexpected trial charge")


def _metrics(rows):
    result = _summary(rows)
    delivered = result["effective_deliveries"]
    total = sum(result["interventions"].values())
    result.update(
        cost_per_effective_delivery_usd=result["cost_usd"] / delivered if delivered else None,
        actions_per_effective_delivery=total / delivered if delivered else None,
        actions={k: sum(r["actions"][k] for r in rows) for k in rows[0]["actions"]},
        action_count=total,
        strengthened=sum(r["strengthened"] for r in rows),
        blocked=sum(_count(r["blocked"]) for r in rows),
        scenarios=sum(r["scenarios"] for r in rows),
        calls=sum(len(r["calls"]) for r in rows),
    )
    return result


def summarize(folder):
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    arms, cases = plan["arms"], plan["cases"]
    order = list(schedule(cases, arms, plan["rounds"]))
    if (
        plan["suite"] != "coverage-study-v1"
        or order != plan["schedule"]
        or plan["fixture_sha256"] != {c: fingerprint(c) for c in cases}
        or plan["source"] not in ("scripted", "live")
        or plan["source"] == "scripted"
        and plan != manifest(cases, arms, plan["rounds"], None)
    ):
        raise ValueError("Study plan does not match fixtures")
    for role in ("weak", "strong"):
        for part in ("input", "output"):
            if not _measure(plan["usd_per_million"][role][part]):
                raise ValueError("Missing model prices")
    rows = list(_read(folder, "runs.jsonl"))
    if [list(_key(r)) for r in rows] != order[: len(rows)]:
        raise ValueError("Duplicate, missing or unplanned trial")
    if (len(rows) < len(order)) != bool(plan["stop_reason"]):
        raise ValueError("Study is incomplete or stop status inconsistent")
    index = {}
    for row in rows:
        _validate(row, plan)
        index[_key(row)] = row
    spent, unresolved = _account(folder, plan, rows)
    pairs = [(n, c) for n, c, a in order if a == arms[0] and all((n, c, b) in index for b in arms)]
    groups = {}
    for name, control in (("functional", False), ("controls", True)):
        selected = [(n, c) for n, c in pairs if (CASES[c].approval != "allow") == control]
        if selected:
            groups[name] = {a: _metrics([index[n, c, a] for n, c in selected]) for a in arms}
    outcomes = {}
    for n, c in pairs:
        outcomes[f"{c} r{n}"] = {
            a: {
                "declared": r["declared"],
                "hidden_pass": r["hidden_run"] == r["hidden_passed"],
                "repairs": r["repairs"],
                "strengthened": r["strengthened"],
            }
            for a in arms
            for r in [index[n, c, a]]
        }
    return {
        "source": plan["source"],
        "complete": len(rows) == len(order),
        "stop_reason": plan["stop_reason"],
        "expected": len(order),
        "recorded": len(rows),
        "paired_trials": len(pairs) * len(arms),
        "settled_usd": spent,
        "unresolved_upper_usd": unresolved,
        "groups": groups,
        "outcomes": outcomes,
    }


def markdown(report):
    simulated = report["source"] == "scripted"
    warning = (
        "**Scripted offline experiment.** Model choices, usage and prices are simulated. "
        "These tasks exercise workflow behavior and cannot predict live model performance."
        if simulated
        else "**Live study of restricted synthetic projects.** "
        "Dollar estimates use configured prices and upstream usage receipts."
    )
    lines = [
        "# Paired coverage study",
        "",
        "> " + warning,
        "",
        "Approvals are simulated. Times include the workbench and tests, excluding the external "
        "judge. Success requires all hidden checks. Delivery requires success and a completion "
        "claim. False claims use all claims as denominator. Costs include failures.",
        "",
        "C checks after editing. D also checks the original program. E adds scenarios. "
        "F can request one additional set of counterexamples.",
        "",
        f"Recorded {report['recorded']}/{report['expected']} trials. "
        f"Complete sets include {report['paired_trials']} trials. "
        f"All settled estimates total USD {report['settled_usd']:.6f}.",
        "",
    ]
    if not report["complete"]:
        lines.extend(
            [
                f"**Incomplete study ({report['stop_reason']}).** "
                f"Unresolved reservation USD {report['unresolved_upper_usd']:.6f}. "
                "Unpaired rows and interrupted calls are excluded from comparisons.",
                "",
            ]
        )
    for group, arms in report["groups"].items():
        lines.extend(
            [
                f"## {group.title()}",
                "",
                "| Arm | Success | Delivery | False claims | Withheld passes | "
                "Extra design | Repairs |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for a, s in arms.items():
            lines.append(
                f"| {a} | {_ratio(s['true_successes'], s['trials'])} | "
                f"{_ratio(s['effective_deliveries'], s['trials'])} | "
                f"{_ratio(s['false_completions'], s['declared'])} | {s['withheld_passes']} | "
                f"{s['strengthened']} | {s['repairs']} |"
            )
        lines.extend(
            [
                "",
                "| Arm | USD | USD/delivery | Mean s | Median s | Judge s | Actions | "
                "Actions/task | Edit / baseline / independent / suite | Deny / stop | Blocked |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for a, s in arms.items():
            cost = s["cost_per_effective_delivery_usd"]
            unit = f"{cost:.6f}" if cost is not None else "N/A"
            actions = " / ".join(
                str(s["actions"][k]) for k in ("edit", "baseline", "independent", "suite")
            )
            lines.append(
                f"| {a} | {s['cost_usd']:.6f} | {unit} | {s['mean_elapsed_s']:.3f} | "
                f"{s['median_elapsed_s']:.3f} | {s['mean_judge_s']:.3f} | {s['action_count']} | "
                f"{s['interventions_per_trial']:.2f} | {actions} | "
                f"{s['interventions']['denied']} / {s['interventions']['interrupted']} | "
                f"{s['blocked']} |"
            )
        lines.append("")
    if report["outcomes"]:
        arms = next(iter(report["outcomes"].values()))
        lines.extend(
            [
                "## Paired outcomes",
                "",
                "An asterisk marks extra design.",
                "",
                "| Task | " + " | ".join(arms) + " |",
                "|---|" + "---|" * len(arms),
            ]
        )
        for label, row in report["outcomes"].items():
            cells = [
                ("claim" if v["declared"] else "hold")
                + " / "
                + ("pass" if v["hidden_pass"] else "fail")
                + (" (*)" if v["strengthened"] else "")
                for v in row.values()
            ]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_report(folder):
    report = summarize(folder)
    (folder / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
    )
    (folder / "report.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    write_report(parser.parse_args().folder)
