"""Live recovery study on synthetic projects with two editable Python modules."""

import ast
import re
import sys
from contextlib import contextmanager

from coverage_live import CHECKS, check_subject, require
from coverage_live import Live as CoverageLive

MAX_CALLS = 40
FIXED = {"subject.py", "test_smoke.py"}


class Live(CoverageLive):
    """Use the coverage study's budget ledger, child environment and restricted grammar."""

    max_calls = MAX_CALLS
    max_multiplier = 120  # Parcel fees are measured in cents per kilogram.
    editable = frozenset()
    checks = CHECKS + " subject.apply returns a tuple of two stage results. Expect a tuple."

    def verify_project(self, project, case):
        # The same invariants must hold before the external grader imports the project.
        names = set(case.files)
        require(FIXED <= names and len(names) == 4)
        require(all(re.fullmatch(r"[a-z][a-z_0-9]*\.py", name) for name in names))
        require({p.name for p in project.iterdir()} == names)
        for name in names:
            path = project / name
            require(path.is_file() and not path.is_symlink())
            text = path.read_text(encoding="utf-8")
            if name in FIXED:
                require(text == case.files[name])
            else:
                check_subject(text, max_multiplier=self.max_multiplier)

    @contextmanager
    def guard(self, project, case):
        self.verify_project(project, case)
        self.editable = frozenset(case.files) - FIXED
        self.instructions = (
            " This restricted synthetic project has read-only subject.py and test_smoke.py. "
            "subject.apply returns a tuple of the two stage results. "
            "Edit only " + " and ".join(sorted(self.editable)) + ". In each, keep exactly "
            "def apply(value): with a single simple return expression. No imports, comments, "
            "loops, comprehensions, new files, delegation or test execution."
        )
        try:
            with super().guard(project):
                yield
        finally:
            self.editable = frozenset()


def _interactive():
    return sys.stdin.isatty() and sys.stderr.isatty()


def _review(text):
    """Prevent control characters in a proposed diff from changing the terminal prompt."""
    clean = "".join(c if c.isprintable() or c in "\n\t" else ascii(c)[1:-1] for c in text)
    print("\n--- Proposed action ---\n" + clean + "\n--- End of preview ---", file=sys.stderr)
    print(
        "Edits may run as local code during tests. Type yes to approve this action only. ",
        end="",
        file=sys.stderr,
        flush=True,
    )
    return sys.stdin.readline().strip().lower() == "yes"


class HistoricalLive(Live):
    """A human reviews each operation on repository excerpts, including every test run."""

    readable = frozenset()
    checks = CHECKS + " Both the input and expected output must be strings."

    def __init__(self, path, limit):
        if not _interactive():
            raise ValueError("Live repository replays require an interactive review terminal")
        super().__init__(path, limit)

    def validate_edit(self, source):
        # Real modules contain imports and statements. Syntax checks cannot establish safety.
        # The full diff is submitted for explicit human approval before any change.
        require(len(source.encode("utf-8")) <= 32_000)
        ast.parse(source)

    def verify_project(self, project, case):
        files = case.files
        require(case.editable in files and case.editable not in FIXED)
        seen = set()
        for path in project.rglob("*"):
            require(not path.is_symlink() and path.resolve().is_relative_to(project.resolve()))
            if path.is_dir():
                continue
            name = path.relative_to(project).as_posix()
            require(name in files and path.is_file() and path.stat().st_nlink == 1)
            text = path.read_text(encoding="utf-8")
            if name == case.editable:
                self.validate_edit(text)
            else:
                require(text == files[name])
            seen.add(name)
        require(seen == files.keys())

    @contextmanager
    def guard(self, project, case):
        self.verify_project(project, case)
        require((project / case.editable).read_text(encoding="utf-8") == case.files[case.editable])
        self._project, self._case = project, case
        self.editable = frozenset({case.editable})
        self.readable = frozenset(case.files)
        self.instructions = (
            f" This is a replay on repository excerpts. Only edit {case.editable}. "
            "Read the entry point subject.py. Do not add files, delegate or run tests."
        )
        try:
            with CoverageLive.guard(self, project):
                yield
        finally:
            self.editable = self.readable = frozenset()

    def _approve(self, text):
        if self.stop:
            return False
        try:
            if _interactive() and _review(text):
                return True
        except (KeyboardInterrupt, OSError, EOFError):
            self.stop = "cancelled"
            return False
        self.stop = "approval_denied"
        return False

    def approval_policy(self, text, case):
        if self.stop:
            return None
        first, _, body = text.partition("\n")
        path = case.editable
        action = {f"修改 {path}": "edit", f"恢复检查点 {path}": "restore"}.get(
            first.replace("\\", "/")
        )
        if first.endswith("执行项目测试"):
            action = {
                "修改前运行独立验收用例。": "baseline",
                "修改后运行独立验收用例。": "independent",
                "运行交付前独立反例。": "challenge",
                "运行全部测试并记录每个用例的结果，用于逐项验收。": "suite",
            }.get(body.partition("\n")[0])
        if not action or not body.strip() or case != self._case:
            self.stop = "unknown_action"
            return None
        return action if self._approve(text) else None

    def grade(self, root, project, examples):
        if self.stop:
            return None
        require(project == self._project)
        self.verify_project(project, self._case)
        target = project / self._case.editable
        before = target.read_bytes()
        if not self._approve(
            f"Run the external Python judge on {project} in a separate process. "
            "This imports and executes the proposed code. The checks remain hidden."
        ):
            return None
        self.verify_project(project, self._case)
        require(target.read_bytes() == before)
        return super().grade(root, project, examples)
