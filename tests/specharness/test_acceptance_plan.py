"""Acceptance planning uses one isolated weak request and never supplies a verdict."""

import json
from unittest.mock import Mock

import pytest

from specharness import acceptance_plan as plan
from specharness.engine import run_step


def _reply(*criteria):
    return {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"criteria": criteria}, ensure_ascii=False),
                },
            }
        ]
    }


@pytest.mark.parametrize(
    "text",
    [
        "",
        "你好！",
        "edit",
        "修改。",
        "Explain the new test runner.",
        "How do I fix the parser and add tests?",
        "Please show me how to refactor main.",
        "Find the implementation of test_foo.",
        "Review this change and suggest improvements.",
        "Review the patch and test coverage.",
        "Inspect the project, do not modify files.",
        "请帮我分析测试失败的原因。",
        "请问这个项目支持什么功能？",
        "只读，检查这个函数并解释怎么修复。",
        "查看当前仓库的开发进度",
        "只给出修改建议，不要动代码",
        "请先给出修改方案，等我确认后再改",
        "修复解析器，这次不要再运行测试",
        "修复解析器，请不要修改测试文件",
        "Do not change the project. Draft a plan to fix the parser.",
        "Fix the parser, but don't touch any files.",
        "先不要修改代码，列出你建议补充的验收条件",
        "修复这个函数，不要写测试",
        "重构函数，但不用添加单元测试",
        "修复解析器，不要运行测试",
        "修复解析器，别运行测试",
        "检查失败原因，不要自动修复",
        "修改代码但不验收",
        "只跑测试，不做修改",
        "仅运行 pytest 看看输出",
        "只验证这次修复",
        "跑一下项目测试。",
        "添加提示，不做任何修改",
        "Run the project's tests.",
        "Run tests.",
        "Run tests only.",
        "Run test_empty",
        "Run test_empty_fields",
        "Run pytest",
        "Run pytest -q",
        "运行 pytest -q",
        "Run tests in tests/unit",
        "run python -m unittest discover",
        "Please run python3.11 -m pytest -q tests/test_csv.py::test_empty[a]",
        "pytest -q tests",
        "请帮我运行单元测试并打印结果",
        "Only run test_parse, please.",
        "Fix this function but do not add tests.",
        "Implement the parser. Don't run any tests.",
        "Fix the caller without adding tests.",
        "Update fixtures without running pytest.",
        "Do not modify the source files and run tests.",
        "Do not auto-fix the failure.",
    ],
)
def test_skips_conversation_and_read_only_work(text):
    provider = Mock()
    assert not plan.eligible(text)
    assert plan.extract(text, provider) == []
    provider.assert_not_called()


@pytest.mark.parametrize(
    "text",
    [
        "Write tests for the CSV parser.",
        "Fix the parser and run the project's tests.",
        "Run pytest -q and fix the broken parser.",
        "运行 pytest -q，然后修复导入错误",
        "Fix the parser and explain how to run it.",
        "Fix the parser without changing the public API, and add tests.",
        "Fix test_empty_fields",
        "Run test_empty and fix the parser.",
        "修复解析器，再运行测试",
        "Could you implement read-only mode?",
        "Find the parser and fix the empty field bug.",
        "Acceptance criteria: reject null, return an empty list for blank input.",
        "请为 parse 补充测试",
        "修复测试失败，运行 pytest",
        "修复解析器，验证是否正确",
        "修复 CSV 解析器。保留 a,,c 中间的空字段和 a,b, 末尾的空字段，用 pytest 分别验证。",
        "parse(None) 应该抛出 ValueError",
        "parse(None) should raise ValueError",
        "修改过滤规则，并保留空值",
        "先查看解析器，然后修复空值问题",
        "验收条件：空输入抛出 ValueError",
    ],
)
def test_eligible(text):
    assert plan.eligible(text)


