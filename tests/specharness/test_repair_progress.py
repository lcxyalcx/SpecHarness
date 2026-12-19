"""A restoration must be approved separately and can only undo a known host change."""

from threading import Event

import pytest

from specharness import native_chat
from specharness.delivery import _snapshot
from specharness.repair_progress import Attempt, compare


@pytest.mark.parametrize("operation", ["concurrent", "new_sibling", "stop", "decline", "allow"])
def test_checkpoint_approval_rechecks_project_and_stop(tmp_path, operation):
    file = tmp_path / "subtotal.py"
    file.write_bytes(b"total = 1\r\n")
    attempt = Attempt(tmp_path, _snapshot(tmp_path))
    stopped = Event()
    with attempt.record():
        for old, new in (("1", "2"), ("2", "3")):
            native_chat.edit(
                tmp_path,
                dict(path=file.name, oldString=old, newString=new),
                lambda _: True,
                stopped,
            )
    assert native_chat.EDIT_OBSERVER.get() is None
    assert attempt.finish(_snapshot(tmp_path))

    def ask(text):
        assert text.startswith("恢复检查点 subtotal.py") and "+total = 1" in text
        assert "-total = 3" in text
        if operation == "concurrent":
            file.write_bytes(b"total = 7\r\n")
        if operation == "new_sibling":
            (tmp_path / "user.py").write_bytes(b"manual = True\n")
        if operation == "stop":
            stopped.set()
        return operation != "decline"

    result = attempt.restore(ask, stopped)
    assert (
        result
        == {
            "concurrent": "changed",
            "new_sibling": "changed",
            "decline": "declined",
            "stop": "declined",
            "allow": "restored",
        }[operation]
    )
    expected = dict(concurrent=7, allow=1).get(operation, 3)
    assert file.read_bytes() == f"total = {expected}\r\n".encode()


def test_two_changed_files_cannot_be_partially_reverted(tmp_path):
    for name in ["a.py", "b.py"]:
        (tmp_path / name).write_bytes(b"x = 1\n")
    attempt = Attempt(tmp_path, _snapshot(tmp_path))
    with attempt.record():
        for name in ["a.py", "b.py"]:
            native_chat.edit(
                tmp_path, dict(path=name, oldString="1", newString="2"), lambda _: True, Event()
            )
    assert attempt.finish(_snapshot(tmp_path))
    assert attempt.restore(lambda _: pytest.fail("no partial undo"), Event()) == "unavailable"
    assert all(path.read_bytes() == b"x = 2\n" for path in tmp_path.iterdir())


def test_checkpoint_limit_includes_original_and_final_version_across_edits(tmp_path):
    file = tmp_path / "config.py"
    original = b"#" + b"a" * 110_000 + b"b" * 20_000
    file.write_bytes(original)
    attempt = Attempt(tmp_path, _snapshot(tmp_path))
    intermediate = original[:-20_000]
    final = intermediate + b"c" * 20_000
    attempt.observe(file, original, intermediate)
    attempt.observe(file, intermediate, final)
    file.write_bytes(final)
    assert attempt.finish(_snapshot(tmp_path))
    assert attempt.restore(lambda _: pytest.fail("over-limit checkpoint"), Event()) == "unavailable"
    assert file.read_bytes() == final


def test_mixed_progress_cannot_be_called_a_strict_regression():
    before = {"a": "passed", "b": "failed"}
    assert compare(before, {"a": "failed", "b": "passed"}) == "stalled"
    assert compare(before, {"a": "passed"}) == "stalled"
    assert compare(before, {"a": "passed", "b": "passed"}) == "improved"
    assert compare(before, {"a": "failed", "b": "failed"}) == "regressed"
