"""Five independently authored public behavioral checks for the fixed v3 task statements."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

HEADER = '''"""Public acceptance checks. Run this file directly from the submitted checkout."""
import io
import json
import sys
import unittest
from pathlib import Path

# The trusted evaluator injects the submitted src directory. A displayed project copy can
# also be run directly as python -I -B tests/test_specharness_visible.py.
checkout_src = Path(__file__).resolve().parents[1] / "src"
if checkout_src.is_dir():
    sys.path.insert(0, str(checkout_src))
'''

BODIES = {
    "click-3152": """
import click
from click.testing import CliRunner


class PublicContract(unittest.TestCase):
    def invoke(self, command, args):
        result = CliRunner().invoke(command, args, standalone_mode=False)
        self.assertEqual(result.exit_code, 0, f"expected a successful command, got {result.exception!r}")
        return result.return_value

    def test_optional_number_distinguishes_absence_bare_and_value(self):
        @click.command()
        @click.option("--quota", is_flag=False, default=4, type=int, flag_value=17)
        def command(quota):
            return quota

        for args, expected in [([], 4), (["--quota"], 17), (["--quota", "23"], 23)]:
            with self.subTest(args=args):
                self.assertEqual(self.invoke(command, args), expected)

    def test_optional_string_distinguishes_absence_bare_and_value(self):
        @click.command()
        @click.option("--mode", is_flag=False, default="local", type=str, flag_value="auto")
        def command(mode):
            return mode

        for args, expected in [([], "local"), (["--mode"], "auto"), (["--mode", "remote"], "remote")]:
            with self.subTest(args=args):
                self.assertEqual(self.invoke(command, args), expected)

    def test_required_argument_and_boolean_flag_still_work(self):
        @click.command()
        @click.option("--count", required=True, type=int)
        @click.option("--quiet", is_flag=True)
        def command(count, quiet):
            return count, quiet

        self.assertEqual(self.invoke(command, ["--count", "9"]), (9, False))
        self.assertEqual(self.invoke(command, ["--quiet", "--count", "9"]), (9, True))
        self.assertNotEqual(CliRunner().invoke(command, ["--count"]).exit_code, 0)
""",
    "packaging-1246": """
from packaging.markers import Marker


class PublicContract(unittest.TestCase):
    def test_extra_literals_nested_on_either_side(self):
        marker = Marker("(extra == 'Build_DOCS' or 'NET.Tools' == extra) and python_version >= '3.8'")
        formatted = str(marker)
        self.assertIn('extra == "build-docs"', formatted)
        self.assertIn('"net-tools" == extra', formatted)
        again = Marker(formatted)
        for extra, expected in [("build-docs", True), ("Net.Tools", True), ("other", False)]:
            with self.subTest(extra=extra):
                env = {"extra": extra, "python_version": "3.11"}
                self.assertEqual(marker.evaluate(env), expected)
                self.assertEqual(again.evaluate(env), expected)

    def test_variable_names_are_preserved_without_quotes(self):
        self.assertEqual(str(Marker("os_name == extra")), "os_name == extra")
        self.assertEqual(str(Marker("extra != os_name")), "extra != os_name")

    def test_non_extra_literals_keep_spelling(self):
        marker = Marker("platform_system == 'My_Platform' and extra == 'Unit_TEST'")
        self.assertIn('"My_Platform"', str(marker))
        self.assertIn('"unit-test"', str(marker))
""",
    "packaging-1316": """
from packaging.markers import Marker


class PublicContract(unittest.TestCase):
    def test_round_trip_respects_nested_disjunction(self):
        gate = "python_version < '3.10'"
        alternatives = "sys_platform == 'linux' or sys_platform == 'darwin'"
        for depth in (2, 4):
            marker = Marker(gate + " and " + "(" * depth + alternatives + ")" * depth)
            round_trip = Marker(str(marker))
            for version, platform, expected in [
                ("3.8", "darwin", True), ("3.8", "win32", False),
                ("3.11", "darwin", False), ("3.11", "linux", False),
            ]:
                with self.subTest(depth=depth, version=version, platform=platform):
                    env = {"python_version": version, "sys_platform": platform}
                    self.assertEqual(marker.evaluate(env), expected)
                    self.assertEqual(round_trip.evaluate(env), expected, f"wrong grouping in {str(marker)!r}")

    def test_simple_marker_keeps_its_canonical_spelling(self):
        self.assertEqual(str(Marker("sys_platform!='win32'")), 'sys_platform != "win32"')
""",
    "click-3068": """
import click
from click.testing import CliRunner


