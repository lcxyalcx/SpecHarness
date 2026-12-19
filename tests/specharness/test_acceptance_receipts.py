"""Real runner output for per-criterion acceptance, without contacting a model."""

import os
import py_compile
import threading
from textwrap import dedent

import pytest

from specharness.native_chat import run_tests

CONFIG = {"weak": {"key_env": "WEAK_TEST_KEY"}, "strong": {"key_env": "STRONG_TEST_KEY"}}


@pytest.fixture
def collect(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.setenv("WEAK_TEST_KEY", "local-only")
    monkeypatch.setenv("STRONG_TEST_KEY", "local-only")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "__init__.py").touch()

    def run(runner, source, *, approve=True):
        (tests / "test_csv.py").write_text(dedent(source), encoding="utf-8")
        prompts = []
        result = run_tests(
            tmp_path,
            runner,
            lambda prompt: prompts.append(prompt) or approve,
            threading.Event(),
            CONFIG,
            collect_cases=True,
        )
        assert len(prompts) == 1 and str(tmp_path) in prompts[0]
        assert "逐项验收" in prompts[0] and runner in prompts[0]
        assert len(result["cases"]) == len({item["test"] for item in result["cases"]})
        return result

    return run


@pytest.mark.parametrize(
    "runner,prefix,sep",
    [("pytest", "tests/test_csv.py::", "::"), ("unittest", "tests.test_csv.", ".")],
)
def test_case_status_is_scoped_to_module_and_class(collect, runner, prefix, sep):
    result = collect(
        runner,
        """
        import os, unittest

        class Good(unittest.TestCase):
            def test_empty(self):
                assert 'WEAK_TEST_KEY' not in os.environ
                assert 'STRONG_TEST_KEY' not in os.environ
        class Broken(unittest.TestCase):
            def test_empty(self):
                self.fail('x' * 800 + 'bad field')
            @unittest.skip('unavailable')
            def test_skip(self): pass
        class Error(unittest.TestCase):
            def setUp(self): raise RuntimeError('setup failed')
            def test_empty(self): pass
        """,
    )
    assert not result["ok"] and result["outcome"] == "failed"
    assert (result["tests_run"], result["tests_passed"], result["skipped"]) == (4, 1, 1)
    actual = {case["test"]: case for case in result["cases"]}
    assert {name: row["status"] for name, row in actual.items()} == {
        prefix + "Good" + sep + "test_empty": "passed",
        prefix + "Broken" + sep + "test_empty": "failed",
        prefix + "Broken" + sep + "test_skip": "skipped",
        # Pytest executes unittest.TestCase.setUp as part of the call phase.
        prefix + "Error" + sep + "test_empty": "failed" if runner == "pytest" else "error",
    }
    assert "bad field" in actual[prefix + "Broken" + sep + "test_empty"]["detail"]
    assert "setup failed" in actual[prefix + "Error" + sep + "test_empty"]["detail"]
    assert all(len(c["detail"]) <= 500 for c in actual.values())


def test_pytest_parameters_xfail_and_teardown(collect):
    result = collect(
        "pytest",
        """
        import pytest
        @pytest.mark.parametrize('n', [1, 2], ids=['a.b', 'c'])
        def test_empty(n):
            assert n == 1
        @pytest.fixture
        def database():
            yield
            raise RuntimeError('cleanup')
        def test_closed(database): pass
        @pytest.mark.xfail
        def test_expected(): assert False
        @pytest.mark.xfail
        def test_unexpected(): pass
        """,
    )
    assert {c["test"]: c["status"] for c in result["cases"]} == {
        "tests/test_csv.py::test_empty[a.b]": "passed",
        "tests/test_csv.py::test_empty[c]": "failed",
        "tests/test_csv.py::test_closed": "error",
        "tests/test_csv.py::test_expected": "skipped",
        "tests/test_csv.py::test_unexpected": "skipped",
    }


def test_unittest_subtest_failure_and_expected_failure(collect):
    result = collect(
        "unittest",
        """
        import unittest
        class TestCSV(unittest.TestCase):
            def test_empty(self):
                for n in (1, 2):
                    with self.subTest(n=n):
                        self.assertEqual(n, 1)
            @unittest.expectedFailure
            def test_known(self): self.fail('expected')
        """,
    )
    assert {c["test"]: c["status"] for c in result["cases"]} == {
        "tests.test_csv.TestCSV.test_empty": "failed",
        "tests.test_csv.TestCSV.test_known": "skipped",
    }


@pytest.mark.parametrize("runner", ["pytest", "unittest"])
def test_skipped_only_does_not_verify_anything(collect, runner):
    result = collect(
        runner,
        """
        import unittest
        class TestCSV(unittest.TestCase):
            @unittest.skip('not configured')
            def test_empty(self): pass
        """,
    )
    assert result["exit_code"] == 0 and result["outcome"] == "no_pass"
    assert not result["ok"] and result["tests_passed"] == 0 and result["skipped"] == 1
    assert result["cases"][0]["status"] == "skipped"


@pytest.mark.parametrize("runner", ["pytest", "unittest"])
def test_decline_and_missing_receipt_cannot_verify_cases(tmp_path, collect, runner):
    source = """
        import os
        from pathlib import Path
        Path('executed').touch()
        print('1 passed in 0.01s')
        print('Ran 1 test in 0.01s')
        print('OK', flush=True)
        os._exit(0)
    """
    declined = collect(runner, source, approve=False)
    assert declined["declined"] and declined["cases"] == []
    assert not (tmp_path / "executed").exists()
    missing = collect(runner, source)
    assert (tmp_path / "executed").exists()
    assert missing["exit_code"] == 0 and not missing["ok"]
    assert missing["outcome"] == "unconfirmed" and missing["cases"] == []


@pytest.mark.parametrize("runner", ["pytest", "unittest"])
def test_receipts_use_fresh_python_sources(tmp_path, collect, runner):
    module = tmp_path / "parser_value.py"
    module.write_text("value = 1\n")
    os.utime(module, (1700001000, 1700001000))
    py_compile.compile(str(module), invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    module.write_text("value = 2\n")
    os.utime(module, (1700001000, 1700001000))
    result = collect(
        runner,
        """
        import unittest
        import parser_value
        class Check(unittest.TestCase):
            def test_fresh(self): self.assertEqual(parser_value.value, 2)
        """,
    )
    assert result["ok"] and result["tests_passed"] == 1
    assert result["cases"][0]["status"] == "passed"
