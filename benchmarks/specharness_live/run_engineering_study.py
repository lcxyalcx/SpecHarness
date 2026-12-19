"""Matched F/I/J/K trials on pinned SpecHarness and SpecAgent engineering tasks."""

import json
from difflib import SequenceMatcher

import run_recovery_study as runner
from delivery_cases import assertion
from engineering_tools import CASES as TOOLS
from engineering_workbench import CASES as WORKBENCH
from recovery_live import HistoricalLive
from report_recovery_study import ENGINEERING_SUITE, Catalog
from run_delivery_ablation import DELIVERED, _tool
from run_repo_recovery import _approve, _provider
from scripted_recovery import _checks

from specharness.acceptance_plan import MAX_TEXT

CASES = WORKBENCH | TOOLS
CATALOG = Catalog(CASES, {key: case.hidden for key, case in CASES.items()}, ENGINEERING_SUITE)


def _local_fix(case):
    # Frozen rehearsal rule. A one-line change can be applied from a failing receipt
    # alone. Larger edits require a diagnostic hint. No policy or judge input.
    delta = SequenceMatcher(None, case.proposal.splitlines(), case.reference.splitlines())
    return sum(max(b - a, d - c) for tag, a, b, c, d in delta.get_opcodes() if tag != "equal") <= 1


def _message(case, request):
    name = request.get("response_format", {}).get("json_schema", {}).get("name")
    if name == "acceptance_plan":
        # Only the planner summary is bounded. The original prompt retains every rule.
        text = case.requirement
        if len(text) > MAX_TEXT:
            text = text.partition(". ")[0] + "."
        data = {"criteria": [text]}
    elif name == "independent_tests":
        data = {"tests": _checks(case, request)}
    elif name == "delivery_challenge":
        data = {
            "tests": [{"id": "AC1", "source": assertion(case.probe), "rationale": case.hint}],
            "question": "",
        }
    elif name == "recovery_diagnosis":
        data = dict(
            cause="The proposed edit implements only part of the contract.",
            suggestion=case.hint,
            evidence="The same requirement still fails an independent check.",
        )
    elif name == "recovery_plan":
        data = dict(approach="Revise the target function.", steps=[case.hint])
    elif name:
        data = {"repairs": []}
    else:
        messages = request["messages"]
        prompt = next(m["content"] for m in reversed(messages) if m["role"] == "user")
        diagnostics = json.loads(prompt.splitlines()[-1])["diagnostics"]
        results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        if any(not result.get("ok") for result in results):
            raise ValueError("Engineering fixture tool action failed")
        if not results:
            return _tool("read_file", path=case.editable)
        current = results[0]["output"].replace("\r\n", "\n")
        target = case.proposal
        if diagnostics and (
            _local_fix(case) or diagnostics.get("diagnosis", {}).get("suggestion") == case.hint
        ):
            target = case.reference
        if len(results) == 1 and target != current:
            return _tool("edit", path=case.editable, oldString=current, newString=target)
        return {"role": "assistant", "content": DELIVERED}
    return {"role": "assistant", "content": json.dumps(data)}


def trial(cid, arm, number=1, live=None):
    options = (
        {}
        if live
        else {
            "provider": _provider(CASES[cid], _message),
            "approval_policy": _approve,
        }
    )
    return runner.trial(cid, arm, number, live, catalog=CATALOG, **options)


if __name__ == "__main__":
    raise SystemExit(
        runner.main(catalog=CATALOG, trial_fn=trial, live_cls=HistoricalLive, description=__doc__)
    )
