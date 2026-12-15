"""Opt-in matched study of per-step and per-delegation routing, with injected providers."""

import hashlib
import json
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from . import lab_live
from .app import Application

SUITE = "delegated-readonly-v3"
ARMS = (*lab_live.ARMS, "fixed_agent")


@dataclass(frozen=True)
class Case(lab_live.Case):
    category: str


CASES = (
    *(
        Case(c.id, c.complexity, c.files, c.question, c.expected, category)
        for c, category in zip(lab_live.CASES, ("lookup", "aggregation", "policy"), strict=True)
    ),
    Case(
        "translation-key",
        "routine",
        {
            "labels.json": '{"sort":"ui.09","save":"ui.90","send":"ui.98"}\n',
            "strings.tsv": "id\tfr\tes\nui.09\tTrier\tOrdenar\nui.90\tEnregistrer\tGuardar\n"
            "ui.98\tEnvoyer\tEnviar\n",
        },
        "Resolve the save label to Spanish (es) via its id. Return the exact string.",
        "Guardar",
        "lookup",
    ),
    Case(
        "pack-adjustment",
        "routine",
        {
            "packs.csv": "item,units_per_pack\nred,12\nblue,8\ngreen,6\n",
            "orders.csv": "item,packs,state\nred,3,paid\nblue,5,paid\nred,7,void\ngreen,4,paid\n",
            "returns.csv": "item,units\nblue,7\nred,2\n",
        },
        "Count units from paid orders only, less the returned units. Return an integer.",
        91,
        "aggregation",
    ),
    Case(
        "window-boundary",
        "critical",
        {
            "schedule.txt": "For dispatch use the last matching row. Start inclusive, end "
            "exclusive. Times are local, UTC+02:00.\n",
            "slots.csv": "from,to,desk\n09:00,17:00,D1\n09:30,10:30,D2\n10:30,11:30,D3\n",
        },
        "A dispatch depends on this choice. Which desk handles 08:30 UTC? Return the desk id.",
        "D3",
        "policy",
    ),
    Case(
        "event-replay",
        "critical",
        {
            "counter.txt": "Initial balance 12. Process events by ascending numeric sequence. "
            "Ignore exact duplicate events. SET replaces the balance. ADD is signed.\n",
            "early.csv": "seq,op,value\n8,ADD,19\n10,SET,26\n12,ADD,-4\n",
            "late.csv": "seq,op,value\n11,ADD,7\n12,ADD,-4\n9,ADD,2\n",
        },
        "Reconcile the final balance for the migration checkpoint. Return an integer.",
        29,
        "state",
    ),
    Case(
        "toggle-trace",
        "routine",
        {
            "switch.txt": "Start OFF. flip toggles. reset sets OFF. At each mark record the "
            "state as 1 for ON or 0 for OFF.\n",
            "trace.txt": "mark flip mark flip flip mark reset mark flip mark\n",
        },
        "Return the marks in order as a single string of digits, including any initial zeros.",
        "01101",
        "state",
    ),
    Case(
        "build-dependencies",
        "critical",
        {
            "build.json": '{"ship":["web","docs"],"web":["fonts","icons"],"docs":["icons"],'
            '"fonts":[],"icons":["palette"],"palette":[],"archive":["fonts"]}\n',
            "cache.txt": "Already available: icons. Skip a cached node and its entire subtree.\n",
            "weights.csv": "name,minutes\nship,2\nweb,8\ndocs,3\nfonts,4\nicons,5\n"
            "palette,6\narchive,7\n",
        },
        "For a release deadline, compute sequential minutes to build ship and all its recursive "
        "dependencies, building each uncached node once. Return an integer.",
        17,
        "dependencies",
    ),
    Case(
        "rename-chain",
        "routine",
        {
            "aliases.csv": "from,to\na7,a9\na2,a4\na4,a7\na5,a8\na9,a5\n",
            "index.json": '{"a4":"birch","a5":"maple","a8":"elm","a9":"oak"}\n',
        },
        "Follow aliases from a2 until no outgoing alias remains. Only then look up the final "
        "id in the index. Return its name as a string.",
        "elm",
        "dependencies",
    ),
    Case(
        "stable-rank",
        "critical",
        {
            "rules.txt": "Eligible entries have at least 10 votes. Rank by descending points, "
            "then ascending elapsed seconds, then ascending id.\n",
            "points.csv": "id,points,votes\nB,95,10\nF,99,9\nC,95,14\nA,95,12\nE,93,18\n",
            "time.csv": "id,seconds\nF,21\nC,31\nB,40\nE,28\nA,31\n",
        },
        "The published standings depend on all tie-breaks. Return the second place id as a string.",
        "C",
        "selection",
    ),
    Case(
        "compatible-pair",
        "critical",
        {
            "options.csv": "id,size,score\nA,6,8\nB,4,6\nC,7,13\nD,3,5\nE,5,9\n",
            "constraints.txt": "Use exactly two distinct entries. Total size at most 10. "
            "C and D cannot be paired.\n",
        },
        "Choose the highest combined score allowed by the allocation constraints. Return the "
        "two ids sorted alphabetically, joined with a single plus sign.",
        "B+E",
        "selection",
    ),
)