def test_single_weak_structured_call_keeps_examples_and_isolates_user_text():
    text = "修复解析器，保留 a,,c 中间的空字段，并拒绝 None"
    conditions = ["输入 a,,c 时保留中间空字段", "拒绝 None"]
    provider = Mock(return_value=_reply(*conditions))

    def complete(request):
        assert request["spec_harness"] == {"route": "weak"}
        assert not request["stream"] and "tools" not in request
        messages = request["messages"]
        assert len(messages) == 2 and messages[0]["role"] == "system"
        assert json.loads(messages[1]["content"]) == {"task": text}
        schema = request["response_format"]["json_schema"]
        assert schema["strict"] and schema["name"] == "acceptance_plan"
        return run_step(
            request,
            complete=provider,
            session_id="chat",
            step_index=1,
            policy={"task_routing": "llm", "review_all": True},
        )[0]

    items = plan.extract(text, complete)
    provider.assert_called_once()
    assert provider.call_args.args[0] == "weak"
    assert [item["id"] for item in items] == ["AC1", "AC2"]
    assert [item["text"] for item in items] == conditions
    assert all(set(item) == {"id", "text", "test", "source"} for item in items)
    assert all(item["source"] == "model" for item in items)
    assert all(item["test"].isidentifier() for item in items)
    assert items[0]["test"] != items[1]["test"]
    assert items == plan.extract(text, lambda _: _reply(*conditions))
    assert items[0]["test"] != plan.extract(text + "。", lambda _: _reply(*conditions))[0]["test"]


@pytest.mark.parametrize(
    "reply",
    [
        None,
        {"choices": []},
        _reply(),
        _reply("   "),
        _reply("All tests passed."),
        _reply("测试已通过"),
        _reply("first", " first "),
        _reply("x" * (plan.MAX_TEXT + 1)),
        _reply(*map(str, range(plan.MAX_ITEMS + 1))),
        _reply({"id": "AC1", "test": "test_attacker", "passed": True}),
        _reply("a\0b"),
        _reply("a\nb"),
    ],
)
def test_local_fallback_for_invalid_or_unusable_response(reply):
    provider = Mock(return_value=reply)
    items = plan.extract(
        "Fix CSV. Acceptance criteria: preserve blanks, and reject None.", provider
    )
    assert [item["text"] for item in items] == ["preserve blanks", "reject None"]
    assert all(item["source"] == "local" for item in items)
    provider.assert_called_once()


def test_bounded_local_split_after_failed_call():
    task = "修复解析器，验收条件：\n- 保留 a,,c 中间的空字段，并拒绝 None。\n- 支持空格"
    provider = Mock(side_effect=TimeoutError("unavailable"))
    items = plan.extract(task, provider)
    assert [item["text"] for item in items] == [
        "保留 a,,c 中间的空字段",
        "拒绝 None",
        "支持空格",
    ]
    provider.assert_called_once()
    many = "Add tests. Acceptance criteria:\n" + "\n".join(f"{i}. check {i}" for i in range(20))
    many += "\n" + "x" * plan.MAX_PROMPT + "unshared tail"
    items = plan.extract(many, provider)
    assert len(items) == plan.MAX_ITEMS
    assert len({item["test"] for item in items}) == plan.MAX_ITEMS
    assert all(len(item["text"]) <= plan.MAX_TEXT for item in items)
    payload = json.loads(provider.call_args.args[0]["messages"][1]["content"])
    assert payload["task"] == many[: plan.MAX_PROMPT]


def test_only_unambiguous_user_test_names_are_reused():
    task = "Fix parse. Use tests/test_parse.py::TestInput::test_reject_none."
    item = plan.extract(task, lambda _: _reply("parse(None) raises ValueError"))[0]
    assert item["test"] == "test_reject_none"
    for prompt in (
        "Add tests in tests/test_parser.py",
        "Fix test_first and test_second.",
        "Fix the parser, add test_invalid-name",
    ):
        item = plan.extract(prompt, lambda _: _reply("Use test_unrelated"))[0]
        assert item["test"].startswith("test_specharness_ac1_")
    repeated = plan.extract(
        "Fix test_parse",
        lambda _: _reply("test_parse covers nulls", "test_parse covers blanks"),
    )
    assert repeated[0]["test"] == "test_parse" and repeated[1]["test"] != "test_parse"


