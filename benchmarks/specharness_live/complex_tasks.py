"""Multi-module Python projects for first-step routing experiments.

Only prompt and files are inputs to the agent. The external grader owns tests.
SOLUTIONS is a separate map for offline validation of the fixtures.
"""

from textwrap import dedent

from task_types import _case

CASES = {
    "catalog-aliases": _case(
        "refactor",
        """
        Refactor the cross-module product lookup so a catalog can resolve chains
        of aliases. In catalog_key.resolve(name, aliases), strip and casefold
        the name and each successive target. Alias keys are already canonical.
        Return the first key without an alias. Raise ValueError on a visited
        cycle or an empty or non-string name or target. Ignore unrelated cycles.
        Both products.find and counts.aggregate must call catalog_key.resolve
        at runtime so shops can replace it. Keep their old positional arguments
        and add an optional aliases mapping at the end (defaults to no aliases).
        find returns the canonical key's value or None. aggregate takes an iterable
        of (name, quantity) pairs and sums quantities by canonical key. Leave all
        mappings untouched.
        """,
        {
            "catalog_key.py": """
            def resolve(name, aliases):
                return aliases.get(name, name)
            """,
            "products.py": """
            def find(catalog, name):
                return catalog.get(name.strip().lower())
            """,
            "counts.py": """
            def aggregate(entries):
                result = {}
                for name, n in entries:
                    key = name.lower()
                    result[key] = result.get(key, 0) + n
                return result
            """,
        },
        """
        import unittest
        from unittest.mock import patch
        import catalog_key, products, counts

        class CatalogTests(unittest.TestCase):
            def test_old_callers(self):
                self.assertEqual(products.find({"strasse": 0}, " Straße "), 0)
                self.assertIsNone(products.find({}, "other"))
                self.assertEqual(counts.aggregate([(" A ", 2), ("a", 3)]), {"a": 5})

            def test_chains_and_unrelated_cycles(self):
                aliases = {"red": " Rouge ", "rouge": " R ", "x": "x"}
                before = aliases.copy()
                catalog = {"r": 9, "red": 0}
                self.assertEqual(products.find(catalog, "Red", aliases), 9)
                entries = iter([("R", 2), ("Red", 1), (" rouge ", 4), ("B", 8)])
                self.assertEqual(counts.aggregate(entries, aliases), {"r": 7, "b": 8})
                self.assertEqual(aliases, before)
                self.assertEqual(catalog, {"r": 9, "red": 0})

            def test_broken_chain(self):
                for target in (None, " ", "A"):
                    with self.assertRaises(ValueError):
                        catalog_key.resolve("a", {"a": "B", "b": target})
                with self.assertRaises(ValueError):
                    counts.aggregate([("ok", 1), (" ", 2)])

            def test_runtime_override(self):
                with patch.object(catalog_key, "resolve", return_value="alt"):
                    self.assertEqual(products.find({"alt": 2}, "x"), 2)
                    self.assertEqual(counts.aggregate([("a", 2), ("b", 1)]), {"alt": 3})
        """,
    ),
    "slot-conflicts": _case(
        "refactor",
        """
        Refactor the booking and calendar modules to share one interval policy.
        Keep backward compatibility with the public signatures. Slots are half-open
        pairs of integers (start, end) with start < end. Reject invalid bounds
        including booleans with ValueError, even for bookings outside the window.
        slots.merge takes any iterable of slots and returns a sorted list of tuples
        combining overlaps and touching slots. Both consumers must use this helper.
        calendar_view.free returns maximal free intervals inside its window in
        order. booking.can_book returns True iff the entire proposed slot is free.
        Support one-shot booking iterables and leave input lists unchanged.
        """,
        {
            "slots.py": """
            def merge(bookings):
                return list(bookings)
            """,
            "calendar_view.py": """
            def free(window, bookings):
                cursor, end = window
                result = []
                for left, right in bookings:
                    if left > cursor:
                        result.append((cursor, left))
                    cursor = right
                if cursor < end:
                    result.append((cursor, end))
                return result
            """,
            "booking.py": """
            def can_book(slot, bookings):
                return slot not in bookings
            """,
        },
        """
        import unittest
        import booking, calendar_view, slots

        class CalendarTests(unittest.TestCase):
            def test_merge(self):
                items = [(8, 10), (1, 5), (3, 4), (5, 6), (1, 5)]
                before = items.copy()
                self.assertEqual(slots.merge(items), [(1, 6), (8, 10)])
                self.assertEqual(items, before)
                self.assertEqual(slots.merge([]), [])

            def test_clip_both_ends(self):
                items = [(11, 21), (3, 6), (-5, 1), (4, 5), (14, 15)]
                self.assertEqual(calendar_view.free((0, 12), iter(items)), [(1, 3), (6, 11)])
                self.assertEqual(calendar_view.free((1, 2), [(0, 4)]), [])
                self.assertEqual(calendar_view.free((-3, 3), [(5, 6)]), [(-3, 3)])

            def test_neighbours(self):
                self.assertTrue(booking.can_book((2, 4), iter([(4, 7), (0, 2)])))
                self.assertFalse(booking.can_book((1, 5), [(2, 3)]))
                self.assertFalse(booking.can_book((1, 5), [(4, 6)]))

            def test_validation(self):
                for bad in [(3, 3), (8, 7), (True, 5), (1, 2.5)]:
                    with self.assertRaises(ValueError):
                        booking.can_book(bad, [])
                    with self.assertRaises(ValueError):
                        calendar_view.free((9, 10), [bad])
                    with self.assertRaises(ValueError):
                        calendar_view.free(bad, [])
        """,
    ),
    "nested-prices": _case(
        "refactor",
        """
        Refactor the pricing code to support bundles of bundles while
        retaining checkout.quote(basket, prices) and tags.label(name, prices).
        Add an optional third argument bundles to both APIs. Prices map item
        names to nonnegative integer cents. A bundle maps each component name to a quantity,
        just like a basket. Items and bundles have disjoint names. Implement
        costs.total(name, prices, bundles) for a single item or bundle. Use this
        shared computation for quotes (integer cents) and labels ('$D.CC').
        Include repeated uses of the same sub-bundle and price empty bundles at
        zero. Reject reachable cycles and quantities other than positive integers
        (including True) with ValueError. Unknown names raise KeyError. Do not
        change the inputs or reuse stale prices between calls.
        """,
        {
            "costs.py": """
            def total(name, prices, bundles):
                return prices[name]
            """,
            "checkout.py": """
            def quote(basket, prices):
                return sum(prices[k] * n for k, n in basket.items())
            """,
            "tags.py": """
            def label(name, prices):
                return f"${prices[name] / 100:.2f}"
            """,
        },
        """
        import unittest
        import checkout, costs, tags

        class PriceTests(unittest.TestCase):
            def test_shared_components(self):
                prices = {"pen": 105, "ink": 1}
                bundles = {"kit": {"pen": 2, "ink": 1}, "gift": {"kit": 3},
                           "box": {"gift": 2, "kit": 1}, "bad": {"bad": 1}}
                self.assertEqual(costs.total("box", prices, bundles), 1477)
                self.assertEqual(tags.label("gift", prices, bundles), "$6.33")
                self.assertEqual(checkout.quote({"box": 2, "ink": 1}, prices, bundles), 2955)
                prices["ink"] = 2
                self.assertEqual(tags.label("kit", prices, bundles), "$2.12")
                self.assertEqual(bundles["kit"], {"pen": 2, "ink": 1})

            def test_legacy_and_empty(self):
                self.assertEqual(tags.label("a", {"a": 3}), "$0.03")
                self.assertEqual(checkout.quote({"a": 2}, {"a": 3}), 6)
                self.assertEqual(tags.label("gift", {}, {"gift": {}}), "$0.00")

            def test_bad_structure(self):
                with self.assertRaises(ValueError):
                    tags.label("a", {}, {"a": {"b": 1}, "b": {"a": 1}})
                with self.assertRaises(KeyError):
                    checkout.quote({"a": 2}, {}, {"a": {"absent": 1}})
                for bad in [0, -1, True, 2.5]:
                    with self.assertRaises(ValueError):
                        checkout.quote({"a": bad}, {"a": 3})
                    with self.assertRaises(ValueError):
                        costs.total("b", {"a": 3}, {"b": {"a": bad}})
        """,
    ),
    "event-envelope": _case(
        "migration",
        """
        Migrate event storage to a versioned envelope with backward compatibility
        for the old publisher. A legacy record has exactly id and data. A v2
        record has exactly version (integer 2), id and payload. IDs must be
        nonempty strings and data or payload must be a dict. Implement
        envelope.upgrade(record) returning a detached v2 dict for either shape.
        Keep outbox.publish(log, id, data) appending to the supplied list but
        write v2 only. inbox.collect(records) reads mixed records in order,
        returning one payload per ID as a list in first-seen order. Accept repeats
        only for equal payloads. Raise ValueError for invalid records or conflicts.
        Leave source records unchanged and prevent callers from mutating stored
        events through nested input or output objects.
        """,
        {
            "envelope.py": """
            def upgrade(record):
                return record.copy()
            """,
            "outbox.py": """
            def publish(log, id, data):
                log.append({"id": id, "data": data})
            """,
            "inbox.py": """
            def collect(records):
                return [item["data"] for item in records]
            """,
        },
        """
        import unittest
        import envelope, inbox, outbox

        class EnvelopeTests(unittest.TestCase):
            def test_round_trip(self):
                old = {"id": "k", "data": {"nested": [1]}}
                new = {"version": 2, "id": "k", "payload": {"nested": [1]}}
                self.assertEqual(envelope.upgrade(old), new)
                again = envelope.upgrade(new)
                self.assertEqual(again, new)
                again["payload"]["nested"].clear()
                log = []
                outbox.publish(log, "k", old["data"])
                self.assertEqual(log, [new])
                old["data"]["nested"].append(7)
                self.assertEqual(log[0]["payload"]["nested"], [1])

            def test_mixed_replay(self):
                old = {"id": "b", "data": {"items": [4]}}
                log = [old]
                outbox.publish(log, "a", {})
                outbox.publish(log, "b", {"items": [4]})
                got = inbox.collect(iter(log))
                self.assertEqual(got, [{"items": [4]}, {}])
                got[0]["items"].clear()
                self.assertEqual(old, {"id": "b", "data": {"items": [4]}})
                with self.assertRaises(ValueError):
                    inbox.collect(log + [{"id": "a", "data": {"v": 2}}])

            def test_invalid_shapes(self):
                new = {"id": "e", "version": 2, "payload": {}}
                for bad in [None, {}, dict(new, data={}), dict(new, version=2.0),
                            dict(new, version=3), dict(new, id=1), dict(new, payload=[])]:
                    with self.assertRaises(ValueError):
                        envelope.upgrade(bad)
                log = []
                with self.assertRaises(ValueError):
                    outbox.publish(log, "", {})
                self.assertEqual(log, [])
        """,
    ),
    "settings-v2": _case(
        "migration",
        """
        Migrate notification preferences to nested channel settings. Accept old
        flat patches like {"mail": False, "sms": True} and new patches like
        {"channels": {"mail": False}}. Empty patches are valid. Reject mixed
        layouts, non-dicts, unknown keys, and values other than bool and None
        with ValueError. preferences.normalize(patch) returns a new nested patch
        retaining explicit None and leaving missing fields absent. For
        profiles.effective(layers), read an iterable of patches from low to high
        priority. Missing keys inherit; None resets just that channel to its
        factory default (mail True, sms False). Return the full nested settings.
        Preserve the old flat return shape of legacy.resolve(base, override) by
        applying the same rules to those two layers. Never mutate input layers.
        """,
        {
            "preferences.py": """
            def normalize(patch):
                return patch
            """,
            "profiles.py": """
            def effective(layers):
                values = {}
                for layer in layers:
                    values.update(layer)
                return values
            """,
            "legacy.py": """
            def resolve(base, override):
                return {**base, **override}
            """,
        },
        """
        import unittest
        import preferences, profiles, legacy

        class SettingsTests(unittest.TestCase):
            def test_partial_patch(self):
                self.assertEqual(preferences.normalize({}), {"channels": {}})
                nested = {"channels": {"sms": None}}
                self.assertEqual(preferences.normalize({"sms": None}), nested)
                result = preferences.normalize(nested)
                self.assertEqual(result, nested)
                result["channels"]["sms"] = True
                self.assertEqual(nested, {"channels": {"sms": None}})

            def test_precedence_and_reset(self):
                base = {"mail": False, "sms": True}
                layer = {"channels": {"mail": None}}
                self.assertEqual(legacy.resolve(base, layer), {"mail": True, "sms": True})
                got = profiles.effective(iter([base, layer, {}, {"sms": False}]))
                self.assertEqual(got, {"channels": {"mail": True, "sms": False}})
                self.assertEqual(profiles.effective([]), got)
                self.assertEqual(base, {"mail": False, "sms": True})
                self.assertEqual(layer, {"channels": {"mail": None}})

            def test_invalid_lower_layers_are_still_errors(self):
                for bad in [{"mail": 1}, {"sms": 0}, {"channels": []}, None,
                            {"channels": {}, "mail": False}, {"channels": {"extra": True}}]:
                    with self.assertRaises(ValueError):
                        legacy.resolve(bad, {"mail": True, "sms": False})
        """,
    ),
    "quota-units": _case(
        "migration",
        """
        Migrate storage quotas across services from whole KiB to bytes.
        units.upgrade(row) must accept exactly {"limit_kib": n} or
        {"limit_bytes": n}, returning a fresh bytes record (1 KiB = 1024 bytes).
        None means unlimited in both formats. All other limits and usage values
        must be nonnegative integers, excluding bool. Raise ValueError for
        invalid inputs. Keep limits.available(row, used_bytes) returning exact
        remaining bytes floored at zero, or None for unlimited. Implement
        snapshots.export(rows, legacy=False) for a mapping of names to mixed
        quota records, returning fresh records in the selected format. Legacy
        export must reject any nonintegral KiB amount with ValueError, never
        round. Handle very large integers exactly. Never mutate inputs.
        """,
        {
            "units.py": """
            def upgrade(row):
                return {"limit_bytes": row["limit_kib"] * 1024}
            """,
            "limits.py": """
            def available(row, used_bytes):
                return row["limit_kib"] * 1024 - used_bytes
            """,
            "snapshots.py": """
            def export(rows, legacy=False):
                return dict(rows)
            """,
        },
        """
        import unittest
        import units, limits, snapshots

        class QuotaTests(unittest.TestCase):
            def test_mixed_round_trip(self):
                n = 2**70 + 7
                rows = {"x": {"limit_kib": n}, "y": {"limit_bytes": None}}
                fresh = snapshots.export(rows)
                self.assertEqual(fresh, {"x": {"limit_bytes": n * 1024},
                                         "y": {"limit_bytes": None}})
                self.assertEqual(snapshots.export(fresh, legacy=True),
                                 {"x": {"limit_kib": n}, "y": {"limit_kib": None}})
                fresh["y"]["limit_bytes"] = 2
                self.assertEqual(rows["y"], {"limit_bytes": None})

            def test_exact_limits(self):
                self.assertIsNone(limits.available({"limit_kib": None}, 300))
                self.assertEqual(limits.available({"limit_bytes": 3}, 8), 0)
                self.assertEqual(limits.available({"limit_kib": 2}, 1), 2047)
                self.assertEqual(limits.available({"limit_bytes": 0}, 0), 0)
                rows = {"a": {"limit_kib": 1}, "b": {"limit_bytes": 1025}}
                with self.assertRaises(ValueError):
                    snapshots.export(rows, True)
                self.assertEqual(rows, {"a": {"limit_kib": 1}, "b": {"limit_bytes": 1025}})

            def test_invalid(self):
                for bad in [{}, {"limit_kib": 2, "limit_bytes": 2048},
                            {"limit_bytes": False}, {"limit_bytes": 3.1}, {"limit_kib": -1}]:
                    with self.assertRaises(ValueError):
                        units.upgrade(bad)
                for bad in [None, -2, 0.1, True]:
                    with self.assertRaises(ValueError):
                        limits.available({"limit_bytes": None}, bad)
        """,
    ),
    "dependency-batches": _case(
        "design",
        """
        Design a deterministic planner for a distributed build. Graphs map string
        job names to iterables of prerequisite names. graph_ops.normalize(graph)
        returns fresh sets of prerequisites, ignoring duplicate edges and raising
        ValueError for references to absent jobs. planner.batches(graph) returns
        a list of lists, grouping all currently ready jobs in each round and
        sorting each round alphabetically. Reject any cycle with ValueError,
        even if independent jobs could run. runner.dispatch(graph, submit)
        must validate the full graph before calling submit once per batch with
        that list of jobs, returning the number of jobs sent. Propagate callback
        errors immediately. Do not mutate graph data. One-shot iterables are valid.
        """,
        {
            "graph_ops.py": """
            def normalize(graph):
                return dict(graph)
            """,
            "planner.py": """
            def batches(graph):
                return [[name] for name in sorted(graph)]
            """,
            "runner.py": """
            def dispatch(graph, submit):
                for job in graph:
                    submit([job])
                return len(graph)
            """,
        },
        """
        import unittest
        import graph_ops, planner, runner

        class BuildTests(unittest.TestCase):
            def test_diamond(self):
                graph = {"end": ["a", "b"], "b": ["src"], "a": ["src", "src"],
                         "src": [], "top": []}
                result = [["src", "top"], ["a", "b"], ["end"]]
                self.assertEqual(planner.batches(graph), result)
                self.assertEqual(graph["a"], ["src", "src"])
                seen = []
                streams = {k: iter(v) for k, v in graph.items()}
                self.assertEqual(runner.dispatch(streams, seen.append), 5)
                self.assertEqual(seen, result)
                self.assertEqual(planner.batches({}), [])

            def test_normalize(self):
                graph = {"a": {"b"}, "b": []}
                out = graph_ops.normalize(graph)
                self.assertEqual(out, {"a": {"b"}, "b": set()})
                out["a"].clear()
                self.assertEqual(graph["a"], {"b"})
                with self.assertRaises(ValueError):
                    graph_ops.normalize({"a": ["missing"]})

            def test_no_partial_dispatch(self):
                for invalid in [{"a": ["b"]}, {"a": ["a"]}, {"a": ["b"], "b": ["a"]}]:
                    seen = []
                    with self.assertRaises(ValueError):
                        runner.dispatch({"free": [], **invalid}, seen.append)
                    self.assertEqual(seen, [])

            def test_callback_failure(self):
                seen = []
                def submit(batch):
                    seen.append(batch)
                    raise LookupError()
                with self.assertRaises(LookupError):
                    runner.dispatch({"b": ["a"], "a": []}, submit)
                self.assertEqual(seen, [["a"]])
        """,
    ),
    "stock-journal": _case(
        "design",
        """
        Design a stock journal with rollback and safe replay. Entries are triples
        (event_id, sku, delta) with nonempty string identifiers and a nonzero
        integer delta excluding bool. journal.pending(seen, entries) consumes an
        iterable and returns a list of new triples in order. seen maps event IDs
        to (sku, delta) pairs. Ignore exact repeats against seen and within the
        batch; reject a reused ID with different details. stock.project(stock,
        entries) applies each supplied delta in order to a fresh stock dict,
        treating new SKUs as zero. Keep zero balances and reject even temporary
        negative balances. Neither helper mutates inputs. inventory.commit(stock,
        seen, entries) deduplicates, applies and records the entire batch in both
        supplied dicts in place, returning the number of new events. All failures
        above must raise ValueError and leave both dicts unchanged.
        """,
        {
            "journal.py": """
            def pending(seen, entries):
                return [row for row in entries if row[0] not in seen]
            """,
            "stock.py": """
            def project(stock, entries):
                for _, sku, delta in entries:
                    stock[sku] = stock.get(sku, 0) + delta
                return stock
            """,
            "inventory.py": """
            def commit(stock, seen, entries):
                for event, sku, delta in entries:
                    stock[sku] = stock.get(sku, 0) + delta
                    seen[event] = (sku, delta)
                return len(seen)
            """,
        },
        """
        import unittest
        import journal, stock, inventory

        class StockTests(unittest.TestCase):
            def test_idempotency(self):
                data, seen = {}, {"e": ("b", 1)}
                rows = [("e", "b", 1), ("f", "a", 3), ("f", "a", 3), ("g", "a", -3)]
                self.assertEqual(journal.pending(seen, iter(rows)), [rows[1], rows[3]])
                self.assertEqual(seen, {"e": ("b", 1)})
                self.assertEqual(inventory.commit(data, seen, iter(rows)), 2)
                self.assertEqual(data, {"a": 0})
                self.assertEqual(seen, {"e": ("b", 1), "f": ("a", 3), "g": ("a", -3)})
                self.assertEqual(inventory.commit(data, seen, rows), 0)

            def test_projection(self):
                before = {"x": 4}
                self.assertEqual(stock.project(before, [("e", "x", -2)]), {"x": 2})
                self.assertEqual(before, {"x": 4})
                with self.assertRaises(ValueError):
                    stock.project(before, [("f", "x", -5), ("g", "x", 1)])
                self.assertEqual(before, {"x": 4})

            def test_abort(self):
                for bad in [("f", "x", 2), ("e", "z", 1), ("h", "x", -3),
                            ("", "x", 1), ("h", "", 1), ("h", "x", True), ("h", "x", 0)]:
                    data, seen = {"x": 1}, {"e": ("x", 1)}
                    with self.assertRaises(ValueError):
                        inventory.commit(data, seen, [("f", "x", 1), bad, ("g", "x", 9)])
                    self.assertEqual(data, {"x": 1})
                    self.assertEqual(seen, {"e": ("x", 1)})
        """,
    ),
    "retry-queue": _case(
        "design",
        """
        Design a retry queue for an in-memory worker. Jobs are tuples
        (name, due, failures) with integer times and nonnegative failure counts.
        queue_ops.take(jobs, now) returns (job_or_None, remaining_list). Pick
        the earliest due job with due <= now, breaking ties by input position.
        Remove only that occurrence and keep the remaining order. Implement
        backoff.retry(job, now, limit) for a failed attempt. Increment failures,
        dropping the job (return None) if the count reaches limit. Otherwise
        schedule it at now + 2**old_failures. limit must be a positive integer
        excluding bool. worker.tick(jobs, now, limit, send) validates limit before
        any callback, tries at most one ready job via send(name), and returns a
        new list. Discard successes. On TimeoutError only, append a retry when
        allowed. Propagate other exceptions. Invalid limits raise ValueError.
        No operation may mutate the input list.
        """,
        {
            "queue_ops.py": """
            def take(jobs, now):
                return (jobs[0], jobs[1:]) if jobs else (None, [])
            """,
            "backoff.py": """
            def retry(job, now, limit):
                name, due, failures = job
                return name, due + 1, failures + 1
            """,
            "worker.py": """
            def tick(jobs, now, limit, send):
                if jobs:
                    send(jobs[0][0])
                return jobs[1:]
            """,
        },
        """
        import unittest
        import queue_ops, backoff, worker

        class QueueTests(unittest.TestCase):
            def test_stable_ties(self):
                x, y, z = ("x", 9, 0), ("y", 5, 1), ("a", 5, 0)
                jobs = [x, y, z, y]
                self.assertEqual(queue_ops.take(jobs, 5), (y, [x, z, y]))
                self.assertEqual(queue_ops.take(jobs, 4), (None, jobs))
                seen = []
                self.assertEqual(worker.tick(jobs, 4, 2, seen.append), jobs)
                self.assertEqual(worker.tick(jobs, 5, 2, seen.append), [x, z, y])
                self.assertEqual(seen, ["y"])
                self.assertEqual(jobs, [x, y, z, y])

            def test_timeout(self):
                def timeout(name):
                    raise TimeoutError()
                jobs = [("a", 1, 2), ("b", 2, 0)]
                self.assertEqual(worker.tick(jobs, 8, 4, timeout), [jobs[1], ("a", 12, 3)])
                self.assertEqual(worker.tick(jobs, 8, 3, timeout), [jobs[1]])
                self.assertEqual(backoff.retry(jobs[1], 7, 2), ("b", 8, 1))
                self.assertIsNone(backoff.retry(jobs[0], 7, 2))
                self.assertEqual(jobs, [("a", 1, 2), ("b", 2, 0)])

            def test_errors(self):
                def fail(name):
                    raise OSError("other")
                jobs = [("x", 0, 0)]
                with self.assertRaises(OSError):
                    worker.tick(jobs, 0, 3, fail)
                for bad in [0, -1, True, 1.25]:
                    with self.assertRaises(ValueError):
                        worker.tick(jobs, 0, bad, fail)
                    with self.assertRaises(ValueError):
                        backoff.retry(jobs[0], 0, bad)
        """,
    ),
}


