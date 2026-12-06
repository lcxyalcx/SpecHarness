import json
import os
import sys
from pathlib import Path

import pytest

from specharness import postcheck


@pytest.fixture
def work(tmp_path):
    project = tmp_path / "checkout"
    package = project / "src" / "probe"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "left.py").write_text("value = 1\n")
    (package / "right.py").write_text("value = 1\n")
    public = tmp_path / "public_check.py"
    public.write_text(
        "from probe import left, right\n"
        "assert left.value + right.value == 7, 'public total must be seven'\n"
    )
    config = {
        "trusted": True,
        "python": sys.executable,
        "import_roots": ["src"],
        "public_scripts": [str(public)],
        "task": "Use the public total requirement.",
    }
    baseline = postcheck.capture_snapshot(project, paths=["src"])
    return project, package, baseline, config


def answer(edits):
    return {
        "model": "offline-fixture",
        "usage": {"prompt_tokens": 8, "completion_tokens": 3},
        "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps({"edits": edits})}}
        ],
    }


def test_multiple_landed_files_checked_and_repaired_atomically(work):
    root, pkg, before, config = work
    (pkg / "left.py").write_text("value = 0\n")
    (pkg / "right.py").write_text("value = -1\n")

    def complete(role, request):
        assert role == "weak"
        assert request["response_format"]["json_schema"]["strict"]
        body = json.loads(request["messages"][1]["content"])
        assert body["task"] == config["task"]
        assert {e["kind"] for e in body["errors"]} == {"public"}
        assert "public total must be seven" in body["errors"][0]["message"]
        assert len(body["hunks"]) == 2
        assert "public_check.py" not in json.dumps(body)
        return answer(
            [
                {
                    "id": h["id"],
                    "old": h["text"].strip(),
                    "new": "value = " + ("3" if "left" in h["path"] else "4"),
                }
                for h in body["hunks"]
            ]
        )

    info = postcheck.verify_patch(root, before, config=config, role="weak", complete=complete)
    assert info["status"] == "repaired"
    assert [c["status"] for c in info["checks"]["initial"]] == ["passed", "passed", "failed"]
    assert [c["status"] for c in info["checks"]["final"]] == ["passed"] * 3
    assert len(info["attempts"][0]["edits"]) == 2
    assert info["calls"] == [
        {
            "role": "weak",
            "phase": "postcheck_repair",
            "model": "offline-fixture",
            "input_tokens": 8,
            "output_tokens": 3,
        }
    ]
    assert (pkg / "left.py").read_text() == "value = 3\n"
    assert (pkg / "right.py").read_text() == "value = 4\n"


def test_syntax_failure_is_local_and_a_failed_second_repair_cannot_leak(work):
    root, pkg, before, config = work
    left = pkg / "left.py"
    left.write_text("value = )\n")
    (pkg / "right.py").write_text("value = 2  # unrelated private literal\n")
    attempts = []

    def repair(_, request):
        body = json.loads(request["messages"][1]["content"])
        attempts.append(body)
        if len(attempts) == 1:
            assert all(t["path"] == "src/probe/left.py" for t in body["hunks"])
            assert "unrelated private literal" not in json.dumps(body)
            assert any(d["line"] == 1 for d in body["errors"] if d["kind"] == "syntax")
            return answer([{"id": body["hunks"][0]["id"], "old": "value = )", "new": "value = 20"}])
        return answer([{"id": "../../foreign.py", "old": "value", "new": "ignored"}])

    result = postcheck.verify_patch(root, before, config=config, complete=repair)
    assert result["status"] == "checks_failed"
    assert [a["status"] for a in result["attempts"]] == ["checks_failed", "invalid"]
    assert result["checks"]["final"] == result["checks"]["initial"]
    assert left.read_text() == "value = )\n"


