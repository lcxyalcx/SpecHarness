"""Choose the final verification depth once, after the required checks pass."""

import re
from pathlib import Path

from .delivery import _is_test
from .requirement_coverage import _distinct_inputs
from .task_routing import local_assessment

# This policy does not need a model call and never reads generated summaries or the judge.
# These are escalation signals, not a claim to recognize every sensitive operation.
_SENSITIVE = re.compile(
    r"\b(?:auth(?:entication|ori[sz]ation)?|permissions?|credentials?|passwords?|"
    r"payments?|billing|charged?|refunds?|transactions?|concurren\w*|race condition|"
    r"data loss|delete|deletion|persist\w*|security|privacy)\b|"
    r"认证|鉴权|授权|权限|凭据|密码|支付|计费|扣费|退款|交易|并发|竞态|数据丢失|删除|持久化|安全|隐私",
    re.I,
)
_BRANCH = re.compile(
    r"\b(?:if|unless|except|otherwise|when(?:ever)?|either|neither|or|but|while|"
    r"preserv(?:e|ing)|reject|exclude|ignore|must not|only if)\b|"
    r"如果|若|除非|否则|但是|同时|或者|或是|仍需|保留|拒绝|排除|忽略|不得|必须|不能",
    re.I,
)
_HIGH = frozenset(
    {"quality", "scope", "sensitive", "files", "repairs", "strengthened", "sparse", "fallback"}
)
_MEDIUM = frozenset({"compound", "criteria", "skipped"})
_KNOWN = _HIGH | _MEDIUM | {"fix", "simple"}


def level_for(preference, reasons):
    """Resolve a recorded decision, rejecting ambiguous or unknown signals."""
    if preference not in ("balanced", "cost", "quality"):
        raise ValueError("Unknown verification preference")
    if not isinstance(reasons, list) or not reasons or not all(isinstance(r, str) for r in reasons):
        raise ValueError("Missing verification signals")
    signals = set(reasons)
    if (
        not signals <= _KNOWN
        or len(signals) != len(reasons)
        or ("simple" in signals and len(signals) != 1)
        or ("quality" in signals) != (preference == "quality")
    ):
        raise ValueError("Invalid verification signals")
    if signals & _HIGH:
        return "coverage"
    if signals & _MEDIUM:
        return "challenge" if preference == "cost" else "coverage"
    if "fix" in signals and preference == "balanced":
        return "challenge"
    return "base"


def decide(prompt, state, scenarios, report):
    """Use the original request, actual patch scope and the first green receipts."""
    preference = state["adaptive"]["preference"]
    task = local_assessment(prompt)
    changed = [
        path
        for path in report.before.keys() | report.checkpoint.keys()
        if path.endswith(".py")
        and not _is_test(Path(path))
        and report.before.get(path) != report.checkpoint.get(path)
    ]
    # The checklist can merge separate branches. Inspect both the request and the
    # extracted conditions. Multiple explicit branches warrant a coverage map.
    compound = any(
        len(_BRANCH.findall(text)) >= 2 or text.count(",") + text.count("，") >= 3
        for text in (prompt, *(item["text"] for item in state["items"]))
    )
    signals = {
        "quality": preference == "quality",
        "scope": (
            task["kind"] in ("migration", "refactor", "design")
            or task["complexity"] == "high"
            or bool({"broad_scope", "architecture", "compatibility"} & set(task["signals"]))
        ),
        "sensitive": bool(_SENSITIVE.search(prompt)),
        "files": len(changed) > 1,
        "repairs": bool(state["repairs"]),
        "strengthened": state.get("strengthened", False),
        "sparse": any(_distinct_inputs(scenarios[item["id"]]) < 2 for item in state["items"]),
        "fallback": state["source"] != "model",
        "criteria": len(state["items"]) > 1,
        "compound": compound,
        "skipped": bool(report.summary["suite_counts"]["skipped"]),
        "fix": state["mode"] == "compare",
    }
    reasons = [name for name, present in signals.items() if present] or ["simple"]
    return dict(preference=preference, level=level_for(preference, reasons), reasons=reasons)