def iter_trials(rounds=1, cases=CASES, arms=ARMS):
    """Yield one-based rounds, case objects and arms in a deterministic cyclic order."""
    if type(rounds) is not int or rounds < 1:
        raise ValueError("rounds must be a positive integer")
    if not cases or len({case.id for case in cases}) != len(cases):
        raise ValueError("expected distinct scenarios")
    if not arms or len(set(arms)) != len(arms) or not set(arms) <= set(ARMS):
        raise ValueError("expected distinct study arms")
    for index in range(rounds):
        for position, case in enumerate(cases):
            start = (position + index) % len(arms)
            for arm in arms[start:] + arms[:start]:
                yield index + 1, case, arm


def manifest(rounds=1, cases=CASES, arms=ARMS):
    """Identify fixtures without exporting their prompts, contents or oracle answers."""
    next(iter_trials(rounds, cases, arms))
    return {
        "suite": SUITE,
        "rounds": rounds,
        "arms": list(arms),
        "max_completion_tokens": lab_live.COMPLETION_TOKENS,
        "cases": [
            {
                "id": case.id,
                "category": case.category,
                "complexity": case.complexity,
                "sha256": hashlib.sha256(
                    json.dumps([case.prompt(), case.files, case.expected]).encode()
                ).hexdigest(),
            }
            for case in cases
        ],
    }


_CALL_FIELDS = ("role", "phase", "attempt", "status", "input_tokens", "output_tokens", "cost_usd")
_STEP_FIELDS = ("index", "route", "requested_route", "status", "duration_ms")


class _Trial(lab_live.Trial):
    def __init__(self, app, config, provider, case, arm, call_limit):
        self.fixed = arm == "fixed_agent"
        super().__init__(app, config, provider, case, "adaptive" if self.fixed else arm, call_limit)
        self.child = 0
        self.complexity = None
        self.observed = []
        self.child_actions = Counter()

    def step(self, request, sid):
        hints = request.get("spec_harness", {})
        delegated = hints.get("worker") == "delegate"
        if delegated:
            # Each native child starts a fresh (system, user) history. Subsequent requests
            # append pairs of assistant/tool messages and no longer carry initial risk.
            if len(request["messages"]) == 2:
                self.child += 1
                self.complexity = "critical" if hints.get("risk") == "high" else "routine"
            if self.fixed:
                role = "strong" if self.complexity == "critical" else "weak"
                request = {**request, "spec_harness": {**hints, "route": role}}
        closing = delegated and not request.get("tools")
        before = self.attempts
        try:
            response, decision = super().step(request, sid)
            if delegated:
                calls = response["choices"][0]["message"].get("tool_calls") or []
                if not calls:
                    action = "summary"
                elif len(calls) == 1 and calls[0]["function"]["name"] in ("glob", "read_file"):
                    action = calls[0]["function"]["name"]
                else:
                    action = "other"
                # Count requested actions, never export tool arguments or free text.
                self.child_actions[action] += 1
            return response, decision
        finally:
            if self.attempts > before:
                if closing:
                    self.child_actions["summary_only_steps"] += 1
                self.observed.append(
                    (
                        self.child if delegated else None,
                        self.complexity if delegated else None,
                        self.attempts - before,
                    )
                )

    def audit(self, detail):
        steps = []
        for step, (child, complexity, count) in zip(detail["steps"], self.observed, strict=True):
            # The engine also records an error when our limit blocks a review or retry.
            # Only calls that actually reached the injected provider count towards costs.
            calls = [{k: c[k] for k in _CALL_FIELDS} for c in step["calls"][:count]]
            if len(calls) != count or bool(child) != (step.get("worker") == "delegate"):
                raise RuntimeError("inconsistent study trace")
            steps.append(
                {
                    **{k: step[k] for k in _STEP_FIELDS},
                    "worker": step.get("worker", "parent"),
                    "delegate_id": child,
                    "delegate_complexity": complexity,
                    "calls": calls,
                    "cost_usd": _cost(calls),
                }
            )
        calls = [call for step in steps for call in step["calls"]]
        return {
            "steps": steps,
            "delegate_actions": dict(self.child_actions),
            "answer_valid": type(self.answer) in (int, str),
            "status": detail["status"],
            "elapsed_ms": detail["elapsed_ms"],
            "call_phases": dict(Counter(c["phase"] for c in calls)),
            "cost_usd": _cost(calls),
            "known_cost_usd": sum(c["cost_usd"] or 0 for c in calls),
        }


def _cost(calls):
    costs = [c["cost_usd"] for c in calls]
    return sum(costs) if costs and None not in costs else None


def run_trial(case, arm, config, provider, *, call_limit=12):
    """Run an isolated native turn. The provider is required, even for offline trials."""
    if case not in CASES or arm not in ARMS or not callable(provider):
        raise ValueError("expected a study case, study arm and callable provider")
    if type(call_limit) is not int or call_limit < 1:
        raise ValueError("call_limit must be a positive integer")
    with tempfile.TemporaryDirectory(prefix="specharness-study-") as folder:
        root = Path(folder)
        app = Application(root / "runtime")
        try:
            trial = _Trial(app, config, provider, case, arm, call_limit)
            # Match deterministic review sampling across arms by using the same local id.
            result = trial.run(root / "project", case.id)
            return {
                "case_id": case.id,
                "category": case.category,
                "arm": arm,
                **result,
                **trial.audit(app.stores["live"].session_detail(case.id)),
            }
        finally:
            for store in app.stores.values():
                store.close()