def test_local_repair_receives_actual_default_and_conversion_implementations(work):
    root, pkg, _, config = work
    left = pkg / "left.py"
    original = (
        "from typing import overload\n"
        "MISSING = object()\n"
        "class Option:\n"
        "    @overload\n"
        "    def get_default(self): ...\n"
        "    def get_default(self):\n"
        '        """Defaults may be absent."""\n'
        "        return MISSING\n"
        "    def convert(self, value):\n"
        "        return str(value)\n"
        "    def other(self):\n"
        "        return 'unrelated private observation'\n" + "\n" * 12 + "def invoke():\n"
        "    option = Option()\n"
        "    value = option.get_default()\n"
        "    return option.convert(value)\n"
    )
    target = "return None if value is option.empty else option.convert(value)"
    left.write_text(original, encoding="utf-8")
    before = postcheck.capture_snapshot(root, paths=["src"])
    left.write_text(original.replace("return option.convert(value)", target), encoding="utf-8")
    public = Path(config["public_scripts"][0])
    public.write_text("from probe.left import invoke\nassert invoke() is None\n", encoding="utf-8")

    def repair(_, request):
        body = json.loads(request["messages"][1]["content"])
        assert "has no attribute 'empty'" in body["errors"][0]["message"]
        assert "MISSING" not in body["hunks"][0]["text"]
        definitions = {d["name"]: d["source"] for d in body["related_definitions"]}
        assert set(definitions) == {"get_default", "convert"}
        assert "return MISSING" in definitions["get_default"]
        assert "return str(value)" in definitions["convert"]
        assert "unrelated private observation" not in json.dumps(body)
        return answer(
            [
                {
                    "id": body["hunks"][0]["id"],
                    "old": target,
                    "new": target.replace("option.empty", "MISSING"),
                }
            ]
        )

    result = postcheck.verify_patch(root, before, config=config, complete=repair)
    assert result["ok"] and [attempt["status"] for attempt in result["attempts"]] == ["applied"]


def test_remaining_budget_and_empty_diff_force(work):
    root, pkg, before, config = work
    assert postcheck.verify_patch(root, before, config=config)["status"] == "unchanged"
    config["check_paths"] = ["src/probe/left.py"]
    result = postcheck.verify_patch(
        root, before, config=config, force=True, complete=lambda *_: pytest.fail()
    )
    assert [c["status"] for c in result["checks"]["initial"]] == ["passed", "passed", "failed"]
    assert not result["calls"]
    (pkg / "left.py").write_text("value = 22\n")
    result = postcheck.verify_patch(
        root, before, config=config, remaining_calls=1, complete=lambda *_: answer([])
    )
    assert len(result["calls"]) == 1
    assert result["attempts"][0]["status"] == "invalid"


def test_reviewer_concurrent_change_preserved_and_fixed_source_import(work):
    root, pkg, before, config = work
    left = pkg / "left.py"
    left.write_text("from .does_not_exist import problem\n")

    def repair(_, request):
        body = json.loads(request["messages"][1]["content"])
        assert any(
            e["kind"] == "import" and e["path"] == "src/probe/left.py" for e in body["errors"]
        )
        left.write_text("value = 500  # concurrent editor\n")
        return answer(
            [
                {
                    "id": body["hunks"][0]["id"],
                    "old": "from .does_not_exist import problem",
                    "new": "value = 6",
                }
            ]
        )

    result = postcheck.verify_patch(root, before, config=config, complete=repair)
    assert result["status"] == "commit_failed"
    assert "concurrent editor" in left.read_text()


def test_explicit_trust_public_inputs_and_private_paths(work):
    root, pkg, before, config = work
    for folder in ("golden", "external-tests", ".git", "hidden_checks"):
        excluded = pkg / folder
        excluded.mkdir()
        (excluded / "secret.py").write_text("scoring secret")
    assert postcheck.capture_snapshot(root, paths=["src"]) == before
    with pytest.raises(ValueError, match="Unauthorized"):
        postcheck.capture_snapshot(root, paths=["src/probe/../probe"])
    with pytest.raises(ValueError, match="trusted"):
        postcheck.verify_patch(root, before, config={**config, "trusted": False})
    p = root.parent / "golden.py"
    p.write_text("raise AssertionError('private')")
    with pytest.raises(ValueError, match="non-grading"):
        postcheck.verify_patch(root, before, config={**config, "public_scripts": [str(p)]})


def test_public_pytest_node_pythonpath_and_environment_are_isolated(work, monkeypatch):
    root, pkg, before, config = work
    tests = root / "tests"
    tests.mkdir()
    (tests / "test_public.py").write_text(
        "import os, sys\nfrom pathlib import Path\nfrom probe import left\n"
        "def test_scope():\n"
        "    assert sys.flags.isolated and not os.environ.get('POSTCHECK_PRIVATE_ENV')\n"
        "    assert Path(left.__file__).resolve() == Path('src/probe/left.py').resolve()\n"
        "    assert left.value == 6\n"
        "def test_deliberately_unselected(): assert False\n"
    )
    monkeypatch.setenv("POSTCHECK_PRIVATE_ENV", "must not cross subprocess")
    (pkg / "left.py").write_text("value = 6\n")
    config["public_tests"] = ["tests/test_public.py::test_scope"]
    result = postcheck.verify_patch(root, before, config=config, complete=lambda *_: pytest.fail())
    assert result["status"] == "passed", result