def _solution(**modules):
    return {name + ".py": dedent(source).lstrip("\n") for name, source in modules.items()}


SOLUTIONS = {
    "catalog-aliases": _solution(
        catalog_key="""
        def resolve(name, aliases):
            seen = set()
            while isinstance(name, str):
                key = name.strip().casefold()
                if not key or key in seen:
                    break
                if key not in aliases:
                    return key
                seen.add(key)
                name = aliases[key]
            raise ValueError("alias")
        """,
        products="""
        import catalog_key

        def find(catalog, name, aliases=None):
            return catalog.get(catalog_key.resolve(name, aliases or {}))
        """,
        counts="""
        import catalog_key

        def aggregate(entries, aliases=None):
            result = {}
            for name, n in entries:
                key = catalog_key.resolve(name, aliases or {})
                result[key] = result.get(key, 0) + n
            return result
        """,
    ),
    "slot-conflicts": _solution(
        slots="""
        def merge(bookings):
            spans = list(bookings)
            for a, b in spans:
                if type(a) is not int or type(b) is not int or a >= b:
                    raise ValueError("invalid slot")
            out = []
            for a, b in sorted(spans):
                if out and a <= out[-1][1]:
                    out[-1] = out[-1][0], max(b, out[-1][1])
                else:
                    out.append((a, b))
            return out
        """,
        calendar_view="""
        import slots

        def free(window, bookings):
            cursor, end = slots.merge([window])[0]
            result = []
            for left, right in slots.merge(bookings):
                if left >= end:
                    break
                if cursor < left:
                    result.append((cursor, left))
                cursor = max(cursor, right)
            if cursor < end:
                result.append((cursor, end))
            return result
        """,
        booking="""
        import slots

        def can_book(slot, bookings):
            a, b = slots.merge([slot])[0]
            return all(right <= a or left >= b for left, right in slots.merge(bookings))
        """,
    ),
    "nested-prices": _solution(
        costs="""
        def quantity(n):
            if type(n) is not int or n <= 0:
                raise ValueError("quantity")
            return n

        def total(name, prices, bundles):
            def price(key, path):
                if key in prices:
                    return prices[key]
                if key in path:
                    raise ValueError("cycle")
                return sum(quantity(n) * price(child, path | {key})
                           for child, n in bundles[key].items())
            return price(name, set())
        """,
        checkout="""
        import costs

        def quote(basket, prices, bundles=None):
            return sum(costs.quantity(n) * costs.total(k, prices, bundles or {})
                       for k, n in basket.items())
        """,
        tags="""
        import costs

        def label(name, prices, bundles=None):
            dollars, cents = divmod(costs.total(name, prices, bundles or {}), 100)
            return f"${dollars}.{cents:02d}"
        """,
    ),
    "event-envelope": _solution(
        envelope="""
        from copy import deepcopy

        def upgrade(record):
            if not isinstance(record, dict):
                raise ValueError("record")
            if set(record) == {"id", "data"}:
                body = record["data"]
            elif (set(record) == {"version", "id", "payload"} and
                  type(record["version"]) is int and record["version"] == 2):
                body = record["payload"]
            else:
                raise ValueError("layout")
            key = record["id"]
            if not isinstance(key, str) or not key or not isinstance(body, dict):
                raise ValueError("event")
            return {"version": 2, "id": key, "payload": deepcopy(body)}
        """,
        outbox="""
        import envelope

        def publish(log, id, data):
            log.append(envelope.upgrade({"id": id, "data": data}))
        """,
        inbox="""
        import envelope

        def collect(records):
            by_id = {}
            for record in records:
                item = envelope.upgrade(record)
                key, body = item["id"], item["payload"]
                if by_id.setdefault(key, body) != body:
                    raise ValueError("conflict")
            return list(by_id.values())
        """,
    ),
    "settings-v2": _solution(
        preferences="""
        DEFAULTS = {"mail": True, "sms": False}

        def normalize(patch):
            if not isinstance(patch, dict):
                raise ValueError("patch")
            fields = patch["channels"] if set(patch) == {"channels"} else patch
            if not isinstance(fields, dict) or fields.keys() - DEFAULTS.keys():
                raise ValueError("keys")
            if any(v is not None and type(v) is not bool for v in fields.values()):
                raise ValueError("value")
            return {"channels": dict(fields)}
        """,
        profiles="""
        from preferences import DEFAULTS, normalize

        def effective(layers):
            values = DEFAULTS.copy()
            for layer in layers:
                for k, v in normalize(layer)["channels"].items():
                    values[k] = DEFAULTS[k] if v is None else v
            return {"channels": values}
        """,
        legacy="""
        from profiles import effective

        def resolve(base, override):
            return effective([base, override])["channels"]
        """,
    ),
    "quota-units": _solution(
        units="""
        def amount(n):
            if type(n) is not int or n < 0:
                raise ValueError("amount")
            return n

        def upgrade(row):
            if not isinstance(row, dict) or set(row) not in ({"limit_kib"}, {"limit_bytes"}):
                raise ValueError("shape")
            key, n = next(iter(row.items()))
            factor = 1024 if key == "limit_kib" else 1
            return {"limit_bytes": None if n is None else amount(n) * factor}
        """,
        limits="""
        import units

        def available(row, used_bytes):
            units.amount(used_bytes)
            n = units.upgrade(row)["limit_bytes"]
            return None if n is None else max(0, n - used_bytes)
        """,
        snapshots="""
        import units

        def export(rows, legacy=False):
            result = {key: units.upgrade(row) for key, row in rows.items()}
            if legacy:
                for key, row in result.items():
                    n = row["limit_bytes"]
                    if n is not None and n % 1024:
                        raise ValueError("precision")
                    result[key] = {"limit_kib": None if n is None else n // 1024}
            return result
        """,
    ),
    "dependency-batches": _solution(
        graph_ops="""
        def normalize(graph):
            result = {name: set(deps) for name, deps in graph.items()}
            if any(deps - result.keys() for deps in result.values()):
                raise ValueError("unknown job")
            return result
        """,
        planner="""
        from graph_ops import normalize

        def batches(graph):
            jobs = normalize(graph)
            rounds = []
            while jobs:
                ready = sorted(name for name, deps in jobs.items() if not deps)
                if not ready:
                    raise ValueError("cycle")
                rounds.append(ready)
                for name in ready:
                    del jobs[name]
                for deps in jobs.values():
                    deps.difference_update(ready)
            return rounds
        """,
        runner="""
        from planner import batches

        def dispatch(graph, submit):
            for batch in batches(graph):
                submit(batch)
            return len(graph)
        """,
    ),
    "stock-journal": _solution(
        journal="""
        def validate(event, sku, delta):
            if not all(isinstance(s, str) and s for s in (event, sku)):
                raise ValueError("id")
            if type(delta) is not int or delta == 0:
                raise ValueError("delta")

        def pending(seen, entries):
            known = seen.copy()
            result = []
            for event, sku, delta in entries:
                validate(event, sku, delta)
                if event not in known:
                    known[event] = (sku, delta)
                    result.append((event, sku, delta))
                elif known[event] != (sku, delta):
                    raise ValueError("conflict")
            return result
        """,
        stock="""
        from journal import validate

        def project(stock, entries):
            out = stock.copy()
            for event, sku, delta in entries:
                validate(event, sku, delta)
                out[sku] = out.get(sku, 0) + delta
                if out[sku] < 0:
                    raise ValueError("shortage")
            return out
        """,
        inventory="""
        from journal import pending
        from stock import project

        def commit(stock, seen, entries):
            new = pending(seen, entries)
            stock.update(project(stock, new))
            seen.update({event: (sku, n) for event, sku, n in new})
            return len(new)
        """,
    ),
    "retry-queue": _solution(
        queue_ops="""
        def take(jobs, now):
            rest = list(jobs)
            ready = ((job[1], i) for i, job in enumerate(jobs) if job[1] <= now)
            first = min(ready, default=None)
            return (rest.pop(first[1]) if first else None), rest
        """,
        backoff="""
        def check(limit):
            if type(limit) is not int or limit <= 0:
                raise ValueError("limit")

        def retry(job, now, limit):
            check(limit)
            name, _, failures = job
            if failures + 1 < limit:
                return name, now + 2**failures, failures + 1
        """,
        worker="""
        import queue_ops, backoff

        def tick(jobs, now, limit, send):
            backoff.check(limit)
            job, rest = queue_ops.take(jobs, now)
            if job is not None:
                try:
                    send(job[0])
                except TimeoutError:
                    next_job = backoff.retry(job, now, limit)
                    if next_job:
                        rest.append(next_job)
            return rest
        """,
    ),
}
