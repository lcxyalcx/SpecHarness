"""Select a repair policy using structured receipts, never diagnostic prose."""


def recovery_decision(state, diagnostics, attempt):
    problems = {entry["problem"] for entry in diagnostics["outstanding"]}
    bad = {"failed", "error", "skipped"}
    previous, current = set(), set()
    for item in state["items"]:
        for event in item["evidence"]:
            if event["status"] not in bad or event["attempt"] < 0:
                continue
            key = (event["runner"], event["test"], event["status"])
            if event["attempt"] == attempt - 1:
                current.add(key)
            elif event["attempt"] == attempt - 2:
                previous.add(key)
    if previous & current:
        reason = "repeated"
    elif "error" in problems or any(status == "error" for _, _, status in current):
        reason = "runtime"
    elif "skipped" in problems or diagnostics["suite"] == "no_pass":
        reason = "skipped"
    elif "missing" in problems or diagnostics["suite"] in ("unverified", "empty"):
        reason = "missing"
    elif diagnostics["suite"] != "passed":
        reason = "regression"
    else:
        reason = "assertion"
    # A single independent failure with green project tests can use ordinary
    # step routing. Reserve the stronger model for regressions and the last try.
    escalate = attempt > 1 or reason != "assertion" or len(diagnostics["outstanding"]) > 1
    return {"attempt": attempt, "reason": reason, "route": "strong" if escalate else "auto"}