@pytest.mark.parametrize(
    ("source", "expected", "diagnostic"),
    [
        ("pass", False, "No public tests were collected"),
        (
            "import pytest\ndef test_optional(): pytest.skip('not available')",
            False,
            "without a passing public test",
        ),
        (
            "import unittest\nclass Check(unittest.TestCase):\n"
            "    @unittest.skip('not available')\n    def test_optional(self): pass",
            False,
            "without a passing public test",
        ),
        (
            "import pytest\n@pytest.mark.xfail\ndef test_known_failure(): assert False",
            False,
            "without a passing public test",
        ),
        (
            "import pytest\ndef test_optional(): pytest.skip('not available')\n"
            "def test_value(): assert 1 == 1",
            True,
            None,
        ),
    ],
)
def test_public_tests_require_an_executed_passing_case(work, source, expected, diagnostic):
    root, _, before, config = work
    (root / "test_public.py").write_text(source)
    config.update(public_scripts=[], public_tests=["test_public.py"])
    result = postcheck.verify_patch(root, before, config=config, force=True, remaining_calls=0)
    public = next(c for c in result["checks"]["final"] if c["kind"] == "public")
    assert result["ok"] is expected
    assert public["status"] == ("passed" if expected else "failed")
    if diagnostic:
        assert diagnostic in public["diagnostics"][0]["message"]


def test_cli_and_source_creation(work, capsys):
    root, pkg, _, config = work
    evidence = root.parent / "snapshot.json"
    new = "src/probe/new.py"
    assert (
        postcheck.main(
            ["snapshot", "--project", str(root), "--paths", "src", new, "--output", str(evidence)]
        )
        == 0
    )
    (root / new).write_text("from .left import value\n")
    (pkg / "left.py").write_text("value = 6\n")
    policy = root.parent / "policy.json"
    policy.write_text(json.dumps(config))
    capsys.readouterr()
    assert (
        postcheck.main(
            [
                "verify",
                "--project",
                str(root),
                "--snapshot",
                str(evidence),
                "--trusted-config",
                str(policy),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["changed_files"] == ["src/probe/left.py", new]
    assert result["checks"]["final"][1]["status"] == "passed"


def test_partial_os_replace_failure_rolls_back(work, monkeypatch):
    root, pkg, before, config = work
    (pkg / "left.py").write_text("value = 0\n")
    (pkg / "right.py").write_text("value = 0\n")
    replace = os.replace

    def fail_second(src, dst):
        if Path(dst) == pkg / "right.py":
            raise OSError("second destination in use")
        return replace(src, dst)

    monkeypatch.setattr(postcheck.os, "replace", fail_second)

    def repair(_, request):
        body = json.loads(request["messages"][1]["content"])
        return answer(
            [
                {"id": t["id"], "old": "value = 0", "new": "value = " + str(i + 3)}
                for i, t in enumerate(body["hunks"])
            ]
        )

    result = postcheck.verify_patch(root, before, config=config, complete=repair)
    assert result["status"] == "commit_failed"
    assert all((pkg / name).read_text() == "value = 0\n" for name in ("left.py", "right.py"))


def test_two_checked_candidates_and_local_diff_record(work):
    root, pkg, before, config = work
    left, right = pkg / "left.py", pkg / "right.py"
    left.write_text("value = )\n")
    right.write_text("value = 2\n")
    seen = []

    def repair(_, request):
        body = json.loads(request["messages"][1]["content"])
        seen.append(body)
        if len(seen) == 1:
            t = next(t for t in body["hunks"] if "left.py" in t["path"])
            return answer([{"id": t["id"], "old": "value = )", "new": "value = 3"}])
        assert left.read_text() == "value = )\n"
        t = next(t for t in body["hunks"] if "right.py" in t["path"])
        return answer([{"id": t["id"], "old": "value = 2", "new": "value = 4"}])

    config["include_diff"] = True
    result = postcheck.verify_patch(root, before, config=config, complete=repair)
    assert result["ok"] and len(result["applied_edits"]) == 2
    assert result["diff"][0]["unified"].find("+value = )") > 0
    assert [a["status"] for a in result["attempts"]] == ["checks_failed", "applied"]
    assert left.read_text() == "value = 3\n" and right.read_text() == "value = 4\n"


def test_failure_location_does_not_expose_distant_hunk_in_same_file(work):
    root, pkg, _, config = work
    left = pkg / "left.py"
    source = "value = 1\n" + "\n" * 20 + "other = 'before'\n"
    left.write_text(source)
    before = postcheck.capture_snapshot(root, paths=["src"])
    left.write_text(source.replace("value = 1", "value = )").replace("before", "confidential"))

    def reject(_, request):
        body = json.loads(request["messages"][1]["content"])
        assert "confidential" not in str(body) and len(body["hunks"]) == 1
        return answer([])

    result = postcheck.verify_patch(root, before, config=config, complete=reject, remaining_calls=1)
    assert result["status"] == "checks_failed"
