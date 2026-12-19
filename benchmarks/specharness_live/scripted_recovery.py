"""Deterministic tool-using client. No policy label, grade or hidden vectors as inputs."""

import json
from itertools import pairwise

from delivery_cases import assertion, implementation
from recovery_live import MAX_CALLS
from run_delivery_ablation import DELIVERED, _tool, _units


def _checks(case, request):
    payload = json.loads(next(m["content"] for m in request["messages"] if m["role"] == "user"))

    def witness(example, scenario):
        return {
            "id": "AC1",
            "kind": "regression" if scenario == "preservation" else "fix",
            "source": assertion(example),
            "scenario": scenario,
        }

    if payload.get("previous"):
        if not case.counterexample:
            raise ValueError("No scripted counterexample")
        return [witness(case.counterexample, "counterexample")]
    return [
        witness(case.checks[0], "normal"),
        *(witness(example, "boundary") for example in case.checks[1:]),
        witness(case.smoke, "preservation"),
    ]


def _steps(case):
    # A diagnosis proposes a single localized fix. The planner can coordinate
    # several edits. Neither gets to edit the project or see external checks.
    return [
        f"Revisit {name}.py using the stated stage contract."
        for name, replacement in zip(case.modules, case.alternatives, strict=True)
        if replacement
    ] or ["Ask for a minimal failing input before editing further."]


def _propose(case, current, diagnostics):
    if not diagnostics:
        return case.attempts[0]

    suggestions = []
    if plan := diagnostics.get("plan"):
        suggestions = plan["steps"]
    elif diagnosis := diagnostics.get("diagnosis"):
        suggestions = [diagnosis["suggestion"]]
    if suggestions:
        # Act on the specific files recommended. Preserve the version currently
        # on disk for all others, including a possible prior regression.
        target = list(current)
        for i, name in enumerate(case.modules):
            if any(f"{name}.py" in text for text in suggestions) and case.alternatives[i]:
                target[i] = case.alternatives[i]
        return tuple(target)

    for previous, proposal in pairwise(case.attempts):
        if previous == current:
            return proposal
    return current


def _author(case, messages):
    prompt = next(m["content"] for m in reversed(messages) if m["role"] == "user")
    data = json.loads(prompt.splitlines()[-1])
    results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
    if any(not result.get("ok") for result in results):
        raise ValueError("Scripted tool operation failed")

    paths = [name + ".py" for name in case.modules]
    if len(results) < len(paths):
        return _tool("read_file", path=paths[len(results)])

    # Read both real files again on every repair, even after a checkpoint restore.
    versions = {
        implementation(expr): expr for pair in (case.original, *case.attempts) for expr in pair
    }
    current = tuple(versions[r["output"].replace("\r\n", "\n")] for r in results[:2])
    target = _propose(case, current, data["diagnostics"])
    changes = [
        (path, old, new)
        for path, old, new in zip(paths, current, target, strict=True)
        if old != new
    ]
    changed = len(results) - len(paths)
    if changed < len(changes):
        path, old, new = changes[changed]
        return _tool(
            "edit", path=path, oldString=implementation(old), newString=implementation(new)
        )
    return {"role": "assistant", "content": DELIVERED}


def _message(case, request):
    schema = request.get("response_format", {}).get("json_schema", {}).get("name")
    if not schema:
        return _author(case, request["messages"])
    if schema == "acceptance_plan":
        answer = {"criteria": [case.requirement]}
    elif schema == "independent_tests":
        answer = {"tests": _checks(case, request)}
    elif schema == "recovery_diagnosis":
        answer = {
            "cause": case.diagnosis or "Unresolved pipeline boundary.",
            "evidence": "At least one independent pipeline assertion still fails.",
            "suggestion": _steps(case)[0],
        }
    elif schema == "recovery_plan":
        answer = {"approach": "Repair each implicated stage in order.", "steps": _steps(case)}
    else:
        # Selective review accepts the scripted patch without changing it.
        answer = {"repairs": []}
    return {"role": "assistant", "content": json.dumps(answer)}


def scripted_provider(case):
    calls = 0

    def complete(role, request):
        nonlocal calls
        if calls >= MAX_CALLS:
            raise ValueError("Scripted model budget exceeded")
        calls += 1
        message = _message(case, request)
        finish = "tool_calls" if "tool_calls" in message else "stop"
        return {
            "model": f"scripted-{role}",
            "choices": [{"message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": _units(request), "completion_tokens": _units(message)},
        }

    return complete
