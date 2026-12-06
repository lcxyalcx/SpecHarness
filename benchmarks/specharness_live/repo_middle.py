"""Fixed, path-guided repository repairs. Run this module with --prepare and --validate."""

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from xml.etree import ElementTree

if __package__:
    from . import repo_cases as upstream
else:
    import repo_cases as upstream

CACHE = upstream.CACHE.parent / "repo-fixtures-middle-v1"


def _spec(base, gold, prompt, module, hidden, regression_filter=None):
    return {
        "revision": base,
        "gold_revision": gold,
        "prompt": prompt,
        "hidden": [f"{module}::{name}" for name in hidden],
        "regression": [module],
        "regression_filter": regression_filter,
    }


# The insertion order is the calibration order and must not depend on model results.
SPECS = {
    "click-3152": _spec(
        "7f7bbe4569ea68e8dabee232eade069ef3310aea",
        "ebcd548d50662bc8fa4f8b9ec7fe13cb8310bfaa",
        "Fix optional-value option handling in src/click/core.py. For an option --level "
        "with is_flag=False, type=int, default=3 and flag_value=8, no option should yield "
        "3, bare --level should yield 8, and --level 12 should yield 12. String options "
        "have the same three modes. Preserve normal required-value options and boolean flags.",
        "test_options.py",
        ["test_flag_value_on_option_with_zero_or_one_args"],
        "optional_value or flag_value",
    ),
    "packaging-1246": _spec(
        "349abfad0688f42eb835ed8a10380d6cbf6940e7",
        "07265129295b4b95b9143b50e3ce4709f31a8c49",
        "Fix normalization of extras in src/packaging/markers.py. For a Marker such as "
        """'(extra == "My_EXTRA" or extra == "Docs") and python_version >= "3"', """
        "str(marker) should show the canonical extra names my-extra and docs, including "
        "inside nested groups. Only literal extra names are normalized. Comparing two "
        "variables, for example 'os_name == extra', must preserve both variable operands. "
        "Evaluation and serialization should agree.",
        "test_markers.py",
        [
            "TestMarker::test_extra_compared_to_variable_not_normalized",
            "TestMarker::test_nested_extra_str_normalization",
        ],
    ),
    "click-2935": _spec(
        "884af5c20fdc95c9c7352df35c37273391464fb9",
        "b7cf06970e40a3144eb963ff34ed7c38934afb40",
        "Fix nested command completion in src/click/shell_completion.py. For a root group "
        "with group 'store', nested group 'local' and leaf 'show', completion after "
        "'store local ' should offer show. Completing '-' at the same level should offer "
        "local's options, and after 'store local show ' it should offer the leaf's options "
        "when requested. Preserve behavior for shallow groups and already completed tokens.",
        "test_shell_completion.py",
        ["test_nested_group"],
    ),
    "packaging-1462": _spec(
        "cd91074b050056e2013c08611370abb4138165e7",
        "a03bde12d560b16b175c336c373040347773ce03",
        "Fix Requirement copying and pickle state in src/packaging/requirements.py. If "
        "req.specifier is SpecifierSet([Specifier('>=1', prereleases=True)]), a shallow "
        "copy, deep copy, or pickle round trip should still admit '1.1rc1' alongside "
        "'1.1', without sharing mutable specifiers. Preserve both the set-level override "
        "and individual True/False/None overrides. The current portable state should "
        "contain the requirement text, set override, and a tuple of per-specifier overrides "
        "in canonical specifier order. Continue accepting historical states. Reject malformed "
        "override types or lengths with TypeError identifying the requirement restore failure.",
        "test_requirements.py",
        [
            "test_requirement_copy_preserves_inner_prereleases",
            "test_pickle_requirement_state",
            "test_pickle_requirement_setstate_rejects_bad_prereleases",
            "test_pickle_requirement_26_4_format_preserves_inner_prereleases",
        ],
        "pickle or copy",
    ),
    "click-3004": _spec(
        "a1235aacb1be55dc66ddcfefbf64dec44b6ab54d",
        "eaf33a957975e7d0943fad8d2b4b905b6bd98cb9",
        "Fix default rendering for enum choices in src/click/core.py. Given an enum Mode "
        "with FAST and SLOW and a Choice(Mode) option defaulting to Mode.FAST with "
        "show_default=True, --help should display [default: FAST]. This should work for "
        "IntEnum and Flag members too. Keep the parameter's configured value unchanged, "
        "preserve ordinary choice formatting, and do not display an unset None default.",
        "test_options.py",
        ["test_choice_default_rendering"],
        "choice or show_default",
    ),
    "packaging-1316": _spec(
        "c4fb81ff6eba16fdd24d50e9d9d002fdbece6dd4",
        "0a85b41e24c9b55b83f05ae696d73e8294a5b094",
        "Fix marker string formatting in src/packaging/markers.py so parsing str(marker) "
        "preserves its boolean meaning. For example, combine python_version < '3.9' with "
        "a doubly parenthesized disjunction of the linux and darwin platform comparisons "
        "using 'and'. Both original and re-parsed marker must be false on Python 3.12 / "
        "darwin. Preserve necessary grouping at any nesting depth while retaining the "
        "formatter's existing canonical output for simple markers.",
        "test_markers.py",
        ["test_str_preserves_nested_group_precedence"],
    ),
    "click-3068": _spec(
        "7d7183604158f064390539d83d4a19a978c6b08a",
        "6a1c0d077311f180b356965914e2de5b9e0fdb44",
        "Fix programmatic command invocation in src/click/core.py. When a callback uses "
        "ctx.invoke(other_command) and that command declares a string option with no "
        "default, its callback must receive None rather than Click's internal sentinel "
        "or a stringified sentinel. Explicit typed defaults must still be converted, a "
        "multiple option without a default must receive (), and explicitly supplied "
        "values must keep precedence.",
        "test_commands.py",
        ["test_other_command_invoke_with_defaults"],
    ),
    "packaging-1332": _spec(
        "9c652e4b4ced3c94f133a1b91c726023f0950b4f",
        "fe18f139c5b3d73cd9fdd9b25f1eda1b6fd7ba15",
        "Fix error normalization in src/packaging/requirements.py. Constructing "
        "Requirement('sample===x,y') should raise InvalidRequirement even when the "
        "requirement parser accepts a fragment that SpecifierSet later rejects. Preserve "
        "the useful invalid-specifier diagnostic identifying 'y'. Invalid strings supplied "
        "to Requirement.__setstate__ should instead raise TypeError identifying the "
        "restore failure. Preserve valid requirements and pre-existing syntax errors.",
        "test_requirements.py",
        [
            "TestRequirementParsing::test_error_when_specifier_set_rejects_parsed_specifier",
            "test_pickle_requirement_setstate_rejects_invalid_string",
        ],
        "error or invalid or pickle",
    ),
}


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    if (
        not upstream.PRETEND.is_file()
        or hashlib.sha256(upstream.PRETEND.read_bytes()).hexdigest() != upstream.PRETEND_HASH
    ):
        raise RuntimeError(
            "Prepare repo_cases.py --prepare first to provide its pinned grading wheel."
        )
    inventory = {}
    for ident, spec in SPECS.items():
        name = ident.split("-")[0]
        mirror = upstream.CACHE / f"{name}.git"
        sha = subprocess.check_output(
            ["git", f"--git-dir={mirror}", "rev-parse", spec["gold_revision"] + "^1"], text=True
        ).strip()
        if sha != spec["revision"]:
            raise ValueError(f"Incorrect upstream parent for {ident}")
        inventory[ident] = {}
        for label, field in (("base", "revision"), ("gold", "gold_revision")):
            revision = spec[field]
            data = upstream._archive(name, revision)
            path = CACHE / ident / label
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                archive.extractall(path)
                inventory[ident][label] = {
                    "revision": revision,
                    "archive_sha256": hashlib.sha256(data).hexdigest(),
                    "files": sum(not entry.is_dir() for entry in archive.infolist()),
                }
    (CACHE / "archives.json").write_text(json.dumps(inventory, indent=2), encoding="utf-8")


