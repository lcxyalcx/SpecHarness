"""SQLite persistence for task outcomes, routing telemetry, and bounded replay."""

import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

ROUTES = ("weak", "review", "strong")
COUNTERS = (
    "drafted_segments",
    "reviewed_segments",
    "accepted_segments",
    "repaired_segments",
    "noop_segments",
    "ignored_unchanged_arguments",
)
CACHE_ENTRIES = 128
CACHE_ENTRY_BYTES = 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','success','failed')),
    elapsed_ms REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS steps (
    session_id TEXT NOT NULL REFERENCES sessions(id),
    step_index INTEGER NOT NULL CHECK(step_index > 0),
    request_id TEXT,
    request_hash TEXT,
    route TEXT,
    status TEXT NOT NULL CHECK(status IN ('completed','failed')),
    telemetry TEXT NOT NULL,
    duration_ms REAL,
    cost_usd REAL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (session_id, step_index),
    UNIQUE (session_id, request_id)
);
CREATE TABLE IF NOT EXISTS replay (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    step_index INTEGER NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE (session_id, step_index),
    FOREIGN KEY (session_id, step_index) REFERENCES steps(session_id, step_index)
);
"""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _number(value):
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return value
    return None


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _usage(call, prices):
    info = {
        k: call[k]
        for k in ("role", "phase", "attempt", "status", "model", "route_reason")
        if k in call
    }
    info["input_tokens"] = _count(call.get("input_tokens"))
    if call.get("status") == "invalid" and isinstance(call.get("invalid_reason"), str):
        info["invalid_reason"] = call["invalid_reason"][:180]
    if call.get("phase") == "review" and isinstance(call.get("handoff_reason"), str):
        info["handoff_reason"] = call["handoff_reason"][:180]
    info["output_tokens"] = _count(call.get("output_tokens"))
    rate = (prices or {}).get(call.get("role")) or {}
    rates = [_number(rate.get(key)) for key in ("input", "output")]
    values = (info["input_tokens"], info["output_tokens"], *rates)
    info["cost_usd"] = (
        None
        if None in values
        else ((info["input_tokens"] * rates[0] + info["output_tokens"] * rates[1]) / 1_000_000)
    )
    return info


def _telemetry(decision, prices):
    # The engine emits fixed reason/label strings. Never serialize arbitrary
    # decision or provider fields into the permanent activity history.
    report = {field: _count(decision.get(field)) for field in COUNTERS}
    report["reason"] = decision.get("reason")
    if decision.get("requested_route") in ("auto", *ROUTES):
        report["requested_route"] = decision["requested_route"]
    if decision.get("worker") == "delegate":
        report["worker"] = decision["worker"]
    if assessment := decision.get("task_assessment"):
        report["task_assessment"] = {
            key: assessment[key]
            for key in (
                "source",
                "kind",
                "complexity",
                "estimated_steps",
                "signals",
                "initial_route",
            )
        }
    report["segments"] = []
    for segment in decision.get("segments") or []:
        entry = {k: segment[k] for k in ("id", "kind", "label", "status") if k in segment}
        if entry.get("status") == "repaired" and isinstance(segment.get("reason"), str):
            entry["reason"] = segment["reason"][:180]
        unchanged = _count(segment.get("ignored_unchanged_arguments"))
        if unchanged:
            entry["ignored_unchanged_arguments"] = unchanged
            if entry.get("status") == "accepted":
                entry["reason"] = "重复原值，无有效修改"
        report["segments"].append(entry)
    calls = [_usage(call, prices) for call in decision.get("calls") or []]
    report["calls"] = calls
    costs = [call["cost_usd"] for call in calls]
    report["known_cost_usd"] = sum(value for value in costs if value is not None)
    cost = sum(costs) if calls and None not in costs else None
    return report, cost


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _cost_summary(total, priced, known_cost):
    known_cost = known_cost or 0.0
    return {
        "cost_usd": known_cost if priced == total else None,
        "known_cost_usd": known_cost,
        "priced_steps": priced,
        "unpriced_steps": total - priced,
    }


class Store:
    """One thread-safe connection per store, including for in-memory databases."""

    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._db = sqlite3.connect(path, timeout=15, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)
        columns = self._db.execute("PRAGMA table_info(sessions)").fetchall()
        if all(column["name"] != "elapsed_ms" for column in columns):
            with self._db:
                self._db.execute("ALTER TABLE sessions ADD COLUMN elapsed_ms REAL")

    def close(self):
        with self._lock:
            self._db.close()

    def next_step(self, session_id):
        with self._lock:
            return self._db.execute(
                "SELECT COALESCE(MAX(step_index), 0) + 1 FROM steps WHERE session_id=?",
                (session_id,),
            ).fetchone()[0]

    def record(
        self,
        session_id,
        step_index,
        decision,
        duration_ms,
        prices,
        *,
        request_id=None,
        response=None,
    ):
        if not session_id or _count(step_index) in (None, 0):
            raise ValueError("A session ID and positive step index are required")
        if request_id is not None and not request_id:
            raise ValueError("Request ID cannot be empty")
        fingerprint = decision.get("request_hash") if request_id is not None else None
        status = "failed" if decision.get("status") == "failed" else "completed"
        route = decision.get("route")
        if route not in ROUTES and (route is not None or status != "failed"):
            raise ValueError("Unknown decision route")
        report, cost = _telemetry(decision, prices)
        now = _now()
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            if request_id is not None:
                prior = self._db.execute(
                    """SELECT step_index, request_hash FROM steps
                       WHERE session_id=? AND request_id=?""",
                    (session_id, request_id),
                ).fetchone()
                if prior:
                    if fingerprint != prior["request_hash"]:
                        raise ValueError("Request ID already used with a different request")
                    return prior["step_index"]
            self._db.execute(
                """INSERT INTO sessions(id, created_at, updated_at) VALUES (?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at, elapsed_ms=NULL""",
                (session_id, now, now),
            )
            self._db.execute(
                """INSERT INTO steps(session_id, step_index, request_id, request_hash,
                       route, status, telemetry, duration_ms, cost_usd, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    step_index,
                    request_id,
                    fingerprint,
                    route,
                    status,
                    _encode(report),
                    _number(duration_ms),
                    cost,
                    now,
                ),
            )
            if request_id is not None and response is not None:
                payload = _encode({"response": response, "decision": decision})
                if len(payload.encode("utf-8")) <= CACHE_ENTRY_BYTES:
                    self._db.execute(
                        "INSERT INTO replay(session_id, step_index, payload) VALUES (?,?,?)",
                        (session_id, step_index, payload),
                    )
                    self._db.execute(
                        """DELETE FROM replay WHERE id IN
                           (SELECT id FROM replay ORDER BY id DESC LIMIT -1 OFFSET ?)""",
                        (CACHE_ENTRIES,),
                    )
        return step_index

    def get_cached(self, session_id, request_id):
        if not request_id:
            return None
        with self._lock:
            row = self._db.execute(
                """SELECT s.step_index, s.request_hash, r.payload FROM steps s
                   LEFT JOIN replay r USING(session_id, step_index)
                   WHERE s.session_id=? AND s.request_id=?""",
                (session_id, request_id),
            ).fetchone()
        if row is None:
            return None
        if row["payload"] is None:
            return {
                "index": row["step_index"],
                "expired": True,
                "response": None,
                "decision": {"request_hash": row["request_hash"]},
            }
        return {"index": row["step_index"], "expired": False, **json.loads(row["payload"])}

    def set_outcome(self, session_id, status, *, elapsed_ms=None):
        if status not in ("open", "success", "failed"):
            raise ValueError("Outcome must be open, success, or failed")
        if elapsed_ms is not None and (status == "open" or not _number(elapsed_ms)):
            raise ValueError("elapsed_ms must be a positive finite number for a finished task")
        with self._lock, self._db:
            updated = self._db.execute(
                """UPDATE sessions SET status=?, updated_at=?,
                   elapsed_ms=CASE WHEN ?='open' THEN NULL ELSE COALESCE(?, elapsed_ms) END
                   WHERE id=?""",
                (status, _now(), status, elapsed_ms, session_id),
            )
            if not updated.rowcount:
                raise KeyError(session_id)
        return status

    def register_session(self, session_id):
        now = _now()
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO sessions(id, created_at, updated_at) VALUES (?, ?, ?)",
                (session_id, now, now),
            )

    def overview(self):
        with self._lock, self._db:
            self._db.execute("BEGIN")
            sessions = []
            for row in self._db.execute(
                """SELECT s.id, s.status, s.updated_at, COUNT(t.step_index) AS steps,
                          COUNT(t.cost_usd) AS priced,
                          SUM(COALESCE(json_extract(t.telemetry, '$.known_cost_usd'),
                                       t.cost_usd)) AS known_cost
                   FROM sessions s LEFT JOIN steps t ON t.session_id=s.id GROUP BY s.id
                   ORDER BY s.updated_at DESC, s.id"""
            ):
                sessions.append(
                    {
                        **{k: row[k] for k in ("id", "status", "updated_at", "steps")},
                        **_cost_summary(row["steps"], row["priced"], row["known_cost"]),
                    }
                )
            tally = self._db.execute(
                """SELECT COUNT(*) AS steps, COUNT(cost_usd) AS priced,
                          SUM(COALESCE(json_extract(telemetry, '$.known_cost_usd'),
                                       cost_usd)) AS known_cost,
                          AVG(cost_usd) AS mean_cost,
                          COUNT(CASE WHEN status='failed' THEN 1 END) AS failed
                   FROM steps"""
            ).fetchone()
            counters = self._db.execute(
                """SELECT COUNT(*) AS n,
                       COUNT(json_extract(telemetry, '$.reviewed_segments')) AS n_reviewed,
                       SUM(json_extract(telemetry, '$.reviewed_segments')) AS reviewed,
                       COUNT(json_extract(telemetry, '$.accepted_segments')) AS n_accepted,
                       SUM(json_extract(telemetry, '$.accepted_segments')) AS accepted
                   FROM steps WHERE status='completed'"""
            ).fetchone()
            routes = dict.fromkeys(ROUTES, 0)
            activity = [
                dict(row)
                for row in self._db.execute(
                    """SELECT strftime('%Y-%m-%dT%H:00:00Z', created_at) AS hour,
                              route, COUNT(*) AS steps FROM steps
                       WHERE created_at >= strftime('%Y-%m-%dT%H:00:00', 'now', '-7 days')
                             AND route IN ('weak','review','strong')
                       GROUP BY hour, route ORDER BY hour, route"""
                )
            ]
            routes.update(
                dict(
                    self._db.execute(
                        "SELECT route, COUNT(*) FROM steps WHERE route IS NOT NULL GROUP BY route"
                    )
                )
            )
        completed = sum(s["status"] != "open" for s in sessions)
        successes = sum(s["status"] == "success" for s in sessions)
        reviewed = (counters["reviewed"] or 0) if counters["n_reviewed"] == counters["n"] else None
        accepted = (counters["accepted"] or 0) if counters["n_accepted"] == counters["n"] else None
        costs = _cost_summary(tally["steps"], tally["priced"], tally["known_cost"])
        return {
            "metrics": {
                "steps": tally["steps"],
                "failed_steps": tally["failed"],
                "reviewed_segments": reviewed,
                "accepted_segments": accepted,
                "acceptance_rate": accepted / reviewed
                if reviewed and accepted is not None
                else None,
                "avg_step_cost_usd": tally["mean_cost"],
                "total_cost_usd": costs.pop("cost_usd"),
                **costs,
                "completed_tasks": completed,
                "task_success_rate": successes / completed if completed else None,
            },
            "sessions": sessions,
            "routes": routes,
            "activity": activity,
        }

    def recent_routes(self, session_id):
        """The conversation header shows only the last twelve recorded decisions."""
        with self._lock:
            rows = self._db.execute(
                """SELECT step_index AS 'index', route, status FROM steps
                   WHERE session_id=? ORDER BY step_index DESC LIMIT 12""",
                (session_id,),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def session_detail(self, session_id):
        with self._lock, self._db:
            self._db.execute("BEGIN")
            session = self._db.execute(
                "SELECT id, status, created_at, updated_at, elapsed_ms FROM sessions WHERE id=?",
                (session_id,),
            ).fetchone()
            if session is None:
                return None
            steps = []
            for row in self._db.execute(
                """SELECT step_index AS 'index', route, status, telemetry, duration_ms, cost_usd,
                   created_at FROM steps WHERE session_id=? ORDER BY step_index""",
                (session_id,),
            ):
                data = dict(row)
                data.update(json.loads(data.pop("telemetry")))
                steps.append(data)
        priced = sum(step["cost_usd"] is not None for step in steps)
        subtotal = sum(step.get("known_cost_usd", step["cost_usd"] or 0) for step in steps)
        return {
            **dict(session),
            "steps": steps,
            **_cost_summary(len(steps), priced, subtotal),
        }
