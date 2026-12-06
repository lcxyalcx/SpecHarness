"""Paired real-repository tasks. Prepare immutable sources with python repo_cases.py --prepare."""

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from functools import partial
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree

CACHE = Path(__file__).resolve().parents[2] / "outputs" / "repo-fixtures-public-v1"
PRETEND = CACHE / "pretend-1.0.9-py2.py3-none-any.whl"
PRETEND_HASH = "e389b12b7073604be67845dbe32bf8297360ad9a609b24846fe15d86e0b7dc01"
REPOS = {"click": "pallets/click", "packaging": "pypa/packaging"}
SPECS = {
    "click-3058": {
        "revision": "16fe802a3f96c4c8fa3cd382f1a7577fda0c5321",
        "gold_revision": "36deba8a95a2585de1a2aa4475b7f054f52830ac",
        "prompt": (
            "Resources registered with Click Context.with_resource lose the exception when "
            "a context scope exits. Make cleanup behave like nested Python context managers: "
            "pass exception information to the innermost resource, allow it to suppress the "
            "exception, and propagate the resulting exception state through the remaining "
            "resources. Preserve ordinary cleanup, explicitly closed contexts and scope nesting."
        ),
        "hidden": [
            "test_context.py::test_with_resource_exception",
            "test_context.py::test_with_resource_nested_exception",
        ],
        "regression": ["test_context.py"],
    },
    "click-3079": {
        "revision": "2ed395b0b5ac4d56553ff715335f456f812cdc78",
        "gold_revision": "27aaed3fe5bcd6adedd6e91de234914af9859cf1",
        "prompt": (
            "Click can lose a configured default when two flag options assign different "
            "flag values to the same callback parameter. With --red/--green sharing color, "
            "the one marked default should supply the no-argument value whichever decorator "
            "comes first. An explicitly passed flag must win. Preserve the distinction between "
            "a missing default and an explicit None while retaining the public callback behavior."
        ),
        "hidden": ["test_defaults.py::test_shared_param_prefers_first_default"],
        "regression": ["test_defaults.py"],
    },
    "packaging-1257": {
        "revision": "d2ac6ba3f819cb5c81d79f4820db205d6f8bc126",
        "gold_revision": "e7f0351352783a8a2f17f8fe15d8504f604468eb",
        "prompt": (
            "Fix post-release boundaries in PEP 440 specifier-set intersections. The exclusive "
            "comparison >V excludes all post-releases of V when V is a final release. "
            "Intersecting with !=V.postN must not admit sibling post-releases or their "
            "development releases. Likewise >V,<=V.postN admits no version. Membership, "
            "filtering and is_unsatisfiable must agree, including with epochs and other release "
            "numbers. Preserve existing valid comparisons and prerelease handling."
        ),
        "hidden": [
            "test_specifiers.py::TestSpecifierSet::test_contains_post_release_boundary_intersection",
            "test_specifiers.py::TestSpecifierSet::test_filter_post_release_boundary_intersection",
            "test_specifiers.py::TestIsUnsatisfiable::test_post_release_boundary_unsatisfiable",
        ],
        "regression": ["test_specifiers.py"],
    },
    "packaging-1171": {
        "revision": "823b44ed1f904084a77ae3adf0ef130af6365f84",
        "gold_revision": "48a8a069805291186522de3eff73ea80a8ca96ad",
        "prompt": (
            "Make Requirement, Marker and marker parser nodes stable across pickle round trips. "
            "Store their textual representation (a node stores its value), and restore older "
            "state layouts from packaging 25.0 and 26.0, including plain instance dictionaries "
            "and (None, slot_dict) state. Preserve marker evaluation and requirement semantics, "
            "including nested markers and specifiers. Reject malformed or unparseable states "
            "with TypeError and an explanation identifying the object that cannot be restored. "
            "Follow the existing version/specifier pickle conventions."
        ),
        "hidden": ["test_markers.py", "test_requirements.py"],
        "hidden_k": "pickle_marker or pickle_node or pickle_requirement",
        "regression": ["test_markers.py", "test_requirements.py"],
    },
    "click-2956": {
        "revision": "5c1239b0116b66492cdd0848144ab3c78a04495a",
        "gold_revision": "565f36d5bc4a15d304337b749e113fb4477b1843",
        "prompt": (
            "Make Click flag activation consistent across the command line, declared defaults "
            "and environment variables. Recognize true/false, t/f, yes/no, y/n, on/off and "
            "1/0 case-insensitively with surrounding whitespace; empty or missing means inactive. "
            "A non-boolean flag_value can also be activated by an exact envvar match, with "
            "other unrecognized strings inactive. Invalid boolean values for boolean flags "
            "should produce a clear parameter error. Respect explicit flag types, distinguish "
            "a non-boolean flag from a boolean one, and use its configured flag_value only "
            "when active. Keep typed/default values and paired boolean flags working."
        ),
        "hidden": [
            "test_options.py::test_boolean_envvar_normalization",
            "test_options.py::test_boolean_envvar_bad_values",
            "test_options.py::test_flag_value_and_default",
            "test_options.py::test_invalid_flag_definition",
            "test_options.py::test_envvar_flag_value",
            "test_options.py::test_bool_flag_auto_detection",
        ],
        "regression": ["test_defaults.py", "test_commands.py"],
    },
}


def _archive(repo, revision):
    return subprocess.check_output(
        ["git", f"--git-dir={CACHE / (repo + '.git')}", "archive", "--format=zip", revision]
    )


