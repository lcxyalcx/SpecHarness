"""Disjoint reserve cohort using the frozen first cohort's archive and grading protocol."""

import argparse
import importlib.util
from pathlib import Path


def _runner():
    # The preregistered runner binds its cohort and cache at module scope. A separate
    # module instance lets both cohorts grade concurrently without modifying either.
    module_name = f"{__package__}._reserve_runtime" if __package__ else "_reserve_runtime"
    source = importlib.util.spec_from_file_location(
        module_name, Path(__file__).with_name("repo_middle.py")
    )
    if source is None or source.loader is None:
        raise ImportError("Could not load the frozen repository grading protocol")
    module = importlib.util.module_from_spec(source)
    source.loader.exec_module(module)
    return module


runner = _runner()
runner.CACHE = runner.CACHE.with_name("repo-fixtures-middle-reserve-v1")
spec = runner._spec

SPECS = {
    "click-2800": spec(
        "d8763b93021c416549b5f8b4b5497234619410db",
        "0ef55fda47bb3d0dece21197d81d8d72a4250e73",
        "Fix resource cleanup during shell completion in src/click/shell_completion.py "
        "and the cooperating Context lifecycle in src/click/core.py. A Click group has "
        "a --config-file default pointing to a real file and uses click.File('r'). "
        "Requesting completions without executing the command must not leak the open file "
        "or emit a ResourceWarning. Completion must still see live resources and contexts "
        "while resolving nested groups and generating candidates, then close what it opened.",
        "test_shell_completion.py",
        ["test_files_closed"],
    ),
    "packaging-1411": spec(
        "d17cfaf0b77a5690f03087359e7c8d665a3c728d",
        "959bb79c06cb883bf1ecd1ddc94a079294907e0f",
        "Fix multi-error handling in src/packaging/dependency_groups.py. A requested root "
        "includes groups bad and wrapper; bad contains an invalid requirement and wrapper "
        "includes another group with a different invalid requirement. Collect both errors "
        "in traversal order. If two paths reach the same invalid group in a diamond, "
        "report that group's error only once. Preserve successful resolution, existing "
        "cycle handling and normal cached lookups.",
        "test_dependency_groups.py",
        [
            "test_diamond_shaped_dependencies_result_in_one_error",
            "test_error_in_later_sibling_include_is_collected",
        ],
        "not test_expand_contract_model_only_does_inner_lookup_once",
    ),
    "click-3364": spec(
        "8a2b48901a08b3d2ec3a9bbd151948a9765368c6",
        "c8da1fcc2cb4523c1fb5bef7f0ca82394dde1efd",
        "Fix string defaults from Context.default_map for multi-value options in "
        "src/click/core.py. With a --point option of nargs=2 and type=int, a default_map "
        "entry {'point': '8 13'} should yield (8, 13), as the same string from an "
        "environment variable would. Honor a compound tuple type as well. A tuple/list "
        "already supplied in the map stays structured, explicit command-line arguments "
        "take precedence, and a single-value string must not be split.",
        "test_defaults.py",
        ["test_default_map_nargs"],
    ),
    "packaging-1295": spec(
        "dec2caffa063d77dd40627fd9baf7a0f9cff227a",
        "d2fa92384821919d48eab89bae087b950637d52a",
        "Fix union semantics in src/packaging/ranges.py. Construct a VersionRange from "
        "a specifier such as >=1.0a1, which opts in to prereleases automatically. Union it "
        "with VersionRange.full() in either operand order. Filtering ['1.3', '1.5a1'] "
        "through either union should retain both versions. Preserve the computed prerelease "
        "policy when algebraic simplifications produce a full range, and keep explicit "
        "overrides and other set operations working.",
        "test_ranges.py",
        ["TestSetAlgebra::test_union_full_preserves_autodetected_prerelease_policy"],
    ),
    "click-3678": spec(
        "8c1a0a7abbc1c36f70d1f65f3604acc46c5ce6ab",
        "b67832c2167e5b0ff6764a8c04a0a9087e697b5a",
        "Fix collisions between Click's generated help option and user parameters in "
        "src/click/core.py. For a command with a positional argument named help, passing "
        "a value should call the callback with that value and --help should still display "
        "help. Cover custom help flags and aliases. Use _click_default_help as the generated "
        "option's reserved internal name, warn if a user parameter takes it, and preserve "
        "an explicitly declared option that owns the public --help flag. A positional "
        "argument and option sharing a destination should warn, while the supported case "
        "of several options targeting one destination should remain quiet.",
        "test_basic.py",
        [
            "test_param_named_help",
            "test_param_squatting_help_option_name",
            "test_option_reusing_help_flag",
        ],
        "help or default or flag",
    ),
    "packaging-1124": spec(
        "e9385363dcbdc4494cd1b2438e1f945b42a49422",
        "69307a312b3e4a3d989fd46abc6cbc0acf70adba",
        "Fix arbitrary equality (===) in src/packaging/specifiers.py. This operator "
        "compares literal version text case-insensitively. For example, '1.01' should "
        "match ===1.01 and not ===1.1, while Version('1.01') has already normalized to "
        "'1.1' and behaves accordingly. Specifier.contains, Specifier.filter and "
        "SpecifierSet.contains should agree, including when === is combined with ordinary "
        "PEP 440 constraints. Preserve the original objects yielded by filter and the "
        "existing behavior of ordered/normalized comparisons.",
        "test_specifiers.py",
        [
            "TestSpecifier::test_arbitrary_equality_normalization",
            "TestSpecifier::test_specifier_filter_arbitrary_equality_normalization",
            "TestSpecifierSet::test_contains_arbitrary_equality_normalization",
        ],
        "arbitrary or equivalent or equality",
    ),
}
SPECS["click-3678"]["hidden"].extend(
    [
        "test_options.py::test_argument_sharing_param_name_warning",
        "test_options.py::test_options_sharing_name_no_warning",
    ]
)
SPECS["click-3678"]["regression"].append("test_options.py")
runner.SPECS = SPECS
CACHE = runner.CACHE
load_cases = runner.load_cases
prepare = runner.prepare
validate = runner.validate


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.validate:
        validate()
