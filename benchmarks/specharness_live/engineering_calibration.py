"""Audit coverage decisions and calibrate on original tasks before checking transfer tasks."""

from collections import Counter, defaultdict

from report_delivery_ablation import _count, _passed, _ratio


def coverage_receipt(state):
    """Keep structural evidence, not model-written text, code, prompts or expected values."""
    coverage = state["requirement_coverage"]
    keys = ("behavior", "id", "risk", "examples", "status", "targeted")
    return {
        "decision": coverage["decision"],
        "reason": coverage["reason"],
        "inputs": coverage["inputs"],
        "behaviors": [{k: b[k] for k in keys} for b in coverage["behaviors"]],
        "probes": [case["behavior"] for case in state["challenge"]["cases"]],
    }


def validate_coverage(row, *, script=None):
    coverage = row.get("coverage")
    if not coverage:
        raise ValueError("Missing requirement coverage receipt")
    decision, reason = coverage["decision"], coverage["reason"]
    behaviors, inputs, probes = coverage["behaviors"], coverage["inputs"], coverage["probes"]
    if (
        decision not in {"challenge", "reuse", "pending", "clarify"}
        or len(behaviors) > 24
        or len(probes) != len(row["probe_runs"])
        or decision in {"challenge", "reuse"}
        and not behaviors
        or decision in {"pending", "clarify"}
        and (row["declared"] or probes)
        or decision != "reuse"
        and row["challenge_reason"] == "covered"
    ):
        raise ValueError("Invalid coverage decision")
    links = defaultdict(set)
    targets = []
    for number, behavior in enumerate(behaviors, 1):
        refs = behavior["examples"]
        if (
            behavior["behavior"] != f"B{number}"
            or behavior["risk"] not in {"low", "high"}
            or behavior["status"] not in {"passed", "failed", "unverified", "pending"}
            or type(behavior["targeted"]) is not bool
            or len(refs) > 24
            or len(refs) != len(set(refs))
            # An adaptive baseline can add up to eight tests after the initial 24.
            or any(not 1 <= _count(i) <= 32 for i in refs)
            or row["declared"]
            and behavior["status"] != "passed"
        ):
            raise ValueError("Invalid requirement evidence")
        links[behavior["id"]].update(refs)
        if behavior["targeted"]:
            targets.append(behavior["behavior"])
    if links.keys() != inputs.keys() or any(
        not refs or len(refs) != max(refs) for refs in links.values()
    ):
        raise ValueError("Missing original evidence")
    # In a rehearsal the behavior map is part of the hashed fixture. A plausible
    # but different map can hide a gap and manufacture an apparent saving.
    if script is not None and decision != "pending":
        expected = [("AC1", risk, examples) for _, risk, examples, _ in script]
        actual = [(b["id"], b["risk"], b["examples"]) for b in behaviors]
        if expected != actual or inputs != {"AC1": 3}:
            raise ValueError("Coverage does not match the frozen script")
    for count in inputs.values():
        _count(count)
    gaps = [b["behavior"] for b in behaviors if not b["examples"]]
    high = [b["behavior"] for b in behaviors if b["risk"] == "high"]
    if decision == "reuse":
        if (
            row["arm"] != "M"
            or reason != "covered"
            or gaps
            or high
            or targets
            or probes
            or row["repairs"]
            or row["actions"].get("challenge")
            or any(inputs[k] < 2 or len(indices) < 2 for k, indices in links.items())
            or row["declared"]
            and (row["challenge_status"] != "skipped" or row["challenge_reason"] != "covered")
        ):
            raise ValueError("Unsafe evidence reuse")
    if decision == "challenge":
        if (
            targets != (gaps or high[:1] or ["B1"])
            or len(targets) > 3
            or probes
            and sorted(probes) != sorted(targets)
            or reason not in {"gap", "high_risk", "sparse", "repairs", "fixed"}
            or bool(gaps) != (reason == "gap")
            or bool(high and not gaps) != (reason == "high_risk")
            or reason == "fixed"
            and row["arm"] not in ("L", "adaptive", "strong")
            or reason == "repairs"
            and not row["repairs"]
        ):
            raise ValueError("Challenge not bound to the coverage targets")


def coverage_metrics(rows):
    plans = [r["coverage"] for r in rows]
    behaviors = [b for plan in plans for b in plan["behaviors"]]
    gaps = [b for b in behaviors if not b["examples"]]
    reused = [r for r in rows if r["coverage"]["decision"] == "reuse" and r["declared"]]
    return {
        "mapped": sum(bool(p["behaviors"]) for p in plans),
        "behaviors": len(behaviors),
        "gaps": len(gaps),
        "passed_gaps": sum(b["status"] == "passed" for b in gaps),
        "reused": len(reused),
        "false_reuse": sum(not _passed(r) for r in reused),
        "decisions": dict(Counter(p["decision"] for p in plans)),
        "reasons": dict(Counter(p["reason"] for p in plans)),
    }


def _change(base, value):
    return value / base - 1 if base and value is not None else None


