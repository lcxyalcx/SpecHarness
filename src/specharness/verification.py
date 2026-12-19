"""Typed, turn-local permission offers for the two host-owned Python checks."""

import hashlib
import os
import re
from pathlib import Path

_DISCOVERY_OPTIONS = re.compile(
    rb"\b(?:python_files|python_classes|python_functions|testpaths|norecursedirs|addopts|"
    rb"collect_imported_tests|consider_namespace_packages)\b",
    re.I,
)


def _suite_scope(root, runner):
    from .delivery import _is_test, _snapshot

    # Pytest can discover files outside the usual test paths via naming rules,
    # command-line options or arbitrary hooks. Reconfirm these suites every time.
    configs = {} if runner == "pytest" else None
    files = _snapshot(root, configs=configs)
    if configs is not None:
        options = (os.getenv("PYTEST_ADDOPTS"), os.getenv("PYTEST_PLUGINS"))
        if any(options) or any(
            path.name == "conftest.py" or data is None or _DISCOVERY_OPTIONS.search(data)
            for path, data in configs.items()
        ):
            # Even one-time approval must match the files present when it was offered.
            return None, (files, options)
    return "suite", {name: digest for name, digest in files.items() if _is_test(Path(name))}


class Verification(str):
    """A readable approval preview with a separate identity made by the host.

    Model or ACP tool descriptions remain ordinary strings. Identical text is
    never sufficient to obtain a grant. No grant survives a turn or restart.
    """

    def __new__(cls, preview, *, root, runner, python, script, source):
        obj = super().__new__(cls, preview)
        obj.root = root
        obj.runner = runner
        obj.python = Path(python)
        obj.script = Path(script)
        obj.source = source
        obj.key = obj.identity()
        obj.kind = obj.key[0]
        return obj

    def identity(self):
        python = self.python.resolve(strict=True)
        info = python.stat()
        # Temp paths differ across invocations. Bind the actual runner bytes
        # and the frozen assertions, or the suite's tests and discovery config.
        if self.source is not None:
            kind = "independent"
            tests = hashlib.sha256(self.source.encode()).digest()
        else:
            kind, tests = _suite_scope(self.root, self.runner)
        return (
            kind,
            self.root.resolve(strict=True),
            python,
            info.st_size,
            info.st_mtime_ns,
            self.runner,
            self.script.read_bytes(),
            tests,
        )
