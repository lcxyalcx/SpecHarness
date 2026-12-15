"""Regression tests for same-size Python edits inside one timestamp tick."""

import os
import py_compile
import sys
import threading
from pathlib import Path

import pytest

from specharness.native_chat import run_tests


@pytest.mark.parametrize("runner", ["unittest", "pytest"])
@pytest.mark.parametrize("cached,current", [(2, 3), (3, 2)], ids=["false-pass", "false-failure"])
def test_project_test_uses_current_source(tmp_path, monkeypatch, runner, cached, current):
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.setattr(sys, "pycache_prefix", None)
    module = tmp_path / "scale.py"
    suite = tmp_path / "test_scale.py"
    suite.write_text(
        "import unittest\n"
        "from scale import scale\n"
        "class ScaleTest(unittest.TestCase):\n"
        "    def test_scale(self):\n"
        "        self.assertEqual(scale(5), 10)\n",
        encoding="utf-8",
    )

    def write(factor):
        module.write_text(f"def scale(n): return n * {factor}\n", encoding="utf-8")
        os.utime(module, (1700001000, 1700001000))

    write(cached)
    cache = Path(
        py_compile.compile(
            str(module), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP
        )
    )
    original = cache.read_bytes()
    write(current)
    config = {"weak": {"key_env": ""}, "strong": {"key_env": ""}}
    result = run_tests(tmp_path, runner, lambda _: True, threading.Event(), config)
    assert result["tests_run"] == 1, result
    assert result["ok"] is (current == 2), result
    assert result["outcome"] == ("passed" if current == 2 else "failed"), result
    assert cache.read_bytes() == original
    assert list(tmp_path.rglob("*.pyc")) == [cache]
