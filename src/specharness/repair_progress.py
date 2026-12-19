"""Compare host receipts across attempts and retain a bounded, turn-local undo."""

import difflib
import hashlib
from contextlib import contextmanager
from pathlib import Path

from . import native_chat
from .delivery import _is_test, _snapshot


def outcomes(state, receipt):
    """Use every case, including project failures outside the displayed examples."""
    checks = {("project", row["test"]): row["status"] for row in receipt["cases"]}
    for item in state["items"]:
        for row in item["evidence"]:
            if row.get("independent") and row["attempt"] == state["repairs"]:
                checks["independent", row["test"]] = row["status"]
    for missing in state["unverified_tests"]:
        checks.setdefault(("project", missing), "missing")
    checks["suite", "project"] = state["suite"]
    return checks


def compare(before, after):
    # A disappearing test is not an improvement. New passing tests do not offset
    # broken existing behavior. Only roll back a strictly worse set of results.
    lost = any(value == "passed" and after.get(k) != "passed" for k, value in before.items())
    gained = any(value != "passed" and after.get(k) == "passed" for k, value in before.items())
    new_failure = any(
        k not in before and value in ("failed", "error", "missing") for k, value in after.items()
    )
    if lost or new_failure:
        return "stalled" if gained else "regressed"
    return "improved" if gained else "stalled"


class Attempt:
    """Do not infer the author of a write from a transcript or a filesystem diff."""

    def __init__(self, root, before):
        self.root = root
        self.before = before
        self.writes = {}
        self.contiguous = True
        self.changes = []

    def observe(self, path, old, new):
        name = path.relative_to(self.root).as_posix()
        if (
            not self.contiguous
            or old is None
            or name not in self.writes
            and len(self.writes) >= 8
            or len(old) + len(new) > 256_000
            or path.suffix != ".py"
            or _is_test(Path(name))
        ):
            self.contiguous = False
            return
        first, prior = self.writes.get(name, (old, old))
        # A small intermediate version can make both individual writes fit
        # while the retained original and final versions exceed the limit.
        if prior != old or len(first) + len(new) > 256_000:
            self.contiguous = False
            return
        self.writes[name] = first, new

    @contextmanager
    def record(self):
        token = native_chat.EDIT_OBSERVER.set(self.observe)
        try:
            yield
        finally:
            native_chat.EDIT_OBSERVER.reset(token)

    def finish(self, after):
        self.after = after
        self.changes = sorted(
            k for k in self.before.keys() | after.keys() if self.before.get(k) != after.get(k)
        )
        return bool(self.changes)

    def summary(self):
        # Only include a bounded excerpt of code already edited by the coding
        # agent. File snapshots and independent test sources never enter prompts.
        changes = []
        for name in self.changes[:6]:
            row = {"file": name[:200]}
            if name in self.writes:
                old, new = self.writes[name]
                delta = difflib.unified_diff(
                    old.decode().splitlines(), new.decode().splitlines(), n=1, lineterm=""
                )
                row["diff"] = "\n".join(delta)[:900]
            changes.append(row)
        return changes

    def restore(self, ask, stopped):
        """Undo a single verified modification. Never delete, create or partially unwind."""
        if not self.contiguous or len(self.changes) != 1:
            return "unavailable"
        name = self.changes[0]
        if name not in self.writes:
            return "unavailable"
        old, new = self.writes[name]
        if hashlib.sha256(old).digest() != self.before.get(name) or hashlib.sha256(
            new
        ).digest() != self.after.get(name):
            return "changed"
        path = self.root / name
        try:
            if (
                path.resolve(strict=True) != path
                or path.stat().st_nlink != 1
                or _snapshot(self.root) != self.after
            ):
                return "changed"

            def confirm(preview):
                if not ask(preview) or stopped.is_set():
                    return False
                if _snapshot(self.root) != self.after:
                    raise ValueError("stale checkpoint")
                return True

            result = native_chat._write_text(
                self.root, name, path, True, new, old.decode(), confirm, stopped, restore=True
            )
        except (OSError, RuntimeError, ValueError):
            return "changed"
        return "restored" if result.get("changed") else "declined"
