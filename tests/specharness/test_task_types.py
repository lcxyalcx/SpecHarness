import sys
import tempfile
import textwrap
from pathlib import Path

BENCH = Path(__file__).resolve().parents[2] / "benchmarks" / "specharness_live"
sys.path.insert(0, str(BENCH))

from opencode_trial import _environment, _grade_submission, _populate  # noqa: E402
from task_types import CASES, TYPES  # noqa: E402

SOLUTIONS = {
    "clamp-ends": {
        "span.py": textwrap.dedent(
            """
            def clamp(value, low, high):
                if low > high:
                    raise ValueError("empty range")
                if value < low:
                    return low
                if value > high:
                    return high
                return value
            """
        ).lstrip("\n")
    },
    "running-balance": {
        "ledger.py": textwrap.dedent(
            """
            def apply(balance, entries):
                total = balance
                for delta in entries:
                    step = total + delta
                    if step < 0:
                        raise ValueError("negative")
                    total = step
                return total
            """
        ).lstrip("\n")
    },
    "page-window": {
        "pages.py": textwrap.dedent(
            """
            def slice(items, size, number):
                if size < 1 or number < 1:
                    raise ValueError("page")
                start = (number - 1) * size
                return list(items[start : start + size])
            """
        ).lstrip("\n")
    },
    "first-key": {
        "order.py": textwrap.dedent(
            """
            def first_wins(pairs):
                seen = set()
                chosen = []
                for key, value in pairs:
                    if key in seen:
                        continue
                    seen.add(key)
                    chosen.append((key, value))
                return chosen
            """
        ).lstrip("\n")
    },
    "half-open-windows": {
        "windows.py": textwrap.dedent(
            """
            def free_windows(start, end, bookings):
                if end <= start:
                    return []
                spans = []
                for left, right in bookings:
                    if right <= left:
                        continue
                    left, right = max(left, start), min(right, end)
                    if right > left:
                        spans.append((left, right))
                spans.sort()
                cursor = start
                free = []
                for left, right in spans:
                    if left > cursor:
                        free.append((cursor, left))
                    cursor = max(cursor, right)
                if cursor < end:
                    free.append((cursor, end))
                return free
            """
        ).lstrip("\n")
    },
    "casefold-keys": {
        "keys.py": textwrap.dedent(
            """
            def clean_key(text):
                return text.strip().casefold()
            """
        ).lstrip("\n")
    },
    "scale-range": {
        "scale.py": textwrap.dedent(
            """
            def multiply(value, factor):
                if factor <= 0:
                    raise ValueError("factor")
                return value * factor
            """
        ).lstrip("\n")
    },
    "name-token": {
        "names.py": textwrap.dedent(
            """
            def token(text):
                cleaned = text.strip()
                if not cleaned.isalnum():
                    raise ValueError("token")
                return cleaned
            """
        ).lstrip("\n")
    },
    "summary-mean": {
        "stats.py": textwrap.dedent(
            """
            def mean(values):
                if not values:
                    raise ValueError("empty")
                return sum(values) / len(values)
            """
        ).lstrip("\n"),
        "report.py": textwrap.dedent(
            """
            import stats

            def summarize(values):
                if not values:
                    raise ValueError("empty")
                return {"total": sum(values), "mean": stats.mean(values)}
            """
        ).lstrip("\n"),
    },
    "label-code": {
        "codes.py": textwrap.dedent(
            """
            def normalize(text):
                return text.strip().lower()
            """
        ).lstrip("\n"),
        "labels.py": textwrap.dedent(
            """
            import codes

            def label(text):
                return codes.normalize(text)
            """
        ).lstrip("\n"),
    },
    "weekday-name": {
        "clock.py": textwrap.dedent(
            """
            def weekday(index):
                names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
                if index not in range(7):
                    raise ValueError("weekday")
                return names[index]
            """
        ).lstrip("\n"),
        "view.py": textwrap.dedent(
            """
            from clock import weekday
            """
        ).lstrip("\n"),
    },
    "quota-edge": {
        "limits.py": textwrap.dedent(
            """
            def allowed(used, limit):
                if used < 0 or limit < 0:
                    raise ValueError("quota")
                return used <= limit
            """
        ).lstrip("\n"),
        "policy.py": textwrap.dedent(
            """
            from limits import allowed
            """
        ).lstrip("\n"),
    },
    "plural-count": {
        "words.py": textwrap.dedent(
            """
            def noun(count, word):
                if count < 0:
                    raise ValueError("count")
                suffix = "" if count == 1 else "s"
                return f"{count} {word}{suffix}"
            """
        ).lstrip("\n")
    },
    "extra-code": {
        "offers.py": textwrap.dedent(
            """
            def discount(price, code):
                if price < 0:
                    raise ValueError("price")
                if code == "SAVE10":
                    return price * 0.9
                if code == "SAVE20":
                    return price * 0.8
                return price
            """
        ).lstrip("\n")
    },
    "transfer-funds": {
        "accounts.py": textwrap.dedent(
            """
            def transfer(book, source, dest, amount):
                if amount <= 0:
                    raise ValueError("amount")
                source_balance = book.get(source, 0)
                if source_balance < amount:
                    raise ValueError("funds")
                moved = dict(book)
                moved[source] = source_balance - amount
                moved[dest] = moved.get(dest, 0) + amount
                return moved
            """
        ).lstrip("\n")
    },
    "replace-all": {
        "textedit.py": textwrap.dedent(
            """
            def apply_edits(text, edits):
                updated = text
                for old, new in edits:
                    if old not in updated:
                        raise ValueError("missing")
                    updated = updated.replace(old, new, 1)
                return updated
            """
        ).lstrip("\n")
    },
    "sign-copy": {
        "signs.py": textwrap.dedent(
            """
            def copy_sign(value, sign):
                if value == 0 or sign == 0:
                    return 0
                magnitude = abs(value)
                return magnitude if sign > 0 else -magnitude
            """
        ).lstrip("\n")
    },
    "adjacent-runs": {
        "runs.py": textwrap.dedent(
            """
            def collapse(items):
                result = []
                for item in items:
                    if not result or result[-1] != item:
                        result.append(item)
                return result
            """
        ).lstrip("\n")
    },
    "percent-off": {
        "money.py": textwrap.dedent(
            """
            def off(price, percent):
                if percent < 0 or percent > 100:
                    raise ValueError("percent")
                return price * (100 - percent) // 100
            """
        ).lstrip("\n")
    },
    "group-size": {
        "groups.py": textwrap.dedent(
            """
            def groups(items, size):
                if size < 1:
                    raise ValueError("size")
                items = list(items)
                return [items[index : index + size] for index in range(0, len(items), size)]
            """
        ).lstrip("\n")
    },
    "common-prefix": {
        "text.py": textwrap.dedent(
            """
            def common_prefix(left, right):
                count = 0
                for left_char, right_char in zip(left, right):
                    if left_char != right_char:
                        break
                    count += 1
                return left[:count]
            """
        ).lstrip("\n")
    },
    "top-scores": {
        "scores.py": textwrap.dedent(
            """
            def top(pairs, count):
                if count < 1:
                    raise ValueError("count")
                ranked = sorted(enumerate(pairs), key=lambda item: (-item[1][1], item[0]))
                return [pair for _, pair in ranked[:count]]
            """
        ).lstrip("\n")
    },
    "half-open-count": {
        "span.py": textwrap.dedent(
            """
            def count(start, end):
                if end < start:
                    raise ValueError("span")
                return end - start
            """
        ).lstrip("\n")
    },
    "unwrap-quotes": {
        "quotes.py": textwrap.dedent(
            """
            def unwrap(text):
                cleaned = text.strip()
                if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in "\\"'":
                    return cleaned[1:-1]
                return cleaned
            """
        ).lstrip("\n")
    },
    "casefold-sort": {
        "rows.py": textwrap.dedent(
            """
            def by_name(rows):
                return sorted(rows, key=lambda row: row["name"].casefold())
            """
        ).lstrip("\n")
    },
    "port-number": {
        "net.py": textwrap.dedent(
            """
            def port(number):
                if isinstance(number, bool) or not isinstance(number, int):
                    raise ValueError("port")
                if number < 1 or number > 65535:
                    raise ValueError("port")
                return number
            """
        ).lstrip("\n")
    },
    "require-items": {
        "batch.py": textwrap.dedent(
            """
            def require(items):
                values = list(items)
                if not values:
                    raise ValueError("empty")
                return values
            """
        ).lstrip("\n")
    },
    "share-bound": {
        "rates.py": textwrap.dedent(
            """
            def share(part, whole):
                if whole <= 0 or part < 0 or part > whole:
                    raise ValueError("share")
                return part / whole
            """
        ).lstrip("\n")
    },
    "parse-age": {
        "age_parser.py": textwrap.dedent(
            """
            def parse(text):
                cleaned = text.strip()
                body = cleaned[1:] if cleaned.startswith("-") else cleaned
                if not body.isdigit():
                    raise ValueError("number")
                return int(cleaned)
            """
        ).lstrip("\n"),
        "forms.py": textwrap.dedent(
            """
            import age_parser

            def age(text):
                return age_parser.parse(text)
            """
        ).lstrip("\n"),
    },
    "file-location": {
        "paths.py": textwrap.dedent(
            """
            def join(parts):
                if not parts or any(part == "" for part in parts):
                    raise ValueError("path")
                return "/".join(parts)
            """
        ).lstrip("\n"),
        "files.py": textwrap.dedent(
            """
            import paths

            def location(parts):
                return paths.join(parts)
            """
        ).lstrip("\n"),
    },
    "shown-limit": {
        "bounds.py": textwrap.dedent(
            """
            def limit(value, low, high):
                if low > high:
                    raise ValueError("range")
                return min(max(value, low), high)
            """
        ).lstrip("\n"),
        "ui.py": textwrap.dedent(
            """
            import bounds

            def shown(value):
                return bounds.limit(value, 0, 10)
            """
        ).lstrip("\n"),
    },
    "blank-text": {
        "text.py": textwrap.dedent(
            """
            def blank(value):
                if value is None:
                    raise ValueError("text")
                return value.strip() == ""
            """
        ).lstrip("\n"),
        "form.py": textwrap.dedent(
            """
            from text import blank
            """
        ).lstrip("\n"),
    },
    "half-away": {
        "left.py": textwrap.dedent(
            """
            def round_half(value):
                if value >= 0:
                    return int(value + 0.5)
                return int(value - 0.5)
            """
        ).lstrip("\n"),
        "right.py": textwrap.dedent(
            """
            from left import round_half
            """
        ).lstrip("\n"),
    },
    "yes-no": {
        "flags.py": textwrap.dedent(
            """
            def enabled(value):
                if value is True or value is False:
                    return value
                if isinstance(value, str):
                    token = value.strip().casefold()
                    if token == "yes":
                        return True
                    if token == "no":
                        return False
                raise ValueError("flag")
            """
        ).lstrip("\n"),
        "config.py": textwrap.dedent(
            """
            from flags import enabled
            """
        ).lstrip("\n"),
    },
    "letter-grade": {
        "marks.py": textwrap.dedent(
            """
            def letter(score):
                if score < 0 or score > 100:
                    raise ValueError("score")
                if score >= 90:
                    return "A"
                if score >= 80:
                    return "B"
                if score >= 60:
                    return "C"
                return "F"
            """
        ).lstrip("\n")
    },
    "markdown-name": {
        "files.py": textwrap.dedent(
            """
            def match(name):
                return name.endswith(".txt") or name.endswith(".md")
            """
        ).lstrip("\n")
    },
    "weight-cost": {
        "ship.py": textwrap.dedent(
            """
            def cost(weight):
                if weight < 0:
                    raise ValueError("weight")
                if weight == 0:
                    return 0
                if weight <= 1:
                    return 5
                if weight <= 10:
                    return 9
                return 15
            """
        ).lstrip("\n")
    },
    "rename-field": {
        "records.py": textwrap.dedent(
            """
            def rename(row, old, new):
                if old not in row or (new in row and new != old):
                    raise ValueError("name")
                moved = dict(row)
                moved[new] = moved.pop(old)
                return moved
            """
        ).lstrip("\n")
    },
    "extend-stack": {
        "stack.py": textwrap.dedent(
            """
            def extend(items, extra):
                added = list(extra)
                if any(item is None for item in added):
                    raise ValueError("item")
                return list(items) + added
            """
        ).lstrip("\n")
    },
    "reserve-seat": {
        "seats.py": textwrap.dedent(
            """
            def reserve(taken, name):
                if name == "" or name in taken:
                    raise ValueError("seat")
                return set(taken) | {name}
            """
        ).lstrip("\n")
    },
}