def _compare(cohort, aligned, arm):
    baseline, candidate = cohort["groups"]["K"], cohort["groups"][arm]
    tasks = set(cohort["tasks"])
    pairs = [(k, c) for k, c in zip(aligned["K"], aligned[arm], strict=True) if k["case"] in tasks]

    def delivered(row):
        return row["declared"] and _passed(row)

    gains = sum(not delivered(k) and delivered(c) for k, c in pairs)
    losses = sum(delivered(k) and not delivered(c) for k, c in pairs)
    return {
        "gained": gains,
        "lost": losses,
        "quality_guard": bool(
            not losses
            and candidate["effective_deliveries"]
            and candidate["true_successes"] >= baseline["true_successes"]
            and candidate["false_completions"] <= baseline["false_completions"]
            and candidate["withheld_passes"] <= baseline["withheld_passes"]
        ),
        "change": {
            key: _change(baseline[key], candidate[key])
            for key in (
                "cost_per_effective_delivery_usd",
                "p95_elapsed_s",
                "action_count",
                "challenged",
            )
        },
    }


def _select(original, comparisons):
    # Never use the transfer cohort for selection or as a tie breaker.
    def key(arm):
        group = original[arm]
        return (
            -group["effective_deliveries"],
            group["false_completions"],
            group["cost_per_effective_delivery_usd"],
            group["action_count"],
            group["challenged"],
            arm,
        )

    passing = [arm for arm, result in comparisons.items() if result["quality_guard"]]
    return min(passing, key=key, default=None)


def calibrate(cohorts, aligned, *, source, full):
    """Descriptive advice only. No policy mutation or selection on the new 20 tasks."""
    result = {"candidate": None, "versus_k": {}, "advice": "insufficient_pairs"}
    if "K" not in aligned:
        return result
    for split in ("original", "transfer"):
        cohort = cohorts[split]
        if not cohort["groups"]:
            continue
        scores = {arm: _compare(cohort, aligned, arm) for arm in "KLM" if arm in aligned}
        result["versus_k"][split] = scores
        if split == "original" and set(scores) == set("KLM"):
            result["candidate"] = _select(cohort["groups"], scores)
    choice = result["candidate"]
    if source == "scripted":
        result["advice"] = "offline_rehearsal"
    elif not full or set(aligned) != set("FKLM"):
        result["advice"] = "pilot_only"
    elif not choice or choice == "K":
        result["advice"] = "no_upgrade"
    elif not result["versus_k"]["transfer"][choice]["quality_guard"]:
        result["advice"] = "transfer_regression"
    else:
        result["advice"] = "review_candidate"
    return result


def _delta(value):
    return "N/A" if value is None else f"{value:+.1%}"


def calibration_lines(report):
    calibration = report["calibration"]
    lines = [
        "",
        "## Requirement evidence",
        "",
        "A gap has no original example. Passing a gap requires a current challenge receipt. "
        "False reuse counts externally incorrect claims after M skipped a challenge.",
        "",
        "| Arm | Mapped tasks | Behaviors | Passed gaps / gaps | Reuses | False reuse |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm, stats in report["groups"].items():
        if data := stats.get("coverage"):
            lines.append(
                f"| {arm} | {data['mapped']} | {data['behaviors']} | "
                f"{_ratio(data['passed_gaps'], data['gaps'])} | "
                f"{data['reused']} | {data['false_reuse']} |"
            )
    lines.extend(
        [
            "",
            "## Paired calibration",
            "",
            "Use original tasks only. Preserve every K delivery, maintain external pass counts, "
            "avoid more false claims or withheld passes and deliver at least once. Rank by more "
            "deliveries, fewer false claims, lower USD per delivery, fewer approvals, fewer "
            "challenges, then arm name. Transfer tasks only check the frozen choice.",
            "",
            f"Original candidate **{calibration['candidate'] or 'N/A'}**. "
            f"Advisory status **{calibration['advice']}**. No defaults change automatically.",
            "",
            "Changes below are relative to K within each cohort. Approvals count all actions. "
            "Challenges count tasks with a designed probe, including reruns only once.",
            "",
            "| Cohort | Arm | Delivery | False claims | Gained / lost | Quality guard | "
            "Δ USD/delivery | Δ P95 | Δ approvals | Δ challenges |",
            "|---|---|---:|---:|---:|---|---:|---:|---:|---:|",
        ]
    )
    for name in ("original", "transfer"):
        comparisons = calibration["versus_k"].get(name, {})
        for arm, stats in report["cohorts"][name]["groups"].items():
            record = comparisons.get(arm)
            tail = "— | — | — | — | — | —"
            if record:
                guard = "pass" if record["quality_guard"] else "fail"
                delta = " | ".join(_delta(value) for value in record["change"].values())
                tail = f"{record['gained']} / {record['lost']} | {guard} | {delta}"
            lines.append(
                f"| {name} | {arm} | {_ratio(stats['effective_deliveries'], stats['trials'])} "
                f"| {_ratio(stats['false_completions'], stats['declared'])} | {tail} |"
            )
    return lines
