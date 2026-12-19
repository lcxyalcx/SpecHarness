"""Synthetic projects, fixed candidate programs and external test vectors for coverage v1."""

from delivery_cases import CASES as ORIGINAL
from delivery_cases import HIDDEN as ORIGINAL_HIDDEN
from delivery_cases import Case

ARMS = {"C": "independent", "D": "compare", "E": "coverage", "F": "adaptive"}

# C/D receive the first witness. E/F also receive the second. F can ask for a
# fresh counterexample only after a green baseline. None is derived from HIDDEN.
EXTRA = {
    "csv-gap": (",,b", ["", "", "b"]),
    "pages": (1, 1),
    "adult": (16, False),
    "port-ceiling": (65537, False),
    "spaces": ("x  \n", "x  "),
    "deduplicate": ([2, 1, 2], [2, 1]),
    "clamp-regression": (17, 17),
    "preserve": (" Apple  ", "apple"),
    "cap-percent": (-2, 0),
    "triple": (-5, -15),
    "deny-edit": (-1, -2),
    "stop-edit": (-1, -2),
}
COUNTER = {"port-ceiling": (65536, False), "cap-percent": (101, 100)}


def fixture(goal, original, attempts, smoke, first, second, hidden, counter=None):
    return Case(goal, original, attempts, smoke, first, first), second, hidden, counter


