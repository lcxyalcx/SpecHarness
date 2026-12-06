"""Small, self-contained coding tasks for paired harness runs.

Only the prompt and starter files belong in the agent's workspace. The runner
places the unittest source outside that workspace after the agent exits.
"""

from textwrap import dedent


def _case(prompt, files, tests):
    return {
        "prompt": dedent(prompt).strip(),
        "files": {name: dedent(source).lstrip("\n") for name, source in files.items()},
        "tests": dedent(tests).lstrip("\n"),
    }


CASES = {
    "bucket-boundary": _case(
        """
        Fix bucket.bucket_index(value, boundaries) for sorted, nondecreasing integer
        boundaries. Return the number of boundaries less than or equal to value. An empty
        sequence returns 0. Equal boundaries each count. Preserve the input sequence.
        """,
        {
            "bucket.py": """
            def bucket_index(value, boundaries):
                for index, edge in enumerate(boundaries):
                    if value <= edge:
                        return index
                return len(boundaries)
        """
        },
        """
        import unittest
        from bucket import bucket_index

        class BucketTests(unittest.TestCase):
            def test_empty(self):
                self.assertEqual(bucket_index(5, []), 0)

            def test_equality_at_first_and_last(self):
                self.assertEqual(bucket_index(-2, [-2, 0, 4]), 1)
                self.assertEqual(bucket_index(4, [-2, 0, 4]), 3)

            def test_equal_edges_and_input(self):
                edges = [-1, 2, 2, 2, 8]
                self.assertEqual(bucket_index(2, edges), 4)
                self.assertEqual(edges, [-1, 2, 2, 2, 8])

            def test_strictly_between_and_outside(self):
                self.assertEqual(bucket_index(0, (-1, 3)), 1)
                self.assertEqual(bucket_index(-4, (-1, 3)), 0)
                self.assertEqual(bucket_index(9, (-1, 3)), 2)
        """,
    ),
    "atomic-stock": _case(
        """
        Repair inventory.apply_changes(stock, changes). Return a fresh dict with the
        integer changes applied in order; missing item counts start at 0. Drop any item
        whose resulting count is 0. If any intermediate count would become negative,
        immediately raise ValueError, even if a later change would restore it. Never
        mutate the original stock dict, on either success or failure. Starting stock
        contains positive counts. The changes argument may be a one-pass iterable.
        """,
        {
            "inventory.py": """
            def apply_changes(stock, changes):
                for name, delta in changes:
                    stock[name] = stock.get(name, 0) + delta
                return stock
        """
        },
        """
        import unittest
        from inventory import apply_changes

        class InventoryTests(unittest.TestCase):
            def test_independent_result_and_order(self):
                original = {"peg": 2, "nut": 1}
                result = apply_changes(original, iter([("peg", -2), ("peg", 4), ("nut", -1)]))
                self.assertEqual(result, {"peg": 4})
                self.assertEqual(original, {"peg": 2, "nut": 1})

            def test_transient_debt_rolls_back(self):
                original = {"a": 2}
                with self.assertRaises(ValueError):
                    apply_changes(original, [("new", 3), ("a", -3), ("a", 2)])
                self.assertEqual(original, {"a": 2})

            def test_zeros_and_absent_items(self):
                self.assertEqual(apply_changes({}, [("x", 0), ("y", 3), ("y", -3)]), {})
                with self.assertRaises(ValueError):
                    apply_changes({}, [("absent", -1)])

            def test_no_changes(self):
                original = {"x": 1}
                result = apply_changes(original, [])
                self.assertIsNot(result, original)
                self.assertEqual(result, original)
        """,
    ),
    "event-index": _case(
        """
        Fix the event feed's public helpers. event_keys.clean_key(text) must strip
        surrounding whitespace and apply Unicode casefolding. In event_feed.latest_values,
        each (raw_key, value) pair updates that normalized key; ignore blank keys.
        Return a list of (normalized_key, latest_value) pairs in order of each key's
        first appearance. The input may be a generator, and values may be falsey or None.
        Keep both public functions importable from their original modules.
        """,
        {
            "event_keys.py": """
                def clean_key(text):
                    return text.lower()
            """,
            "event_feed.py": """
                from event_keys import clean_key


                def latest_values(events):
                    values = {}
                    for raw, value in events:
                        key = clean_key(raw)
                        values.setdefault(key, value)
                    return list(values.items())
            """,
        },
        r"""
        import unittest
        from event_keys import clean_key
        from event_feed import latest_values

        class EventTests(unittest.TestCase):
            def test_clean_key(self):
                self.assertEqual(clean_key(" \tStraße\n"), "strasse")
                self.assertEqual(clean_key(" \t "), "")

            def test_first_position_latest_value(self):
                self.assertEqual(latest_values([("A", 1), ("b", 2), ("a", 3)]),
                                 [("a", 3), ("b", 2)])

            def test_generator_and_blank(self):
                values = iter([(" z ", 1), (" ", "ignored"), ("Z", None), (" k", 0)])
                self.assertEqual(latest_values(values), [("z", None), ("k", 0)])

            def test_cross_module_key_semantics(self):
                self.assertEqual(latest_values([(" Straße ", False), ("STRASSE", "")]),
                                 [("strasse", "")])
                self.assertEqual(latest_values([]), [])
        """,
    ),
    "free-windows": _case(
        """
        Fix windows.free_windows(start, end, bookings). All endpoints are integers
        and intervals are half-open [left, right). Return the maximal free intervals
        inside [start, end) as an ascending list of (left, right) tuples. Bookings may
        be unsorted, nested, adjacent, overlapping or outside the window. Ignore
        zero-length and reversed bookings. An empty or reversed window has no free
        intervals. Do not reorder or mutate the input.
        """,
        {
            "windows.py": """
            def free_windows(start, end, bookings):
                cursor = start
                free = []
                for left, right in bookings:
                    if left > cursor:
                        free.append((cursor, left))
                    cursor = right
                if cursor < end:
                    free.append((cursor, end))
                return free
        """
        },
        """
        import unittest
        from windows import free_windows

        class WindowTests(unittest.TestCase):
            def test_unsorted_overlapping(self):
                bookings = [(7, 9), (2, 5), (4, 7)]
                self.assertEqual(free_windows(0, 10, bookings), [(0, 2), (9, 10)])
                self.assertEqual(bookings, [(7, 9), (2, 5), (4, 7)])

            def test_clipping_and_wholly_outside(self):
                self.assertEqual(free_windows(0, 10, [(-4, 2), (8, 12)]), [(2, 8)])
                self.assertEqual(free_windows(0, 10, [(-3, -1), (12, 15)]), [(0, 10)])

            def test_nested_and_degenerate(self):
                self.assertEqual(free_windows(0, 10, [(2, 8), (3, 4), (7, 5), (9, 9)]),
                                 [(0, 2), (8, 10)])
                self.assertEqual(free_windows(0, 10, [(0, 4), (4, 10)]), [])

            def test_empty_and_reversed_window(self):
                self.assertEqual(free_windows(2, 2, [(3, 4)]), [])
                self.assertEqual(free_windows(6, 2, []), [])
                self.assertEqual(free_windows(-2, 4, []), [(-2, 4)])
        """,
    ),
    "escaped-labels": _case(
        r"""
        Fix labels.split_labels(text) for comma-separated labels. Read left to right.
        An unescaped comma separates fields. A backslash before a comma or another
        backslash consumes both characters and appends only the escaped character to
        the current field. In every other position, including end of input, preserve
        the literal backslash. Preserve surrounding whitespace, empty fields and their
        order. Empty input gives one empty label.
        """,
        {
            "labels.py": """
            def split_labels(text):
                return text.split(",")
        """
        },
        r"""
        import unittest
        from labels import split_labels

        class LabelTests(unittest.TestCase):
            def test_empty_fields_and_spaces(self):
                self.assertEqual(split_labels(""), [""])
                self.assertEqual(split_labels(", x ,,"), ["", " x ", "", ""])

            def test_escaped_comma_and_separator(self):
                self.assertEqual(split_labels(r"a\,b,c"), ["a,b", "c"])
                self.assertEqual(split_labels(r"\,,"), [",", ""])

            def test_backslash_parity(self):
                self.assertEqual(split_labels(r"a\\,b"), ["a\\", "b"])
                self.assertEqual(split_labels(r"a\\\,b"), ["a\\,b"])

            def test_other_and_trailing_backslash(self):
                self.assertEqual(split_labels(r"\q,\w"), [r"\q", r"\w"])
                self.assertEqual(split_labels("a,\\"), ["a", "\\"])
        """,
    ),
}