def grade(files, tests):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        project = root / "project"
        project.mkdir()
        _populate(project, {"files": files})
        env = _environment(root / "home")
        _, passed, _ = _grade_submission({"tests": tests}, project, root, env)
        return passed


def test_synthetic_draws_repeat_and_are_not_all_the_same():
    code = Path(__file__).resolve().parents[2] / "code"
    sys.path.insert(0, str(code))
    from generate_synthetic_task_types import SEED, draws

    first = draws(SEED)
    second = draws(SEED)
    assert first == second and len(first) == len(CASES) * 3
    assert {row["success"] for row in first} == {True, False}
    assert {row["arm"] for row in first} == {"weak_only", "adaptive", "strong_only"}


def test_task_types_are_separate_and_graded():
    assert len(TYPES) == 8
    assert {case["task_type"] for case in CASES.values()} == set(TYPES)
    assert len(CASES) == len(TYPES) * 5
    for case_id, case in CASES.items():
        assert grade(case["files"], case["tests"]) is False, case_id
        assert grade(SOLUTIONS[case_id], case["tests"]) is True, case_id


def test_split_grader_accepts_direct_import_and_requires_delegation():
    case = CASES["summary-mean"]
    solution = SOLUTIONS["summary-mean"]
    direct_import = (
        solution["report.py"]
        .replace("import stats", "from stats import mean as average")
        .replace("stats.mean(", "average(")
    )
    assert grade({**solution, "report.py": direct_import}, case["tests"])

    standalone = {**solution, "report.py": case["files"]["report.py"]}
    assert not grade(standalone, case["tests"])