@pytest.mark.parametrize(
    "target",
    [
        "tests/test_csv.py::TestCSV::test_empty",
        "tests/test_csv.py::test_empty[a]",
        "tests/test_csv.py::TestCSV::test_empty[foo bar-1]",
        "test_parser.Parser.test_empty",
        "tests.parsers.test_csv.Parser.test_empty",
        "test_empty[a]",
    ],
)
def test_qualified_test_preserved_even_if_the_model_omits_the_selector(target):
    prompt = f"Fix empty CSV inputs using {target}."
    for provider in (None, lambda _: _reply("Preserve empty fields")):
        (item,) = plan.extract(prompt, provider)
        assert item["test"] == "test_empty" and item["target"] == target


def test_only_user_supplied_selectors_can_narrow_matching():
    (item,) = plan.extract(
        "Fix parse with test_empty.", lambda _: _reply("Use other.py::test_empty[other]")
    )
    assert item["test"] == "test_empty" and "target" not in item
    (item,) = plan.extract(
        r"Fix parse with .\tests\test_csv.py::test_empty[a].",
        lambda _: _reply("Use other.py::test_empty[b]"),
    )
    assert item["target"] == "tests/test_csv.py::test_empty[a]"


def test_distinct_parameters_remain_bound_to_their_own_criteria():
    targets = ["test_csv.py::test_empty[a]", "test_csv.py::test_empty[b]"]
    items = plan.extract("Fix both " + " and ".join(targets), lambda _: _reply(*targets))
    assert [i["target"] for i in items] == targets
    assert all(i["test"] == "test_empty" for i in items)


@pytest.mark.parametrize(
    "prefix,separator,item",
    [
        ("Fix CSV.\nAcceptance criteria:\n", "\n", "preserve field {i}"),
        ("修改解析器，验收条件：", "；", "保留字段{i}"),
        ("验收标准如下：", " ", "{i}、修复示例"),
        ("Fix the parser.\n", "\n", "- [ ] Check case {i}"),
        ("修改以下内容：\n", "\n", "• 检查{i}"),
        ("Fix cases.\n", "\n", "{i}. Case {i}"),
    ],
)
def test_detect_explicit_list_overflow_before_extraction(prefix, separator, item):
    entries = [item.format(i=i) for i in range(1, plan.MAX_ITEMS + 2)]
    assert not plan.exceeds_limit(prefix + separator.join(entries[:-1]))
    assert plan.exceeds_limit(prefix + separator.join(entries))


def test_ordinary_prose_does_not_trigger_the_list_limit():
    assert not plan.exceeds_limit("Fix one issue. " + "The context is long. " * 25)
    assert not plan.exceeds_limit("验收条件：\n" + "\n  \n" * 10 + "保留空值")


def test_preserve_explicit_conditions_when_model_omits_one():
    prompt = "修复 CSV 解析器。验收条件：\n- 保留空值\n- 拒绝 None"
    items = plan.extract(prompt, lambda _: _reply("保留空值"))
    assert [item["text"] for item in items] == ["保留空值", "拒绝 None"]
    assert {item["source"] for item in items} == {"local"}


def test_a_different_plan_cannot_reuse_old_generated_test_names():
    prompt = "Fix CSV fields."
    a = plan.extract(prompt, lambda _: _reply("Preserve empty fields"))
    b = plan.extract(prompt, lambda _: _reply("Preserve quoted commas"))
    assert a[0]["test"] != b[0]["test"]


def test_user_selectors_survive_a_paraphrase_with_the_same_number_of_items():
    targets = ["tests/test_csv.py::test_reject_none", "tests/test_csv.py::test_empty"]
    clauses = [f"Reject None ({targets[0]})", f"Accept empty input ({targets[1]})"]
    prompt = "Fix CSV. Acceptance criteria:\n- " + "\n- ".join(clauses)
    plan_items = plan.extract(prompt, lambda _: _reply("Allow empty input", "Reject nulls"))
    assert [item["target"] for item in plan_items] == targets
    assert [item["text"] for item in plan_items] == clauses