def _test(project, work, env, ident, phase):
    work.mkdir(parents=True, exist_ok=True)
    source = CACHE / ident / ("gold" if phase == "hidden" else "base") / "tests"
    shutil.copytree(source, work / "tests", dirs_exist_ok=True)
    (work / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    command = [
        sys.executable,
        "-I",
        "-B",
        "-c",
        upstream._PYTEST,
        str(project.resolve() / "src"),
        str(upstream.PRETEND),
        ident.split("-")[0],
        "-q",
        "-c",
        "pytest.ini",
        "-p",
        "no:cacheprovider",
        "--tb=short",
        "--junitxml=result.xml",
        *("tests/" + node for node in SPECS[ident][phase]),
    ]
    if phase == "regression" and SPECS[ident]["regression_filter"]:
        command.extend(("-k", SPECS[ident]["regression_filter"]))
    report = work / "result.xml"
    report.unlink(missing_ok=True)
    with (work / "pytest.stdout").open("wb") as out, (work / "pytest.stderr").open("wb") as err:
        done = subprocess.run(
            command,
            cwd=work,
            env={**env, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
            stdout=out,
            stderr=err,
            timeout=120,
        )
    items = ElementTree.parse(report).findall(".//testcase") if report.is_file() else []
    skipped = sum(item.find("skipped") is not None for item in items)
    failed = sum(item.find("failure") is not None for item in items)
    errors = sum(item.find("error") is not None for item in items)
    run = len(items) - skipped
    passed = run - failed - errors
    return {
        "run": run,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "ok": done.returncode == 0 and run > 0 and run == passed,
    }


def grade(project, checks, env, *, ident):
    results = {
        phase: _test(project, checks / phase, env, ident, phase)
        for phase in ("hidden", "regression")
    }
    return {**results, "full_suite": False}


def load_cases():
    records = json.loads((CACHE / "archives.json").read_text("utf-8"))
    cases = {}
    for ident, spec in SPECS.items():
        repo, pr = ident.split("-")
        record = records[ident]
        for key, field in (("base", "revision"), ("gold", "gold_revision")):
            if record[key]["revision"] != spec[field]:
                raise ValueError(f"Unexpected {key} revision for {ident}. Run --prepare.")
        base = CACHE / ident / "base"
        cases[ident] = {
            **spec,
            "checkout": base,
            "repo_dir": base,
            "grade": partial(grade, ident=ident),
            "url": f"https://github.com/{upstream.REPOS[repo]}/pull/{pr}",
            "archive_sha256": record["base"]["archive_sha256"],
        }
    return cases


def validate():
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC", "PATHEXT"}
    }

    def run(pair):
        ident, label = pair
        result = grade(
            CACHE / ident / label, CACHE / "validation" / ident / label, env, ident=ident
        )
        return ident, label, result

    evidence = {ident: {} for ident in SPECS}
    pairs = [(ident, label) for ident in SPECS for label in ("base", "gold")]
    with ThreadPoolExecutor(max_workers=4) as workers:
        for ident, label, result in workers.map(run, pairs):
            evidence[ident][label] = result
            print(ident, label, json.dumps(result), flush=True)
            (CACHE / "validation.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    for ident, pair in evidence.items():
        for label, r in pair.items():
            if (
                not r["regression"]["ok"]
                or r["hidden"]["errors"]
                or r["hidden"]["ok"] != (label == "gold")
                or (label == "base" and not r["hidden"]["failed"])
            ):
                raise RuntimeError(f"Fixture failed the base-red/gold-green check: {ident}/{label}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.validate:
        validate()
