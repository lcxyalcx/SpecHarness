"""Matched F/K/L/M trials on 50 engineering tasks. Use --legacy for the 30-task F/I/J/K study."""

import argparse
import json
from dataclasses import replace
from difflib import SequenceMatcher
from functools import partial

import engineering_obligations
import engineering_transfer
import run_recovery_study as runner
from delivery_cases import assertion
from engineering_tools import CASES as TOOLS
from engineering_workbench import CASES as WORKBENCH
from recovery_live import HistoricalLive
from report_recovery_study import COVERAGE_SUITE, ENGINEERING_SUITE, Catalog, _validate
from run_delivery_ablation import DELIVERED, _tool
from run_repo_recovery import _approve, _provider
from scripted_recovery import _checks

from specharness.acceptance_plan import MAX_TEXT

_ORIGINAL = WORKBENCH | TOOLS
_TRANSFER = engineering_transfer.CASES
CASES = _ORIGINAL | _TRANSFER
# Keep v1 byte-for-byte reproducible. Four of the original external panels
# checked preservation only. Require the v2 judge to detect the initial bug too.
_TRIGGERS = {
    "tools-cache-provenance": (
        "Qwen3.5-397B-A17B|openai_usage|measured|?",
        "sglang_prefix_cache:measured:0",
    ),
    "transfer-progress": ('[{"z":"passed"},{"z":"error"}]', "regressed"),
    "transfer-outcome": ("[5,0,null,false]", "empty"),
    "transfer-receipt": ('[{"test":"  ","status":"passed","detail":""}]', "invalid"),
}
for _cid, _trigger in _TRIGGERS.items():
    _case = CASES[_cid]
    CASES[_cid] = replace(_case, hidden=(*_case.hidden, _trigger))
_SYMBOLS = {(c.path, c.symbol) for c in _TRANSFER.values()}


def plan(case):
    """Look up a frozen rehearsal by public source identity, never by an outcome."""
    source = (
        engineering_transfer if (case.path, case.symbol) in _SYMBOLS else engineering_obligations
    )
    checks, preserved, *gaps = source.MAPS[case.symbol]
    return [
        (checks, "low", [1, 2], None if gaps else case.probe),
        (preserved, "low", [3], None),
        *(
            (gap, "high", [], case.probe) if isinstance(gap, str) else (gap[0], "high", [], gap[1])
            for gap in gaps
        ),
    ]


LEGACY = Catalog(_ORIGINAL, {k: c.hidden for k, c in _ORIGINAL.items()}, ENGINEERING_SUITE)
CATALOG = Catalog(
    CASES,
    {k: c.hidden for k, c in CASES.items()},
    COVERAGE_SUITE,
    transfer=frozenset(_TRANSFER),
    scripts={k: plan(c) for k, c in CASES.items()},
)


def _targeted(behaviors, targets):
    # The workbench selects the targets. The provider cannot silently substitute
    # a more convenient behavior or read the arm, implementation or judge.
    choices = {f"B{i}": entry for i, entry in enumerate(behaviors, 1)}
    tests = []
    for target in targets:
        key = target["behavior"]
        text, _, _, probe = choices[key]
        if not probe or target["text"] != text or target["id"] != "AC1":
            raise ValueError("Unexpected scripted coverage target")
        tests.append(dict(id="AC1", behavior=key, source=assertion(probe), rationale=text))
    return tests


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
    elif name == "requirement_coverage":
        behaviors = [
            dict(id="AC1", text=text, risk=risk, examples=examples)
            for text, risk, examples, _ in plan(case)
        ]
        data = {"behaviors": behaviors, "question": ""}
    elif name == "delivery_challenge":
        payload = json.loads(next(m["content"] for m in request["messages"] if m["role"] == "user"))
        if "targets" in payload:
            tests = _targeted(plan(case), payload["targets"])
        else:
            tests = [{"id": "AC1", "source": assertion(case.probe), "rationale": case.hint}]
        data = {"tests": tests, "question": ""}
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


def trial(cid, arm, number=1, live=None, *, catalog=CATALOG):
    options = (
        {}
        if live
        else {
            "provider": _provider(replace(catalog.cases[cid], hidden=()), _message),
            "approval_policy": _approve,
        }
    )
    row = runner.trial(cid, arm, number, live, catalog=catalog, **options)
    if row is not None and not live:
        # A malformed scripted reply or stale receipt must stop a rehearsal
        # immediately, not surface as a legitimate failure after all 200 trials.
        _validate(row, runner.manifest([cid], catalog.arms, number, catalog=catalog), catalog)
    return row


def main(argv=None):
    switch = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    switch.add_argument("--legacy", action="store_true")
    selection, remaining = switch.parse_known_args(argv)
    catalog = LEGACY if selection.legacy else CATALOG
    return runner.main(
        remaining,
        catalog=catalog,
        trial_fn=partial(trial, catalog=catalog),
        live_cls=HistoricalLive,
        description=__doc__,
    )


if __name__ == "__main__":
    raise SystemExit(main())
