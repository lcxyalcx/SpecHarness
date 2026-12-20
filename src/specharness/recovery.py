"""Select a repair policy using structured receipts, never diagnostic prose."""

COVERAGE_POLICIES = ("L", "M")
POLICIES = ("F", "G", "H", "I", "J", "K", *COVERAGE_POLICIES, "adaptive")
CHALLENGE_POLICIES = ("J", "K", *COVERAGE_POLICIES)
REPLAN_POLICIES = ("I", "K", *COVERAGE_POLICIES, "adaptive")


def recovery_decision(state, diagnostics, attempt):
    problems = {entry["problem"] for entry in diagnostics["outstanding"]}
    bad = {"failed", "error", "skipped"}
    previous, current = set(), set()
    regression = False
    for item in state["items"]:
        # One requirement may include both a fix and behavior to preserve.
        # Compare each independent method against its own pre-edit receipt.
        protected = {
            row["test"]
            for row in item.get("scenarios", [])
            if row["kind"] == "regression" or row["before"] == "passed"
        }
        for event in item["evidence"]:
            if event["status"] not in bad or event["attempt"] < 0:
                continue
            key = (event["runner"], event["test"], event["status"])
            if event["attempt"] == attempt - 1:
                current.add(key)
                if event.get("independent") and (
                    item.get("kind") == "regression"
                    or event["test"].rsplit(".", 1)[-1] in protected
                ):
                    regression = True
            elif event["attempt"] == attempt - 2:
                previous.add(key)
    statuses = {status for _, _, status in current} | problems
    if previous & current:
        reason = "repeated"
    elif "error" in statuses:
        reason = "runtime"
    elif "skipped" in statuses or diagnostics["suite"] == "no_pass":
        reason = "skipped"
    elif "missing" in problems or diagnostics["suite"] in ("unverified", "empty"):
        reason = "missing"
    elif regression or diagnostics["suite"] != "passed":
        reason = "regression"
    else:
        reason = "assertion"
    # A single independent failure with green project tests can use ordinary
    # step routing. Reserve the stronger model for regressions and the last try.
    escalate = (
        attempt > 1
        or reason != "assertion"
        or len(current) > 1
        or len(diagnostics["outstanding"]) > 1
    )
    return {"attempt": attempt, "reason": reason, "route": "strong" if escalate else "auto"}
