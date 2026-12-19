"""Offline routing exercise with known edits, fixed assessments and simulated usage."""

import json

_CONTROLS = {
    "clamp-ends": {
        "span.py": """\
def clamp(value, low, high):
    if low > high:
        raise ValueError("empty range")
    return min(high, max(low, value))
"""
    },
    "running-balance": {
        "ledger.py": """\
def apply(balance, entries):
    for delta in entries:
        balance += delta
        if balance < 0:
            raise ValueError("negative")
    return balance
"""
    },
    "page-window": {
        "pages.py": """\
def slice(items, size, number):
    if size < 1 or number < 1:
        raise ValueError("expected positive page and size")
    start = size * (number - 1)
    return list(items[start:start + size])
"""
    },
}


def _assessment(task_type):
    complex_task = task_type in {"refactor", "migration", "design"}
    return {
        "kind": task_type if complex_task else "change",
        "complexity": "high" if complex_task else "medium",
        "estimated_steps": "6+" if complex_task else "3-5",
        "signals": ["broad_scope", "multi_stage"] if complex_task else [],
    }


def _edits(case_id, case):
    if case_id in _CONTROLS:
        files = _CONTROLS[case_id]
    else:
        from complex_tasks import SOLUTIONS

        files = SOLUTIONS[case_id]
    for name, replacement in files.items():
        original = case["files"][name].strip()
        if original != replacement.strip():
            yield "read", {"path": name}
            yield "edit", {"path": name, "oldString": original, "newString": replacement.strip()}


def _message(case_id, case, payload):
    response_format = payload.get("response_format") or {}
    message = {"role": "assistant", "content": "Finished."}
    if response_format.get("json_schema", {}).get("name") == "task_assessment":
        message["content"] = json.dumps(_assessment(case["task_type"]))
    elif response_format.get("type") in {"json_object", "json_schema"}:
        message["content"] = '{"repairs":[]}'
    elif "edit" in {tool["function"]["name"] for tool in payload.get("tools", [])}:
        # Replay is stateless. A second request for the same step gets the same action.
        index = sum(m["role"] == "tool" for m in payload["messages"])
        edits = list(_edits(case_id, case))
        if index < len(edits):
            name, args = edits[index]
            message["content"] = None
            message["tool_calls"] = [
                {
                    "id": f"call_{index}_{name}",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
            ]
    return message


def scripted_completion(case_id, case, payload):
    """Supply a fake provider receipt. Counts exercise billing paths without a tokenizer."""
    message = _message(case_id, case, payload)
    prompt = (len(json.dumps(payload)) + 3) // 4
    output = min(
        (len(json.dumps(message)) + 3) // 4, payload.get("max_completion_tokens", 1024), 1024
    )
    return {
        "id": "chatcmpl-scripted",
        "object": "chat.completion",
        "created": 1,
        "model": payload["model"],
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": output,
            "total_tokens": prompt + output,
        },
    }
