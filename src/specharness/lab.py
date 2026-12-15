"""Compare three strategies offline using scripted model responses."""

import argparse
import copy
import json
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .app import Application, Problem
from .compare import ARMS, compare, render
from .config import DEFAULT

READ = "read_file"
RECORD = "record_value"
SOURCE = "data.txt"
VALUE = 12
READ_VALUE = (READ, SOURCE)
RECORD_VALUE = (RECORD, VALUE)


def _tool(name, key, kind):
    return {
        "type": "function",
        "function": {
            "name": name,
            "parameters": {
                "type": "object",
                "properties": {key: {"type": kind}},
                "required": [key],
                "additionalProperties": False,
            },
        },
    }


@dataclass(frozen=True)
class Scenario:
    id: str
    prompt: str
    tools: tuple[str, ...]
    # Each pair holds the weak and strong tool action for that stage.
    actions: tuple[tuple[tuple[str, str | int], tuple[str, str | int]], ...]
    review: tuple[dict, ...] = ()


TOOLS = {READ: _tool(READ, "path", "string"), RECORD: _tool(RECORD, "value", "integer")}
SCENARIOS = (
    Scenario(
        "read-only", "Read data.txt and reply with its value.", (READ,), ((READ_VALUE, READ_VALUE),)
    ),
    Scenario(
        "review-accept",
        "Record the integer 12 and reply with it.",
        (RECORD,),
        ((RECORD_VALUE, RECORD_VALUE),),
    ),
    Scenario(
        "argument-repair",
        "Record the integer 12 and reply with it.",
        (RECORD,),
        (((RECORD, "12"), RECORD_VALUE),),
        ({"changes": [{"key": "value", "value": VALUE}], "reason": "Use an integer"},),
    ),
    Scenario(
        "review-handoff",
        "Read data.txt and reply with its value.",
        # The weak model selects a different tool. A local repair must preserve that tool name.
        (READ, RECORD),
        (((RECORD, 5), READ_VALUE),),
        ({"handoff": "Reading requires read_file. A parameter edit would keep record_value."},),
    ),
    Scenario(
        "failure-escalation",
        "Locate and read the fixture value and reply with it.",
        (READ,),
        tuple(((READ, f"missing-{number}.txt"), READ_VALUE) for number in range(1, 4)),
    ),
)


def _run_trial(app, scenario, sid, route, config):
    messages = [{"role": "user", "content": scenario.prompt}]
    observed = []
    answer = None
    tools = [TOOLS[name] for name in scenario.tools]

    def complete(role, request):
        stage = len(observed)
        if request.get("response_format"):
            evidence = json.loads(request["messages"][-1]["content"])
            repairs = [dict(item) for item in scenario.review] if stage == 0 else []
            for item in repairs:
                if "changes" in item:
                    item["id"] = evidence["target_ids"][0]
            message = {"role": "assistant", "content": json.dumps({"repairs": repairs})}
        elif {"ok": True, "value": VALUE} in observed or stage == len(scenario.actions):
            value = observed[-1].get("value")
            message = {"role": "assistant", "content": str(value)}
        else:
            name, arg = scenario.actions[stage][0 if role == "weak" else 1]
            function = TOOLS[name]["function"]
            key = next(iter(function["parameters"]["properties"]))
            call = {
                "id": f"call-{stage}",
                "type": "function",
                "function": {"name": function["name"], "arguments": json.dumps({key: arg})},
            }
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
        return {
            "choices": [
                {
                    "message": message,
                    "finish_reason": "tool_calls" if "tool_calls" in message else "stop",
                }
            ],
            "model": f"fixture-{role}",
            "usage": {"prompt_tokens": 80 + stage * 20, "completion_tokens": 20},
        }

    started = time.perf_counter_ns()
    delivered_actions = []
    for _ in range(len(scenario.actions) + 1):
        request = {"messages": messages, "tools": tools, "spec_harness": {"route": route}}
        try:
            response, _ = app.step(request, sid, scope="demo", complete=complete, config=config)
        except Problem:
            break
        message = response["choices"][0]["message"]
        messages.append(message)
        calls = message.get("tool_calls") or []
        if not calls:
            answer = message.get("content")
            break
        for call in calls:
            function = call["function"]
            name = function["name"]
            arguments = json.loads(function["arguments"])
            delivered_actions.append(name)
            if name == RECORD:
                result = {"ok": True, "value": arguments["value"]}
            elif arguments["path"] == SOURCE:
                result = {"ok": True, "value": VALUE}
            else:
                result = {"ok": False, "error": "Fixture file not found"}
            observed.append(result)
            messages.append(
                {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)}
            )
    store = app.stores["demo"]
    elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
    success = (
        answer == str(VALUE)
        and {"ok": True, "value": VALUE} in observed
        and set(delivered_actions) == {scenario.tools[0]}
    )
    store.register_session(sid)
    store.set_outcome(sid, "success" if success else "failed", elapsed_ms=elapsed_ms)
    return delivered_actions


def run():
    config = copy.deepcopy(DEFAULT)
    for role, prices in (("weak", (0.5, 2)), ("strong", (2, 8))):
        config[role].update(input_price=prices[0], output_price=prices[1])
    cases = []
    trajectories = {}
    with tempfile.TemporaryDirectory(prefix="specharness-lab-") as directory:
        app = Application(Path(directory))
        store = app.stores["demo"]
        try:
            for scenario in SCENARIOS:
                row = {"id": scenario.id}
                trajectories[scenario.id] = {}
                for arm, route in zip(ARMS, ("weak", "auto", "strong"), strict=True):
                    sid = row[arm] = f"lab-{uuid4().hex}"
                    actions = _run_trial(app, scenario, sid, route, config)
                    detail = store.session_detail(sid)
                    trajectories[scenario.id][arm] = {
                        "actions": actions,
                        "steps": [
                            {key: step[key] for key in ("route", "reason", "calls")}
                            for step in detail["steps"]
                        ],
                    }
                cases.append(row)
            report = compare({"cases": cases}, store.session_detail, scope="demo")
        finally:
            for stored in app.stores.values():
                stored.close()
    return {**report, "source": "scripted_local_fixtures", "trajectories": trajectories}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--live" in argv:
        from .lab_live import main as live

        argv.remove("--live")
        return live(argv)
    parser = argparse.ArgumentParser(prog="specharness lab", description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use saved model endpoints. Charges may apply. See --live --help.",
    )
    parser.add_argument(
        "--json", action="store_true", dest="as_json", help="Print the report as JSON."
    )
    args = parser.parse_args(argv)
    report = run()
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print("Scripted model replies. Costs are simulated and times are measured locally.\n")
        print(render(report))
        print("\nAdaptive routing by scenario")
        labels = {"weak": "Small model", "review": "Review", "strong": "Large model"}
        for name, arms in report["trajectories"].items():
            routes = (
                labels.get(step["route"], step["route"]) for step in arms["adaptive"]["steps"]
            )
            print(f"  {name}  " + " -> ".join(routes))
    return int(report["groups"]["adaptive"]["successful_tasks"] != report["case_count"])


if __name__ == "__main__":
    raise SystemExit(main())
