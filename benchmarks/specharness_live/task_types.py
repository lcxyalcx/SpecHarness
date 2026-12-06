"""Coding task types for a paired harness run.

Each type asks for a different change. Hidden tests stay out of the workspace.
Types are reported separately.
"""

from textwrap import dedent

TYPES = {
    "repair": "修复错误实现",
    "implement": "按规格从零实现",
    "revise": "把旧契约改成新契约",
    "harden": "拒绝非法输入",
    "split": "拆出指定的新入口",
    "align": "让两个模块遵守同一规则",
    "extend": "保留旧行为并补上新情况",
    "rollback": "失败时不能留下半成品",
}


def _case(task_type, prompt, files, tests):
    return {
        "task_type": task_type,
        "prompt": dedent(prompt).strip(),
        "files": {name: dedent(source).lstrip("\n") for name, source in files.items()},
        "tests": dedent(tests).lstrip("\n"),
    }


CASES = {
    "clamp-ends": _case(
        "repair",
        """
        Fix span.clamp(value, low, high). low and high are the inclusive ends.
        A value below low becomes low, and a value above high becomes high.
        Values inside the span, including the two ends, stay unchanged.
        If low is greater than high, raise ValueError. Do not mutate inputs.
        """,
        {
            "span.py": """
            def clamp(value, low, high):
                if low > high:
                    raise ValueError("empty range")
                if value < low:
                    return high
                if value > high:
                    return low
                return value
            """
        },
        """
        import unittest
        from span import clamp

        class ClampTests(unittest.TestCase):
            def test_ends_and_inside(self):
                self.assertEqual(clamp(0, 0, 5), 0)
                self.assertEqual(clamp(5, 0, 5), 5)
                self.assertEqual(clamp(3, 0, 5), 3)

            def test_outside(self):
                self.assertEqual(clamp(-2, 0, 5), 0)
                self.assertEqual(clamp(9, 0, 5), 5)

            def test_empty_range(self):
                with self.assertRaises(ValueError):
                    clamp(1, 4, 2)
        """,
    ),
    "running-balance": _case(
        "repair",
        """
        Fix ledger.apply(balance, entries). Add the integer deltas in order and
        return the resulting balance. If any intermediate balance would be negative,
        raise ValueError immediately, even when a later delta would make it
        non-negative. An empty entry sequence returns the starting balance.
        Entries may be a one-pass iterable. The starting balance is non-negative.
        """,
        {
            "ledger.py": """
            def apply(balance, entries):
                total = balance
                for delta in entries:
                    total += delta
                if total < 0:
                    raise ValueError("negative")
                return total
            """
        },
        """
        import unittest
        from ledger import apply

        class LedgerTests(unittest.TestCase):
            def test_order_and_empty(self):
                self.assertEqual(apply(3, [1, -2]), 2)
                self.assertEqual(apply(0, []), 0)
                self.assertEqual(apply(1, [-1]), 0)

            def test_intermediate_negative(self):
                with self.assertRaises(ValueError):
                    apply(0, [5, -10, 10])

            def test_generator_is_consumed_once(self):
                seen = []

                def entries():
                    for delta in (2, -1):
                        seen.append(delta)
                        yield delta

                self.assertEqual(apply(1, entries()), 2)
                self.assertEqual(seen, [2, -1])
        """,
    ),
    "page-window": _case(
        "implement",
        """
        Implement pages.slice(items, size, number). size is at least 1 and number
        is the 1-based page. Return that page as a list. The last page may be
        shorter, and a page past the end is empty. Leave the input sequence unchanged.
        Raise ValueError when size or number is less than 1.
        """,
        {
            "pages.py": """
            def slice(items, size, number):
                raise NotImplementedError
            """
        },
        """
        import unittest
        from pages import slice

        class PageTests(unittest.TestCase):
            def test_pages_and_tail(self):
                items = ["a", "b", "c", "d", "e"]
                self.assertEqual(slice(items, 2, 1), ["a", "b"])
                self.assertEqual(slice(items, 2, 3), ["e"])
                self.assertEqual(slice(items, 2, 4), [])
                self.assertEqual(items, ["a", "b", "c", "d", "e"])

            def test_exact_end(self):
                self.assertEqual(slice(("a", "b"), 2, 1), ["a", "b"])

            def test_bad_arguments(self):
                with self.assertRaises(ValueError):
                    slice(["a"], 0, 1)
                with self.assertRaises(ValueError):
                    slice(["a"], 1, 0)
        """,
    ),
    "first-key": _case(
        "implement",
        """
        Implement order.first_wins(pairs). Each pair is a key and a value. Return a
        list of (key, value) for the first time each key appears, in that order.
        Later pairs with the same key are ignored, including when the new value is
        different. Keys may be 0 or an empty string. The input may be a generator.
        """,
        {
            "order.py": """
            def first_wins(pairs):
                raise NotImplementedError
            """
        },
        """
        import unittest
        from order import first_wins

        class FirstTests(unittest.TestCase):
            def test_first_occurrence_and_falsey_keys(self):
                pairs = [("a", 1), ("b", 2), ("a", 9), (0, "zero"), ("", 4), (0, "later")]
                self.assertEqual(first_wins(pairs), [("a", 1), ("b", 2), (0, "zero"), ("", 4)])

            def test_generator(self):
                self.assertEqual(first_wins(iter([("k", None), ("k", 1)])), [("k", None)])
        """,
    ),
    "half-open-windows": _case(
        "revise",
        """
        Change windows.free_windows(start, end, bookings) from closed intervals to
        half-open intervals. Every span is [left, right). Return the free parts of
        [start, end) as an ascending list of (left, right) tuples. Bookings may be
        unsorted, overlapping, nested, adjacent, or outside the window. Ignore
        empty and reversed bookings. Adjacent bookings do not create a gap. An empty
        or reversed window has no free interval. Do not mutate the input.
        """,
        {
            "windows.py": """
            def free_windows(start, end, bookings):
                cursor = start
                free = []
                for left, right in sorted(bookings):
                    if left > cursor:
                        free.append((cursor, left))
                    cursor = max(cursor, right + 1)
                if cursor <= end:
                    free.append((cursor, end))
                return free
            """
        },
        """
        import unittest
        from windows import free_windows

        class WindowTests(unittest.TestCase):
            def test_adjacent_and_overlap(self):
                bookings = [(5, 8), (2, 5)]
                self.assertEqual(free_windows(0, 10, bookings), [(0, 2), (8, 10)])
                self.assertEqual(bookings, [(5, 8), (2, 5)])

            def test_clip_outside(self):
                self.assertEqual(free_windows(0, 10, [(-4, 2), (8, 12)]), [(2, 8)])

            def test_cover_and_empty_window(self):
                self.assertEqual(free_windows(0, 4, [(0, 4)]), [])
                self.assertEqual(free_windows(3, 3, [(1, 2)]), [])
                self.assertEqual(free_windows(0, 10, []), [(0, 10)])
        """,
    ),
    "casefold-keys": _case(
        "revise",
        """
        Change keys.clean_key(text). It currently only lowercases and keeps the
        surrounding characters. Strip both ends first, then Unicode-casefold the
        remaining text. A string that is blank after stripping becomes an empty key.
        """,
        {
            "keys.py": """
            def clean_key(text):
                return text.lower()
            """
        },
        """
        import unittest
        from keys import clean_key

        class KeyTests(unittest.TestCase):
            def test_strip_and_casefold(self):
                self.assertEqual(clean_key(" \\tStraße\\n"), "strasse")
                self.assertEqual(clean_key(" A "), "a")

            def test_blank(self):
                self.assertEqual(clean_key(" \\t "), "")
        """,
    ),
    "scale-range": _case(
        "harden",
        """
        Change scale.multiply(value, factor) so a factor that is not positive
        raises ValueError. Positive factors, including values below one, still
        return the product. value may be negative or zero.
        """,
        {
            "scale.py": """
            def multiply(value, factor):
                return value * factor
            """
        },
        """
        import unittest
        from scale import multiply

        class ScaleTests(unittest.TestCase):
            def test_valid(self):
                self.assertEqual(multiply(3, 2), 6)
                self.assertEqual(multiply(-4, 0.5), -2)
                self.assertEqual(multiply(0, 3), 0)

            def test_rejects_non_positive(self):
                with self.assertRaises(ValueError):
                    multiply(3, 0)
                with self.assertRaises(ValueError):
                    multiply(3, -2)
        """,
    ),
    "name-token": _case(
        "harden",
        """
        Change names.token(text). Strip both ends, then require the remaining
        text to be non-empty and made only of letters and digits. Otherwise
        raise ValueError. Return the stripped token.
        """,
        {
            "names.py": """
            def token(text):
                return text.strip()
            """
        },
        """
        import unittest
        from names import token

        class TokenTests(unittest.TestCase):
            def test_keeps_plain_token(self):
                self.assertEqual(token(" ab1 "), "ab1")

            def test_rejects_blank_and_separators(self):
                for text in ("  ", "a-b", "a b"):
                    with self.assertRaises(ValueError):
                        token(text)
        """,
    ),
    "summary-mean": _case(
        "split",
        """
        Move the average into stats.mean(values). report.summarize(values) must
        call that function. Both raise ValueError on an empty sequence. summarize
        returns the total and the mean. mean returns the average.
        """,
        {
            "stats.py": """
            def mean(values):
                raise NotImplementedError
            """,
            "report.py": """
            def summarize(values):
                if not values:
                    raise ValueError("empty")
                total = sum(values)
                return {"total": total, "mean": total / len(values)}
            """,
        },
        """
        import unittest
        import stats

        class SplitTests(unittest.TestCase):
            def test_mean(self):
                self.assertEqual(stats.mean([2, 4]), 3)
                with self.assertRaises(ValueError):
                    stats.mean([])

            def test_summarize_calls_mean(self):
                calls = []
                real = stats.mean

                def wrapped(values):
                    calls.append(list(values))
                    return real(values)

                stats.mean = wrapped
                try:
                    # Install the spy before the caller binds any direct imports.
                    from report import summarize

                    self.assertEqual(summarize([1, 3]), {"total": 4, "mean": 2})
                    self.assertEqual(calls, [[1, 3]])
                finally:
                    stats.mean = real
        """,
    ),
    "label-code": _case(
        "split",
        """
        Put stripping and lowercasing in codes.normalize(text). labels.label(text)
        must return exactly what normalize returns for the same text, by calling it.
        """,
        {
            "codes.py": """
            def normalize(text):
                raise NotImplementedError
            """,
            "labels.py": """
            def label(text):
                return text.strip().lower()
            """,
        },
        """
        import unittest
        import codes

        class LabelTests(unittest.TestCase):
            def test_normalize(self):
                self.assertEqual(codes.normalize(" Ab "), "ab")

            def test_label_calls_normalize(self):
                calls = []
                real = codes.normalize

                def wrapped(text):
                    calls.append(text)
                    return real(text)

                codes.normalize = wrapped
                try:
                    from labels import label

                    self.assertEqual(label(" Ab "), "ab")
                    self.assertEqual(calls, [" Ab "])
                finally:
                    codes.normalize = real
        """,
    ),
    "weekday-name": _case(
        "align",
        """
        clock.weekday and view.weekday must return the same three-letter English
        abbreviation. Monday is 0. An index outside 0 through 6 raises ValueError
        instead of wrapping.
        """,
        {
            "clock.py": """
            def weekday(index):
                names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
                return names[index % 7]
            """,
            "view.py": """
            def weekday(index):
                names = [
                    "Monday", "Tuesday", "Wednesday", "Thursday",
                    "Friday", "Saturday", "Sunday",
                ]
                return names[index % 7]
            """,
        },
        """
        import unittest
        from clock import weekday as clock_day
        from view import weekday as view_day

        class WeekdayTests(unittest.TestCase):
            def test_same_abbreviations(self):
                expected = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
                for index, name in enumerate(expected):
                    self.assertEqual(clock_day(index), name)
                    self.assertEqual(view_day(index), name)

            def test_rejects_outside(self):
                for index in (-1, 7):
                    with self.assertRaises(ValueError):
                        clock_day(index)
                    with self.assertRaises(ValueError):
                        view_day(index)
        """,
    ),
    "quota-edge": _case(
        "align",
        """
        limits.allowed and policy.allowed must answer the same question. used equal
        to limit is allowed. A larger used is not. A negative used or limit raises
        ValueError.
        """,
        {
            "limits.py": """
            def allowed(used, limit):
                return used < limit
            """,
            "policy.py": """
            def allowed(used, limit):
                return used <= limit
            """,
        },
        """
        import unittest
        from limits import allowed as limits_allowed
        from policy import allowed as policy_allowed

        class QuotaTests(unittest.TestCase):
            def test_same_boundary(self):
                for fn in (limits_allowed, policy_allowed):
                    self.assertTrue(fn(2, 2))
                    self.assertTrue(fn(1, 2))
                    self.assertFalse(fn(3, 2))

            def test_rejects_negative(self):
                for fn in (limits_allowed, policy_allowed):
                    with self.assertRaises(ValueError):
                        fn(-1, 2)
                    with self.assertRaises(ValueError):
                        fn(1, -2)
        """,
    ),
    "plural-count": _case(
        "extend",
        """
        Keep words.noun for a count of 1. For any other non-negative count, append
        s to the word. A negative count raises ValueError. Do not handle irregular
        words.
        """,
        {
            "words.py": """
            def noun(count, word):
                return f"{count} {word}"
            """
        },
        """
        import unittest
        from words import noun

        class NounTests(unittest.TestCase):
            def test_keeps_singular(self):
                self.assertEqual(noun(1, "cat"), "1 cat")

            def test_adds_plural_and_rejects_negative(self):
                self.assertEqual(noun(0, "cat"), "0 cats")
                self.assertEqual(noun(2, "cat"), "2 cats")
                with self.assertRaises(ValueError):
                    noun(-1, "cat")
        """,
    ),
    "extra-code": _case(
        "extend",
        """
        Keep offers.discount for SAVE10 at 90 percent of the price. Add SAVE20 at
        80 percent. Any other code, including an empty code, returns the price
        unchanged. A negative price raises ValueError.
        """,
        {
            "offers.py": """
            def discount(price, code):
                if code == "SAVE10":
                    return price * 0.9
                return price
            """
        },
        """
        import unittest
        from offers import discount

        class OfferTests(unittest.TestCase):
            def test_keeps_save10_and_unknown(self):
                self.assertEqual(discount(100, "SAVE10"), 90)
                self.assertEqual(discount(100, ""), 100)
                self.assertEqual(discount(100, "OTHER"), 100)

            def test_adds_save20_and_rejects_negative(self):
                self.assertEqual(discount(100, "SAVE20"), 80)
                with self.assertRaises(ValueError):
                    discount(-1, "SAVE10")
        """,
    ),
    "transfer-funds": _case(
        "rollback",
        """
        Change accounts.transfer(book, source, dest, amount). Return a new mapping
        and leave the input unchanged. Move a positive amount from source to dest.
        A missing account starts at 0. If the source would become negative, or the
        amount is not positive, raise ValueError and do not change the input.
        """,
        {
            "accounts.py": """
            def transfer(book, source, dest, amount):
                book[source] -= amount
                book[dest] = book.get(dest, 0) + amount
                return book
            """
        },
        """
        import unittest
        from accounts import transfer

        class TransferTests(unittest.TestCase):
            def test_copies_and_moves(self):
                original = {"a": 5}
                result = transfer(original, "a", "b", 2)
                self.assertEqual(result, {"a": 3, "b": 2})
                self.assertEqual(original, {"a": 5})

            def test_rejects_without_editing(self):
                original = {"a": 1}
                with self.assertRaises(ValueError):
                    transfer(original, "a", "b", 5)
                self.assertEqual(original, {"a": 1})
                with self.assertRaises(ValueError):
                    transfer({"a": 3}, "a", "b", 0)
        """,
    ),
    "replace-all": _case(
        "rollback",
        """
        Change textedit.apply_edits(text, edits). Apply each (old, new) pair in
        order to a new string, replacing one occurrence each time. If any old text
        is absent from the string at that step, raise ValueError. A failed edit
        must not produce a partially replaced result.
        """,
        {
            "textedit.py": """
            def apply_edits(text, edits):
                for old, new in edits:
                    text = text.replace(old, new, 1)
                return text
            """
        },
        """
        import unittest
        from textedit import apply_edits

        class EditTests(unittest.TestCase):
            def test_applies_in_order(self):
                self.assertEqual(apply_edits("ab", [("a", "c"), ("b", "d")]), "cd")

            def test_missing_piece_raises(self):
                with self.assertRaises(ValueError):
                    apply_edits("a", [("a", "b"), ("z", "y")])
        """,
    ),
    "sign-copy": _case(
        "repair",
        """
        Fix signs.copy_sign(value, sign). Keep the magnitude of value and the
        sign of sign. A zero sign makes the result 0. A zero value stays 0.
        Both arguments are integers.
        """,
        {
            "signs.py": """
            def copy_sign(value, sign):
                return abs(value)
            """
        },
        """
        import unittest
        from signs import copy_sign

        class SignTests(unittest.TestCase):
            def test_copies_the_sign(self):
                self.assertEqual(copy_sign(3, -1), -3)
                self.assertEqual(copy_sign(-4, 2), 4)

            def test_zero(self):
                self.assertEqual(copy_sign(5, 0), 0)
                self.assertEqual(copy_sign(0, -2), 0)
        """,
    ),
    "adjacent-runs": _case(
        "repair",
        """
        Fix runs.collapse(items). Collapse only adjacent duplicates, keeping the
        first item of each run and the order of later different items. A later
        repeat of an earlier value stays. An empty sequence returns an empty list.
        Do not mutate the input.
        """,
        {
            "runs.py": """
            def collapse(items):
                return list(dict.fromkeys(items))
            """
        },
        """
        import unittest
        from runs import collapse

        class RunTests(unittest.TestCase):
            def test_adjacent_only(self):
                items = [1, 1, 2, 1]
                self.assertEqual(collapse(items), [1, 2, 1])
                self.assertEqual(items, [1, 1, 2, 1])

            def test_empty_and_single(self):
                self.assertEqual(collapse([]), [])
                self.assertEqual(collapse([3]), [3])
        """,
    ),
    "percent-off": _case(
        "repair",
        """
        Fix money.off(price, percent). percent is the percentage taken off the
        price, from 0 through 100. Return the remaining price as an integer.
        A percent outside that range raises ValueError.
        """,
        {
            "money.py": """
            def off(price, percent):
                return price * percent // 100
            """
        },
        """
        import unittest
        from money import off

        class PercentTests(unittest.TestCase):
            def test_discount(self):
                self.assertEqual(off(100, 20), 80)
                self.assertEqual(off(50, 0), 50)
                self.assertEqual(off(50, 100), 0)

            def test_rejects_outside(self):
                with self.assertRaises(ValueError):
                    off(10, -1)
                with self.assertRaises(ValueError):
                    off(10, 101)
        """,
    ),
    "group-size": _case(
        "implement",
        """
        Implement groups.groups(items, size). Return consecutive lists of that
        size. The last list may be shorter. An empty input returns an empty list.
        Leave the input unchanged. Raise ValueError when size is less than 1.
        """,
        {
            "groups.py": """
            def groups(items, size):
                raise NotImplementedError
            """
        },
        """
        import unittest
        from groups import groups

        class GroupTests(unittest.TestCase):
            def test_chunks_and_tail(self):
                items = [1, 2, 3, 4, 5]
                self.assertEqual(groups(items, 2), [[1, 2], [3, 4], [5]])
                self.assertEqual(items, [1, 2, 3, 4, 5])
                self.assertEqual(groups([], 3), [])

            def test_bad_size(self):
                with self.assertRaises(ValueError):
                    groups([1], 0)
        """,
    ),
    "common-prefix": _case(
        "implement",
        """
        Implement text.common_prefix(left, right). Return the longest shared
        prefix. Comparison is case sensitive. No shared character returns an
        empty string. Either argument may be empty.
        """,
        {
            "text.py": """
            def common_prefix(left, right):
                raise NotImplementedError
            """
        },
        """
        import unittest
        from text import common_prefix

        class PrefixTests(unittest.TestCase):
            def test_shared_and_case(self):
                self.assertEqual(common_prefix("flower", "flow"), "flow")
                self.assertEqual(common_prefix("Ab", "ab"), "")

            def test_none(self):
                self.assertEqual(common_prefix("abc", "xyz"), "")
                self.assertEqual(common_prefix("", "a"), "")
        """,
    ),
    "top-scores": _case(
        "implement",
        """
        Implement scores.top(pairs, count). Each pair is a name and a score.
        Return the count highest pairs, highest score first. Equal scores keep
        the earlier pair. A count past the end returns every pair. Do not mutate
        the input. Raise ValueError when count is less than 1.
        """,
        {
            "scores.py": """
            def top(pairs, count):
                raise NotImplementedError
            """
        },
        """
        import unittest
        from scores import top

        class TopTests(unittest.TestCase):
            def test_order_and_ties(self):
                pairs = [("a", 1), ("b", 3), ("c", 3)]
                self.assertEqual(top(pairs, 2), [("b", 3), ("c", 3)])
                self.assertEqual(pairs, [("a", 1), ("b", 3), ("c", 3)])
                self.assertEqual(top([("a", 1)], 3), [("a", 1)])

            def test_bad_count(self):
                with self.assertRaises(ValueError):
                    top([("a", 1)], 0)
        """,
    ),
    "half-open-count": _case(
        "revise",
        """
        Change span.count(start, end) from a closed count to a half-open count
        of [start, end). Equal ends return 0. If end is less than start, raise
        ValueError.
        """,
        {
            "span.py": """
            def count(start, end):
                return end - start + 1
            """
        },
        """
        import unittest
        from span import count

        class CountTests(unittest.TestCase):
            def test_half_open(self):
                self.assertEqual(count(1, 4), 3)
                self.assertEqual(count(2, 2), 0)

            def test_reversed(self):
                with self.assertRaises(ValueError):
                    count(3, 1)
        """,
    ),
    "unwrap-quotes": _case(
        "revise",
        """
        Change quotes.unwrap(text). Strip both ends, then remove one matching
        pair of double or single quotes when both ends use that same mark.
        A string without a matching pair stays as the stripped text.
        """,
        {
            "quotes.py": """
            def unwrap(text):
                return text.strip()
            """
        },
        """
        import unittest
        from quotes import unwrap

        class UnwrapTests(unittest.TestCase):
            def test_matching_pair(self):
                self.assertEqual(unwrap(' "hi" '), "hi")
                self.assertEqual(unwrap("'ab'"), "ab")

            def test_unmatched_stays(self):
                self.assertEqual(unwrap(" plain "), "plain")
                self.assertEqual(unwrap(' "ab'), '"ab')
        """,
    ),
    "casefold-sort": _case(
        "revise",
        """
        Change rows.by_name(rows). Sort by the casefolded name, and keep the
        original order when those names match. Return a new list. Do not mutate
        the input.
        """,
        {
            "rows.py": """
            def by_name(rows):
                return sorted(rows, key=lambda row: row["name"])
            """
        },
        """
        import unittest
        from rows import by_name

        class SortTests(unittest.TestCase):
            def test_casefold_order(self):
                rows = [{"name": "B"}, {"name": "a"}]
                self.assertEqual(by_name(rows), [{"name": "a"}, {"name": "B"}])
                self.assertEqual(rows, [{"name": "B"}, {"name": "a"}])

            def test_stable_tie(self):
                rows = [{"name": "B", "id": 1}, {"name": "b", "id": 2}]
                self.assertEqual(by_name(rows), rows)
        """,
    ),
    "port-number": _case(
        "harden",
        """
        Change net.port(number). Accept only an integer from 1 through 65535
        and return it. Booleans, other types, and numbers outside that range
        raise ValueError.
        """,
        {
            "net.py": """
            def port(number):
                return number
            """
        },
        """
        import unittest
        from net import port

        class PortTests(unittest.TestCase):
            def test_accepts_range(self):
                self.assertEqual(port(1), 1)
                self.assertEqual(port(80), 80)
                self.assertEqual(port(65535), 65535)

            def test_rejects(self):
                for number in (0, 65536, 1.5, True):
                    with self.assertRaises(ValueError):
                        port(number)
        """,
    ),
    "require-items": _case(
        "harden",
        """
        Change batch.require(items). Return the items as a list. An empty
        sequence raises ValueError. A false value such as 0 is a real item.
        A generator is consumed once.
        """,
        {
            "batch.py": """
            def require(items):
                return list(items)
            """
        },
        """
        import unittest
        from batch import require

        class RequireTests(unittest.TestCase):
            def test_keeps_falsey_item(self):
                self.assertEqual(require([0]), [0])
                self.assertEqual(require(iter([1, 2])), [1, 2])

            def test_rejects_empty(self):
                with self.assertRaises(ValueError):
                    require([])
        """,
    ),
    "share-bound": _case(
        "harden",
        """
        Change rates.share(part, whole). Return part divided by whole. part may
        be 0 or equal to whole. A negative part, a part above whole, or a whole
        that is not positive raises ValueError.
        """,
        {
            "rates.py": """
            def share(part, whole):
                return part / whole
            """
        },
        """
        import unittest
        from rates import share

        class ShareTests(unittest.TestCase):
            def test_ends(self):
                self.assertEqual(share(1, 4), 0.25)
                self.assertEqual(share(0, 4), 0)
                self.assertEqual(share(4, 4), 1)

            def test_rejects(self):
                for part, whole in ((5, 4), (1, 0), (-1, 4)):
                    with self.assertRaises(ValueError):
                        share(part, whole)
        """,
    ),
    "parse-age": _case(
        "split",
        """
        Put the conversion in age_parser.parse(text). Strip both ends and return
        that integer. A blank or non-integer token raises ValueError.
        forms.age(text) must return the same integer by calling parse.
        """,
        {
            "age_parser.py": """
            def parse(text):
                raise NotImplementedError
            """,
            "forms.py": """
            def age(text):
                return int(text)
            """,
        },
        """
        import unittest
        import age_parser

        class ParseTests(unittest.TestCase):
            def test_parse(self):
                self.assertEqual(age_parser.parse(" 12 "), 12)
                with self.assertRaises(ValueError):
                    age_parser.parse("1.5")

            def test_age_calls_parse(self):
                calls = []
                real = age_parser.parse

                def wrapped(text):
                    calls.append(text)
                    return real(text)

                age_parser.parse = wrapped
                try:
                    from forms import age

                    self.assertEqual(age(" 12 "), 12)
                    self.assertEqual(calls, [" 12 "])
                finally:
                    age_parser.parse = real
        """,
    ),
    "file-location": _case(
        "split",
        """
        Put joining in paths.join(parts). Join the parts with a slash. An empty
        sequence or an empty part raises ValueError. files.location(parts) must
        return the same string by calling join.
        """,
        {
            "paths.py": """
            def join(parts):
                raise NotImplementedError
            """,
            "files.py": """
            def location(parts):
                return "/".join(parts)
            """,
        },
        """
        import unittest
        import paths

        class LocationTests(unittest.TestCase):
            def test_join(self):
                self.assertEqual(paths.join(["a", "b"]), "a/b")
                with self.assertRaises(ValueError):
                    paths.join(["a", ""])

            def test_location_calls_join(self):
                calls = []
                real = paths.join

                def wrapped(parts):
                    calls.append(list(parts))
                    return real(parts)

                paths.join = wrapped
                try:
                    from files import location

                    self.assertEqual(location(["a", "b"]), "a/b")
                    self.assertEqual(calls, [["a", "b"]])
                finally:
                    paths.join = real
        """,
    ),
    "shown-limit": _case(
        "split",
        """
        Put the inclusive clamp in bounds.limit(value, low, high). A value
        outside the ends becomes the nearer end. If low is greater than high,
        raise ValueError. ui.shown(value) must clamp to 0 through 10 by calling
        limit.
        """,
        {
            "bounds.py": """
            def limit(value, low, high):
                raise NotImplementedError
            """,
            "ui.py": """
            def shown(value):
                return min(max(value, 0), 10)
            """,
        },
        """
        import unittest
        import bounds

        class LimitTests(unittest.TestCase):
            def test_limit(self):
                self.assertEqual(bounds.limit(-1, 0, 10), 0)
                self.assertEqual(bounds.limit(4, 0, 10), 4)
                with self.assertRaises(ValueError):
                    bounds.limit(1, 3, 2)

            def test_shown_calls_limit(self):
                calls = []
                real = bounds.limit

                def wrapped(value, low, high):
                    calls.append((value, low, high))
                    return real(value, low, high)

                bounds.limit = wrapped
                try:
                    from ui import shown

                    self.assertEqual(shown(12), 10)
                    self.assertEqual(calls, [(12, 0, 10)])
                finally:
                    bounds.limit = real
        """,
    ),
    "blank-text": _case(
        "align",
        """
        text.blank and form.blank must answer the same question. None raises
        ValueError. A string that is empty after stripping is blank. Any other
        string is not.
        """,
        {
            "text.py": """
            def blank(value):
                return value == ""
            """,
            "form.py": """
            def blank(value):
                return value.strip() == ""
            """,
        },
        """
        import unittest
        from text import blank as text_blank
        from form import blank as form_blank

        class BlankTests(unittest.TestCase):
            def test_same_blank(self):
                for fn in (text_blank, form_blank):
                    self.assertTrue(fn(""))
                    self.assertTrue(fn("  "))
                    self.assertFalse(fn("a"))

            def test_rejects_none(self):
                for fn in (text_blank, form_blank):
                    with self.assertRaises(ValueError):
                        fn(None)
        """,
    ),
    "half-away": _case(
        "align",
        """
        left.round_half and right.round_half must round a half away from zero
        and return an int. 2.5 becomes 3, and -1.5 becomes -2. Other values
        round to the nearest int under that same rule.
        """,
        {
            "left.py": """
            def round_half(value):
                return round(value)
            """,
            "right.py": """
            def round_half(value):
                return int(value + 0.5)
            """,
        },
        """
        import unittest
        from left import round_half as left_round
        from right import round_half as right_round

        class RoundTests(unittest.TestCase):
            def test_same_halves(self):
                for fn in (left_round, right_round):
                    self.assertEqual(fn(1.2), 1)
                    self.assertEqual(fn(1.5), 2)
                    self.assertEqual(fn(2.5), 3)
                    self.assertEqual(fn(-1.5), -2)
        """,
    ),
    "yes-no": _case(
        "align",
        """
        flags.enabled and config.enabled must accept the same values. True and
        False stay booleans. A string that is yes or no after stripping and
        casefolding becomes that boolean. Any other value raises ValueError.
        """,
        {
            "flags.py": """
            def enabled(value):
                return bool(value)
            """,
            "config.py": """
            def enabled(value):
                return value is True
            """,
        },
        """
        import unittest
        from flags import enabled as flags_enabled
        from config import enabled as config_enabled

        class FlagTests(unittest.TestCase):
            def test_same_answers(self):
                for fn in (flags_enabled, config_enabled):
                    self.assertTrue(fn(True))
                    self.assertFalse(fn(False))
                    self.assertTrue(fn(" YES "))
                    self.assertFalse(fn("no"))

            def test_rejects_other(self):
                for fn in (flags_enabled, config_enabled):
                    with self.assertRaises(ValueError):
                        fn("false")
                    with self.assertRaises(ValueError):
                        fn(1)
        """,
    ),
    "letter-grade": _case(
        "extend",
        """
        Keep marks.letter for 90 and above as A, and for 80 through 89 as B.
        Scores from 60 through 79 stay C. A score below 60 is F. A score outside
        0 through 100 raises ValueError.
        """,
        {
            "marks.py": """
            def letter(score):
                if score >= 90:
                    return "A"
                if score >= 80:
                    return "B"
                return "C"
            """
        },
        """
        import unittest
        from marks import letter

        class GradeTests(unittest.TestCase):
            def test_keeps_existing_bands(self):
                self.assertEqual(letter(90), "A")
                self.assertEqual(letter(80), "B")
                self.assertEqual(letter(70), "C")

            def test_adds_failing_and_rejects_outside(self):
                self.assertEqual(letter(59), "F")
                self.assertEqual(letter(0), "F")
                with self.assertRaises(ValueError):
                    letter(-1)
                with self.assertRaises(ValueError):
                    letter(101)
        """,
    ),
    "markdown-name": _case(
        "extend",
        """
        Keep files.match for a name ending in .txt. Also accept a name ending
        in .md. The match is case sensitive, and any other name returns False.
        """,
        {
            "files.py": """
            def match(name):
                return name.endswith(".txt")
            """
        },
        """
        import unittest
        from files import match

        class MatchTests(unittest.TestCase):
            def test_keeps_text(self):
                self.assertTrue(match("notes.txt"))
                self.assertFalse(match("notes.TXT"))
                self.assertFalse(match(""))

            def test_adds_markdown(self):
                self.assertTrue(match("notes.md"))
        """,
    ),
    "weight-cost": _case(
        "extend",
        """
        Keep ship.cost for a positive weight through 1 at 5, and for a weight
        through 10 at 9. A weight of 0 costs 0. A weight above 10 costs 15.
        A negative weight raises ValueError.
        """,
        {
            "ship.py": """
            def cost(weight):
                if weight <= 1:
                    return 5
                return 9
            """
        },
        """
        import unittest
        from ship import cost

        class CostTests(unittest.TestCase):
            def test_keeps_small_weights(self):
                self.assertEqual(cost(1), 5)
                self.assertEqual(cost(2), 9)
                self.assertEqual(cost(10), 9)

            def test_adds_ends_and_rejects_negative(self):
                self.assertEqual(cost(0), 0)
                self.assertEqual(cost(11), 15)
                with self.assertRaises(ValueError):
                    cost(-1)
        """,
    ),
    "rename-field": _case(
        "rollback",
        """
        Change records.rename(row, old, new). Return a new mapping and leave
        the input unchanged. If old is absent, or new is already present and is
        not old, raise ValueError and do not change the input.
        """,
        {
            "records.py": """
            def rename(row, old, new):
                row[new] = row.pop(old)
                return row
            """
        },
        """
        import unittest
        from records import rename

        class RenameTests(unittest.TestCase):
            def test_copies(self):
                original = {"a": 1}
                self.assertEqual(rename(original, "a", "b"), {"b": 1})
                self.assertEqual(original, {"a": 1})

            def test_rejects_without_editing(self):
                original = {"a": 1, "b": 2}
                with self.assertRaises(ValueError):
                    rename(original, "a", "b")
                self.assertEqual(original, {"a": 1, "b": 2})
                with self.assertRaises(ValueError):
                    rename({"a": 1}, "z", "b")
        """,
    ),
    "extend-stack": _case(
        "rollback",
        """
        Change stack.extend(items, extra). Return a new list with extra added
        at the end. Leave the input unchanged. If any added item is None, raise
        ValueError and do not change the input.
        """,
        {
            "stack.py": """
            def extend(items, extra):
                items.extend(extra)
                return items
            """
        },
        """
        import unittest
        from stack import extend

        class StackTests(unittest.TestCase):
            def test_copies(self):
                original = [1]
                self.assertEqual(extend(original, [2, 3]), [1, 2, 3])
                self.assertEqual(original, [1])

            def test_rejects_without_editing(self):
                original = [1]
                with self.assertRaises(ValueError):
                    extend(original, [2, None])
                self.assertEqual(original, [1])
        """,
    ),
    "reserve-seat": _case(
        "rollback",
        """
        Change seats.reserve(taken, name). Return a new set that also contains
        name. Leave the input unchanged. An empty name, or a name already taken,
        raises ValueError and does not change the input.
        """,
        {
            "seats.py": """
            def reserve(taken, name):
                taken.add(name)
                return taken
            """
        },
        """
        import unittest
        from seats import reserve

        class SeatTests(unittest.TestCase):
            def test_copies(self):
                taken = {"a"}
                self.assertEqual(reserve(taken, "b"), {"a", "b"})
                self.assertEqual(taken, {"a"})

            def test_rejects_without_editing(self):
                taken = {"a"}
                with self.assertRaises(ValueError):
                    reserve(taken, "a")
                self.assertEqual(taken, {"a"})
                with self.assertRaises(ValueError):
                    reserve(set(), "")
        """,
    ),
}