def prepare():
    """Fetch public repositories only here; study loading and grading are offline."""
    CACHE.mkdir(parents=True, exist_ok=True)
    if not PRETEND.is_file():
        url = (
            "https://files.pythonhosted.org/packages/49/1f/"
            "3d4f0579913edd3ad5b23ad52fcc42531cb736ad52af2ba6c057da8785b6/" + PRETEND.name
        )
        with urlopen(url, timeout=30) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != PRETEND_HASH:
            raise ValueError("Unexpected upstream pretend wheel")
        PRETEND.write_bytes(data)
    if hashlib.sha256(PRETEND.read_bytes()).hexdigest() != PRETEND_HASH:
        raise ValueError("Invalid cached pretend wheel")
    for name, path in REPOS.items():
        mirror = CACHE / f"{name}.git"
        if not mirror.is_dir():
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--bare",
                    "--single-branch",
                    "--no-tags",
                    f"https://github.com/{path}.git",
                    str(mirror),
                ],
                check=True,
            )
    inventory = {}
    for ident, spec in SPECS.items():
        name = ident.split("-")[0]
        mirror = CACHE / f"{name}.git"
        parent = subprocess.check_output(
            ["git", f"--git-dir={mirror}", "rev-parse", spec["gold_revision"] + "^1"], text=True
        ).strip()
        assert parent == spec["revision"]
        inventory[ident] = {}
        for label, field in (("base", "revision"), ("gold", "gold_revision")):
            data = _archive(name, spec[field])
            dest = CACHE / ident / label
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                archive.extractall(dest)
                inventory[ident][label] = {
                    "revision": spec[field],
                    "archive_sha256": hashlib.sha256(data).hexdigest(),
                    "files": sum(not info.is_dir() for info in archive.infolist()),
                }
    (CACHE / "archives.json").write_text(json.dumps(inventory, indent=2), encoding="utf-8")


_PYTEST = """
import importlib, pathlib, sys
src, wheel, name, *args = sys.argv[1:]
sys.path[:0] = [src, wheel]
assert pathlib.Path(importlib.import_module(name).__file__).resolve().is_relative_to(
    pathlib.Path(src).resolve()
)
import pytest
raise SystemExit(pytest.main(args))
"""


def _test(project, checks, env, ident, phase):
    spec = SPECS[ident]
    folder = checks / phase
    folder.mkdir(parents=True, exist_ok=True)
    fixture = CACHE / ident / ("gold" if phase == "hidden" else "base") / "tests"
    shutil.copytree(fixture, folder / "tests", dirs_exist_ok=True)
    (folder / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    report = folder / "result.xml"
    argv = [
        sys.executable,
        "-I",
        "-B",
        "-c",
        _PYTEST,
        str(project.resolve() / "src"),
        str(PRETEND),
        ident.split("-")[0],
        "-q",
        "-c",
        "pytest.ini",
        "-p",
        "no:cacheprovider",
        "--tb=short",
        "--junitxml=result.xml",
        *("tests/" + path for path in spec[phase]),
    ]
    if phase == "hidden" and "hidden_k" in spec:
        argv.extend(("-k", spec["hidden_k"]))
    with (folder / "pytest.stdout").open("wb") as out, (folder / "pytest.stderr").open("wb") as err:
        result = subprocess.run(
            argv,
            cwd=folder,
            env={**env, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
            stdout=out,
            stderr=err,
            timeout=120,
            check=False,
        )
    rows = ElementTree.parse(report).findall(".//testcase") if report.is_file() else []
    skipped = sum(row.find("skipped") is not None for row in rows)
    failed = sum(row.find("failure") is not None for row in rows)
    errors = sum(row.find("error") is not None for row in rows)
    run = len(rows) - skipped
    passed = run - failed - errors
    return {
        "run": run,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "ok": result.returncode == 0 and run > 0 and passed == run,
    }


def grade(project, checks, env, *, ident):
    result = {
        phase: _test(project, checks, env, ident, phase) for phase in ("hidden", "regression")
    }
    return {**result, "full_suite": False}


def load_cases():
    inventory = json.loads((CACHE / "archives.json").read_text(encoding="utf-8"))
    cases = {}
    for ident, spec in SPECS.items():
        name, pr = ident.split("-")
        checkout = CACHE / ident / "base"
        for label, field in (("base", "revision"), ("gold", "gold_revision")):
            if inventory[ident][label]["revision"] != spec[field]:
                raise ValueError(f"Incorrect {label} archive for {ident}; run --prepare")
        cases[ident] = {
            **spec,
            "repo_dir": checkout,
            "checkout": checkout,
            "url": f"https://github.com/{REPOS[name]}/pull/{pr}",
            "archive_sha256": inventory[ident]["base"]["archive_sha256"],
            "grade": partial(grade, ident=ident),
        }
    return cases


def validate():
    evidence = {}
    for ident, case in load_cases().items():
        evidence[ident] = {}
        for label in ("base", "gold"):
            project = CACHE / ident / label
            check = CACHE / "validation" / ident / label
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper()
                in {
                    "PATH",
                    "SYSTEMROOT",
                    "WINDIR",
                    "TEMP",
                    "TMP",
                    "COMSPEC",
                    "PATHEXT",
                }
            }
            result = case["grade"](project, check, env)
            evidence[ident][label] = result
            print(ident, label, json.dumps(result), flush=True)
            (CACHE / "validation.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
            assert result["regression"]["ok"] and result["hidden"]["errors"] == 0, (ident, label)
            assert result["hidden"]["ok"] == (label == "gold"), (ident, label)
            if label == "base":
                assert result["hidden"]["failed"] > 0, ident


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.validate:
        validate()
