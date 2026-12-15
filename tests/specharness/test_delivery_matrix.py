"""A pass is current only when every pre-edit runner certifies the final revision."""

import json
import threading
from itertools import product
from types import SimpleNamespace

import pytest

from specharness import native_chat

GROUPS = ((), ("unittest",), ("pytest",), ("unittest", "pytest"))
CLAIM = "两个阶段中所有已执行的测试均对当前代码有效。"
SUMMARIES = {"unittest": "Ran 1 test in 0.001s\n\nOK\n", "pytest": "1 passed in 0.01s\n"}


def scenarios():
    for before, changed, after in product(GROUPS[1:], (False, True), GROUPS):
        label = "changed" if changed else "unchanged"
        name = f"{'+'.join(before)}-{label}-{'+'.join(after) or 'none'}"
        yield pytest.param(before, changed, after, id=name)


@pytest.mark.parametrize(("before", "changed", "after"), tuple(scenarios()))
def test_delivery_after_edit(tmp_path, monkeypatch, before, changed, after):
    path = tmp_path / "math_task.py"
    initial = "def double(n): return n * 2\n"
    replacement = "n + n" if changed else "n * 2"
    expected = initial.replace("n * 2", replacement)
    path.write_text(initial, encoding="utf-8")
    actions = [("run_tests", {"runner": r}) for r in before]
    actions.append(("edit", {"path": path.name, "oldString": "n * 2", "newString": replacement}))
    actions.extend(("run_tests", {"runner": r}) for r in after)
    receipts, approvals, events = [], [], []

    def step(request, sid):
        if actions:
            name, args = actions.pop(0)
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": f"call-{len(actions)}",
                        "type": "function",
                        "function": {"name": name, "arguments": json.dumps(args)},
                    }
                ],
            }
        else:
            message = {"role": "assistant", "content": CLAIM}
        return {"choices": [{"message": message}]}, {}

    def run_tests(root, runner, ask, stopped, config):
        assert ask(runner)
        receipts.append((runner, (root / path.name).read_text(encoding="utf-8")))
        return native_chat._test_receipt(runner, 0, SUMMARIES[runner])

    def approve(prompt):
        approvals.append(prompt)
        return True

    monkeypatch.setattr(native_chat, "run_tests", run_tests)
    app = SimpleNamespace(settings=SimpleNamespace(read=lambda: {"escalate_after": 2}), step=step)
    chat = {
        "id": "delivery",
        "project": str(tmp_path),
        "events": [{"kind": "user", "text": "核对测试结论。"}],
    }
    native_chat.run_turn(
        app,
        chat,
        lambda *event: events.append(event),
        approve,
        threading.Event(),
        incomplete_kind="error",
    )

    assert not actions
    assert path.read_text(encoding="utf-8") == expected
    assert receipts == [(r, initial) for r in before] + [(r, expected) for r in after]
    assert len(approvals) == len(receipts) + int(changed)
    assert sum(path.name in prompt for prompt in approvals) == int(changed)
    assert sum(k == "tool" and "通过 1 个测试用例" in s for k, s in events) == len(receipts)
    if not changed or set(before) <= set(after):
        assert events[-1] == ("text", CLAIM)
        assert not any(kind == "error" for kind, _ in events)
    else:
        assert not any(kind == "text" for kind, _ in events)
        assert events[-1][0] == "error" and "验证未完成" in events[-1][1]
