import base64
import json

from specharness.localization import locate_first_edit
from specharness.segments import Segment

PATH = "src/example/core.py"
SOURCE = """\
from typing import overload

class Context:
    @overload
    def dispatch(self, command): ...
    def dispatch(self, command):
        value = command.get_default(self)
        return command.convert(value)

class Command:
    def dispatch(self, state: Context):
        return state.dispatch(self)

    def get_default(self, state):
        return MISSING

    def convert(self, value):
        return value
"""


def locate(task, source=SOURCE):
    return locate_first_edit(task, {PATH: base64.b64encode(source.encode()).decode()})


def edit(old, *, path=PATH):
    return Segment(
        "tool.1",
        "tool_call",
        "edit",
        {"name": "edit", "arguments": {"path": path, "oldString": old, "newString": "new"}},
    )


def test_locates_implementation_and_marks_forwarding_anchor():
    location = locate(f"Fix state.dispatch(command) in {PATH} so omitted defaults work.")
    data = json.loads(location.prompt.split("\n", 1)[1])
    assert data["method"] == "Context.dispatch" and data["from_line"] == 6
    assert "get_default" in data["implementation_excerpt"]
    assert "return MISSING" in data["related_definitions"][0]["source"]
    assert location.wrong_layer([edit("return state.dispatch(self)")])
    assert not location.wrong_layer([edit("value = command.get_default(self)")])
    assert not location.wrong_layer([edit("return state.dispatch(self)", path="other.py")])
    assert not location.wrong_layer([edit("def dispatch(self, command)")])


def test_ambiguous_receivers_and_unrelated_tasks_get_no_hint():
    second = """
class Other:
    def dispatch(self, command):
        return command

def use_other(state: Other):
    return state.dispatch(None)
"""
    task = f"Fix state.dispatch(command) in {PATH}."
    assert locate(task, SOURCE + second) is None
    assert locate(task, SOURCE.replace("state: Context", "state")) is None
    assert locate(f"Fix dispatch(command) in {PATH}.") is None
    assert locate("Fix Context.dispatch(command) in tests/hidden.py.") is None
    location = locate(f"Fix Context.dispatch(command) in {PATH}.", SOURCE + second)
    assert "Context.dispatch" in location.prompt


SERIALIZER = """\
def render(nodes, root=True):
    if isinstance(nodes, str):
        return nodes
    if len(nodes) == 1:
        return render(nodes[0])
    text = " ".join(render(node, root=False) for node in nodes)
    return text if root else "(" + text + ")"

class Label:
    def __str__(self):
        return render(self.nodes)

    def __hash__(self):
        return hash(str(self))
"""


def test_round_trip_str_resolves_serializer_and_preserves_recursive_context():
    source = SERIALIZER
    task = f"Fix str(label) in {PATH} so parsing it preserves grouping and ordinary output."
    location = locate(task, source)
    data = json.loads(location.review_context)
    assert data["protocol"] == "Label.__str__" and data["serializer"] == "render"
    assert data["direct_recursive_returns_using_defaults"] == [
        {"line": 5, "uses_defaults": ["root"]}
    ]
    assert "__hash__" in data["protocol_consumers"]
    assert location.anchors(PATH, "        return render(nodes[0])")
    assert not location.anchors(PATH, "        return hash(str(self))")
    assert not location.anchors("other.py", "        return render(nodes[0])")
    assert not location.wrong_layer([edit("        return render(nodes[0])")])
    assert locate(f"Fix label normalization shown by str(label) in {PATH}.", source) is None
    assert locate(task.replace("str(label)", "str(unknown)"), source) is None


def test_narrows_corroborated_forwarding_without_touching_other_return_branches():
    location = locate(f"Fix str(label) in {PATH} so parsing it preserves grouping.", SERIALIZER)
    old = SERIALIZER.split("\nclass Label:")[0].rstrip()
    broad = old.replace("render(nodes[0])", "render(nodes[0], root=root, mode=mode)")
    broad = broad.replace('return text if root else "(" + text + ")"', 'return f"({text})"')

    def propose(text, *, replace_all=False):
        args = {"path": PATH, "oldString": old, "newString": text, "replaceAll": replace_all}
        message = {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "edit-0",
                    "type": "function",
                    "function": {"name": "edit", "arguments": json.dumps(args)},
                }
            ],
        }
        part = Segment("tool.1", "tool_call", "edit", {"name": "edit", "arguments": args}, call=0)
        result = location.preserve_forwarding(message, [part])
        assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == args
        return result

    result = propose(broad)
    assert result["tool_calls"][0]["id"] == "edit-0"
    assert json.loads(result["tool_calls"][0]["function"]["arguments"]) == {
        "path": PATH,
        "oldString": "render(nodes[0])",
        "newString": "render(nodes[0], root=root)",
        "replaceAll": False,
    }
    assert propose(broad.replace("root=root", "root=False")) is None
    assert propose(broad.replace("nodes[0]", "nodes[-1]")) is None
    assert propose(broad, replace_all=True) is None
    assert propose('return "render(nodes[0], root=root)"') is None
