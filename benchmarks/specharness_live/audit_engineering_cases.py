"""Check the engineering corpus independently of model replies and policy outcomes.

The default audit needs only the checkout. Pass --git to additionally compare the
named functions against local Git objects, including the original PR #7 and #9
branches (d71b149, 5360c57, a91f0b7 and 1f5c962). The audit never fetches missing history.

The provenance claim covers the target function, not an entire checkout. Imports,
adapters, stubs for external resources and helper code provide a fixed test context.
CodingStudy.record_progress is lifted out of its class. The comparison normalizes
line endings and common indentation, retaining comments and decorators. Reconstructed
starting versions and scripted proposals do not claim historical provenance.
"""

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from textwrap import dedent

from coverage_live import check_test, child_environment
from delivery_cases import assertion
from run_engineering_study import CASES, plan

ROOT = Path(__file__).resolve().parents[2]


def _symbol(source, name):
    node = ast.parse(source)
    for part in name.split("."):
        (node,) = [child for child in node.body if getattr(child, "name", None) == part]
    if not isinstance(node, ast.FunctionDef):
        raise ValueError(f"Expected a function for {name}")
    start = (node.decorator_list or [node])[0].lineno
    return dedent("\n".join(source.splitlines()[start - 1 : node.end_lineno]))


def _compare(revision, case, excerpt):
    result = subprocess.run(
        ["git", "show", f"{revision}:{case.path}"],
        cwd=ROOT,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        capture_output=True,
        encoding="utf-8",
    )
    if result.returncode:
        raise ValueError(f"Missing local Git source {revision}:{case.path}")
    if _symbol(result.stdout, case.symbol) != excerpt:
        raise ValueError(f"Source mismatch at {revision}:{case.path} {case.symbol}")


def _replay(case, source, examples):
    # No model, tools, checkout imports or persistent project files. Let exceptions
    # fail the audit instead of accepting a crashed starting version as a reproducer.
    with tempfile.TemporaryDirectory() as folder:
        for name, body in {**case.files, case.editable: source}.items():
            path = Path(folder) / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(body, encoding="utf-8", newline="\n")
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-X",
                "utf8",
                "-c",
                "import json,sys\n"
                "sys.path.insert(0, '.')\n"
                "from subject import apply\n"
                "print(json.dumps([apply(x) for x in json.load(sys.stdin)]))",
            ],
            input=json.dumps([x for x, _ in examples]),
            cwd=folder,
            env=child_environment(),
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )
        if result.returncode:
            raise ValueError(f"{case.symbol} crashed during replay\n{result.stderr[-600:]}")
        return json.loads(result.stdout)


def _additional_probes(case):
    """K and L/M can use the same probe, but never reuse a hidden or initial input."""
    rows = plan(case)
    if {i for _, _, indices, _ in rows for i in indices} != {1, 2, 3}:
        raise ValueError(f"Incomplete example map for {case.symbol}")
    targets = [row for row in rows if not row[2]] or [max(rows, key=lambda row: row[1] == "high")]
    probes = [row[3] for row in targets]
    if len(probes) > 3 or None in probes or len(set(probes)) != len(probes):
        raise ValueError(f"Invalid targeted probes for {case.symbol}")
    for probe in probes:
        check_test(assertion(probe))
    return [probe for probe in probes if probe != case.probe]


def audit_case(case, *, git=False):
    vectors = [case.smoke, *case.checks, case.probe, *_additional_probes(case), *case.hidden]
    if len(case.checks) != 2 or len(case.hidden) < 2:
        raise ValueError("Missing coverage")
    if len({x for x, _ in vectors}) != len(vectors):
        raise ValueError("Duplicate input across public, probe or hidden examples")
    # Only the study progress adapter uses a dedented standalone method.
    symbol = "record_progress" if case.symbol == "CodingStudy.record_progress" else case.symbol
    for revision, source in [(case.revision, case.reference), (case.origin, case.initial)]:
        if revision == "reconstruction" and source == case.initial:
            continue
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError(f"Expected a full commit ID for {case.symbol}")
        excerpt = _symbol(source, symbol)
        if git:
            _compare(revision, case, excerpt)
    smoke, first, *hidden = _replay(case, case.initial, [*vectors[:2], *case.hidden])
    if smoke != case.smoke[1] or first == case.checks[0][1]:
        raise ValueError(f"{case.symbol} needs a passing smoke test and failing first check")
    if hidden == [expected for _, expected in case.hidden]:
        raise ValueError(f"{case.symbol} hidden checks do not detect the initial bug")
    if _replay(case, case.reference, vectors) != [expected for _, expected in vectors]:
        raise ValueError(f"{case.symbol} reference failed")
    return len(vectors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="Verify locally pinned source objects")
    args = parser.parse_args()
    total = sum(audit_case(case, git=args.git) for case in CASES.values())
    historical = sum(case.origin != "reconstruction" for case in CASES.values())
    hidden = sum(len(case.hidden) for case in CASES.values())
    print(f"Verified {len(CASES)} reproductions and {total} reference results ({hidden} hidden).")
    if args.git:
        print(f"Matched {len(CASES)} reference functions and {historical} historical bases.")


if __name__ == "__main__":
    main()