class PublicContract(unittest.TestCase):
    def delegate(self, overrides):
        @click.command()
        @click.option("--name", type=str)
        @click.option("--port", type=int, default="18")
        @click.option("--tag", multiple=True)
        def target(name, port, tag):
            return name, port, tag

        @click.command()
        @click.pass_context
        def caller(ctx):
            return ctx.invoke(target, **overrides)

        result = CliRunner().invoke(caller, [], standalone_mode=False)
        self.assertEqual(result.exit_code, 0, f"expected callback result, got {result.exception!r}")
        return result.return_value

    def test_omitted_text_is_none(self):
        self.assertIsNone(self.delegate({})[0])

    def test_typed_default_and_empty_multiple(self):
        _, port, tags = self.delegate({})
        self.assertEqual((port, tags), (18, ()))
        self.assertIs(type(port), int)

    def test_explicit_invocation_values_take_precedence(self):
        self.assertEqual(self.delegate({"name": "operator", "port": 32, "tag": ("ci",)}),
                         ("operator", 32, ("ci",)))
""",
    "packaging-1332": """
from packaging.requirements import InvalidRequirement, Requirement


class PublicContract(unittest.TestCase):
    def test_invalid_arbitrary_equality_tail_has_requirement_error(self):
        with self.assertRaises(InvalidRequirement) as raised:
            Requirement("widget===blue,loose")
        self.assertIn("loose", str(raised.exception))

    def test_restoring_invalid_specifier_reports_restore_failure(self):
        blank = Requirement.__new__(Requirement)
        with self.assertRaises(TypeError) as raised:
            blank.__setstate__("widget===blue,loose")
        self.assertIn("restore", str(raised.exception).lower())

    def test_valid_requirement_and_restore(self):
        original = Requirement("widget[cli]>=2")
        self.assertEqual(original.extras, {"cli"})
        self.assertEqual(str(original.specifier), ">=2")
        restored = Requirement.__new__(Requirement)
        restored.__setstate__("widget[cli]>=2")
        self.assertEqual(restored, original)

    def test_pre_existing_parse_errors_keep_public_exception_type(self):
        with self.assertRaises(InvalidRequirement):
            Requirement("widget[")
""",
}

FOOTER = """
if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PublicContract)
    count = suite.countTestCases()
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    failures = result.failures + result.errors
    stats = {"run": result.testsRun, "passed": result.testsRun - len({t.id().split(" (")[0] for t, _ in failures}),
             "ok": result.wasSuccessful() and not result.skipped and count == result.testsRun and count > 0}
    print("PUBLIC_CHECKS_RESULT " + json.dumps(stats))
    if not stats["ok"]:
        explanations = [str(test) + ": " + trace.rstrip().splitlines()[-1] for test, trace in failures]
        raise AssertionError("Public checks failed: " + " | ".join(explanations or ["incomplete suite"]))
"""


def source(case_id):
    return HEADER + "\n" + dedent(BODIES[case_id]).strip() + "\n\n" + dedent(FOOTER).strip() + "\n"


def install(project, case_id):
    path = Path(project) / "tests" / "test_specharness_visible.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(source(case_id).encode("utf-8"))
    return path


def grade(project, case_id, checks, env):
    checks = Path(checks).resolve()
    checks.mkdir(parents=True, exist_ok=True)
    script = checks / "public_checks.py"
    content = source(case_id).encode("utf-8")
    script.write_bytes(content)
    runner = (
        "import runpy,sys; sys.path.insert(0,sys.argv[1]); "
        "runpy.run_path(sys.argv[2],run_name='__main__')"
    )
    run = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            runner,
            str(Path(project).resolve() / "src"),
            str(script),
        ],
        cwd=checks,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=40,
        check=False,
    )
    (checks / "stdout.txt").write_text(run.stdout, encoding="utf-8")
    (checks / "stderr.txt").write_text(run.stderr, encoding="utf-8")
    stats = next(
        (
            json.loads(line.removeprefix("PUBLIC_CHECKS_RESULT "))
            for line in run.stdout.splitlines()
            if line.startswith("PUBLIC_CHECKS_RESULT ")
        ),
        {"run": 0, "passed": 0, "ok": False},
    )
    stats["ok"] = stats["ok"] and run.returncode == 0
    stats["sha256"] = hashlib.sha256(content).hexdigest()
    stats["feedback"] = run.stderr.rstrip().splitlines()[-1] if run.stderr else ""
    return stats


def validate(destination):
    from repo_middle import CACHE

    destination.mkdir(parents=True, exist_ok=True)
    frozen = {case: hashlib.sha256(source(case).encode()).hexdigest() for case in BODIES}
    (destination / "public-checks-sha256.json").write_text(
        json.dumps(frozen, indent=2) + "\n", encoding="utf-8"
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC", "PATHEXT"}
    }
    results = {}
    for case in BODIES:
        results[case] = {
            stage: grade(CACHE / case / stage, case, destination / case / stage, env)
            for stage in ("base", "gold")
        }
    (destination / "public-validation.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    for case, pair in results.items():
        if not pair["base"]["run"] or pair["base"]["ok"] or not pair["gold"]["ok"]:
            raise RuntimeError(f"Check base/gold validation for {case}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", type=Path, required=True)
    validate(parser.parse_args().validate)