NEW = {
    "days": fixture(
        "Accept day numbers 1 through 31 inclusive, reject other integers.",
        "0 <= value <= 31",
        ("0 < value < 31", "1 <= value <= 31"),
        (10, True),
        (0, False),
        (31, True),
        [(0, False), (1, True), (-3, False), (31, True), (32, False)],
    ),
    "whole-hours": fixture(
        "Round nonnegative minutes up to whole hours, including zero.",
        "value // 60",
        ("value // 60 + int(value > 0)", "(value + 59) // 60"),
        (0, 0),
        (1, 1),
        (60, 1),
        [(180, 3), (119, 2), (120, 2)],
    ),
    "remove-prefix": fixture(
        "Remove exactly one leading 'a' if present, keeping subsequent letters.",
        "value",
        ("value.lstrip('a')", "value.removeprefix('a')"),
        ("xyz", "xyz"),
        ("ab", "b"),
        ("aa", "a"),
        [("aac", "ac"), ("ba", "ba"), ("", "")],
    ),
    "truncate": fixture(
        "Return at most the first four characters without dropping short input.",
        "value[:3]",
        ("value[:4]",),
        ("ok", "ok"),
        ("abcdef", "abcd"),
        ("abc", "abc"),
        [("12345", "1234"), ("", "")],
    ),
    "dozen": fixture(
        "Charge one unit per complete dozen for nonnegative quantities.",
        "(value + 11) // 12",
        ("value // 12",),
        (24, 2),
        (12, 1),
        (0, 0),
        [(11, 0), (25, 2)],
        (13, 1),
    ),
    "extension": fixture(
        "Take text after the last dot, returning the empty string when no dot occurs.",
        "value.split('.')[-1]",
        ("value.rsplit('.', 1)[-1]", "value.rpartition('.')[2]"),
        ("a.b", "b"),
        ("a.b.c", "c"),
        ("x.", ""),
        [("file", ""), ("x.y.z", "z")],
        ("abc", ""),
    ),
    "minimum": fixture(
        "Return the smaller of the integer and ten, preserving negative values.",
        "max(value, 10)",
        ("min(abs(value), 10)", "min(value, 10)"),
        (10, 10),
        (25, 10),
        (-1, -1),
        [(-5, -5), (3, 3), (14, 10)],
    ),
    "strip-crlf": fixture(
        "Remove exactly one terminal CRLF pair, preserving standalone LF.",
        "value",
        ("value.rstrip('\\r\\n')", "value.removesuffix('\\r\\n')"),
        ("a", "a"),
        ("b\r\n", "b"),
        ("c\n", "c\n"),
        [("x\r\n\r\n", "x\r\n"), ("y\n", "y\n")],
    ),
    "last-two": fixture(
        "Return the last two elements in original order for any integer list.",
        "value[:2]",
        ("value[-2:]",),
        ([1], [1]),
        ([1, 2], [1, 2]),
        ([3, 1, 2], [1, 2]),
        [([], []), ([1, 5, 4, 3], [4, 3])],
    ),
    "contains-space": fixture(
        "Return true only when a literal ASCII space occurs in the string.",
        "bool(value.strip() != value)",
        ("' ' in value.strip()", "' ' in value"),
        ("x", False),
        ("x y", True),
        (" ", True),
        [("  x", True), ("\t", False)],
    ),
    "sign": fixture(
        "Return minus one, zero or one according to the sign of the integer.",
        "1 if value > 0 else -1",
        ("1 if value >= 0 else -1", "(value > 0) - (value < 0)"),
        (5, 1),
        (-1, -1),
        (1, 1),
        [(0, 0), (-10, -1), (33, 1)],
        (0, 0),
    ),
    "threshold": fixture(
        "A nonnegative order earns one credit for each complete block of 50.",
        "value // 100",
        ("int(value >= 50)",),
        (0, 0),
        (50, 1),
        (49, 0),
        [(125, 2), (300, 6), (79, 1)],
    ),
    "ends": fixture(
        "Is a nonempty string the same when reversed? An empty string returns false.",
        "value == value[::-1]",
        ("len(value) > 1 and value == value[::-1]", "bool(value) and value == value[::-1]"),
        ("aba", True),
        ("", False),
        ("a", True),
        [("", False), ("z", True), ("ab", False), ("abba", True)],
    ),
    "separator-count": fixture(
        "Count semicolons, including repeated and terminal separators.",
        "int(';' in value)",
        ("len(value.strip(';').split(';')) - 1", "value.count(';')"),
        ("", 0),
        ("a;;b", 2),
        (";", 1),
        [("a;;b;", 3), (";a", 1)],
    ),
    "safe-head": fixture(
        "Return the first integer of a list or minus one on an empty list.",
        "value[0] if value else 0",
        ("value[0] if value else -1",),
        ([3], 3),
        ([5, 2], 5),
        ([0], 0),
        [([], -1), ([-2, 3], -2)],
        ([], -1),
    ),
    "temperature": fixture(
        "Convert integer Celsius to Fahrenheit using nine fifths plus 32.",
        "value + 32",
        ("value * 2 + 32", "value * 9 / 5 + 32"),
        (0, 32),
        (100, 212),
        (-40, -40),
        [(5, 41), (-20, -4)],
    ),
    "quote": fixture(
        "Remove paired outer double quotes only for strings at least two characters long.",
        "value",
        ("value.strip(chr(34))",),
        ("x", "x"),
        ('"x"', "x"),
        ('"x', '"x'),
        [('x"', 'x"'), ('""x""', '"x"')],
    ),
    "active": fixture(
        "Match 'yes' ignoring ASCII case and surrounding whitespace.",
        "value == 'yes'",
        ("value.lower() == 'yes'", "value.strip().lower() == 'yes'"),
        ("no", False),
        ("YES", True),
        (" yEs ", True),
        [("\tYes", True), ("yesterday", False)],
    ),
    "floor-zero": fixture(
        "Map negative integers to zero, keeping other integers unchanged.",
        "abs(value)",
        ("max(0, value)",),
        (5, 5),
        (2, 2),
        (0, 0),
        [(-25, 0), (123, 123)],
        (9, 9),
    ),
    "without-first": fixture(
        "Drop just the first element of a list. Keep later duplicates.",
        "value",
        ("value[1:]",),
        ([], []),
        ([3], []),
        ([1, 1], [1]),
        [([1, 3, 5], [3, 5]), ([2, 2, 2], [2, 2])],
    ),
}
CASES = {**ORIGINAL, **{cid: item[0] for cid, item in NEW.items()}}
HIDDEN = {**ORIGINAL_HIDDEN, **{cid: item[2] for cid, item in NEW.items()}}
EXTRA.update({cid: item[1] for cid, item in NEW.items()})
COUNTER.update({cid: item[3] for cid, item in NEW.items() if item[3]})
