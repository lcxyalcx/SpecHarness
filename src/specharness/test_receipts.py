"""Collect per-test evidence in the project's own Python, including in frozen builds."""

import json

# Run outside the project so no helper files are left in the checkout. Pytest's
# report hook retains the original path, class and parameter IDs lost in JUnit XML.
_RUNNER = """\
import json
import os
import sys
from pathlib import Path

receipt = Path(__file__).with_suffix(".json")
sys.path[0] = os.getcwd()
runner = sys.argv.pop(1)
cases = {}
severity = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}


def record(name, status, detail=""):
    # A teardown error or failing subtest takes precedence over a passing call.
    if name not in cases or severity[status] > severity[cases[name]["status"]]:
        cases[name] = {"test": name, "status": status, "detail": str(detail).strip()[-500:]}


if runner == "pytest":
    import pytest

    class Results:
        def pytest_runtest_logreport(self, report):
            if report.failed:
                status = "failed" if report.when == "call" else "error"
                crash = getattr(report.longrepr, "reprcrash", None)
                record(report.nodeid, status, getattr(crash, "message", report.longrepr))
            elif report.skipped or hasattr(report, "wasxfail"):
                record(report.nodeid, "skipped")
            elif report.when == "call" and report.passed:
                record(report.nodeid, "passed")

        def pytest_collectreport(self, report):
            if report.failed and report.nodeid:
                record(report.nodeid, "error", report.longrepr)

    code = int(pytest.main(sys.argv[1:], plugins=[Results()]))
else:
    import unittest

    class Results(unittest.TextTestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            record(test.id(), "passed")

    result = unittest.main(module=None, exit=False,
                           testRunner=unittest.TextTestRunner(resultclass=Results)).result
    for status, items in (("failed", result.failures), ("error", result.errors),
                          ("skipped", result.skipped), ("skipped", result.expectedFailures)):
        for test, detail in items:
            parent = getattr(test, "test_case", test)
            # Keep the exception and multiline diff, without the preceding traceback.
            lines = detail.rstrip().splitlines()
            start = next(
                (i for i, line in enumerate(lines)
                 if line and not line[0].isspace() and not line.startswith("Traceback")), -1
            )
            message = "\\n".join(lines[start:]) if status != "skipped" else ""
            record(parent.id(), status, message)
    for test in result.unexpectedSuccesses:
        record(test.id(), "failed", "Unexpected success")
    code = int(not result.wasSuccessful())

receipt.write_text(json.dumps(list(cases.values())), encoding="utf-8")
raise SystemExit(code)
"""


def case_command(command, directory):
    script = directory / "run_tests.py"
    script.write_text(_RUNNER, encoding="utf-8")
    return [command[0], str(script), *command[2:]], script.with_suffix(".json")


def read_cases(path):
    """Missing or partial runner output cannot establish a pass, even on exit zero."""
    try:
        cases = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(cases, list):
        return None
    for item in cases:
        if (
            not isinstance(item, dict)
            or set(item) != {"test", "status", "detail"}
            or not isinstance(item["test"], str)
            or not item["test"].strip()
            or item["status"] not in ("passed", "failed", "skipped", "error")
            or not isinstance(item["detail"], str)
            or len(item["detail"]) > 500
        ):
            return None
    return cases
