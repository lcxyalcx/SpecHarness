import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from specharness import store as persistence
from specharness.store import Store

PRICES = {"weak": {"input": 1, "output": 2}, "strong": {"input": 3, "output": 4}}


def decision(route="review"):
    return {
        "route": route,
        "reason": "Reviewed segments",
        "drafted_segments": 2,
        "reviewed_segments": 2,
        "accepted_segments": 1,
        "repaired_segments": 1,
        "segments": [
            {"id": "text.1", "kind": "text", "status": "accepted", "label": "Text"},
            {"id": "tool.1", "kind": "tool", "status": "repaired", "label": "Tool"},
        ],
        "calls": [
            {"role": "weak", "phase": "draft", "input_tokens": 100, "output_tokens": 20},
            {"role": "strong", "phase": "review", "input_tokens": 100, "output_tokens": 50},
        ],
    }


def test_restart_costs_outcomes_and_quality(tmp_path):
    path = tmp_path / "subdir" / "records.db"
    store = Store(path)
    assert store.next_step("a") == 1
    store.record("a", 1, decision(), 15, PRICES)
    store.record("b", 1, decision("weak"), 12, PRICES)
    store.record("c", 1, decision("strong"), 9, PRICES)
    store.set_outcome("a", "success")
    store.set_outcome("b", "failed")
    store.close()
    store = Store(path)
    overview = store.overview()
    metrics = overview["metrics"]
    assert metrics["steps"] == 3
    assert metrics["accepted_segments"] == 3
    assert metrics["reviewed_segments"] == 6
    assert metrics["acceptance_rate"] == 0.5
    assert metrics["completed_tasks"] == 2
    assert metrics["task_success_rate"] == 0.5
    assert metrics["avg_step_cost_usd"] == pytest.approx(0.00064)
    assert metrics["total_cost_usd"] == pytest.approx(0.00192)
    assert overview["routes"] == {"weak": 1, "review": 1, "strong": 1}
    detail = store.session_detail("a")
    assert detail["status"] == "success"
    assert detail["steps"][0]["duration_ms"] == 15
    assert detail["steps"][0]["segments"] == decision()["segments"]
    assert detail["steps"][0]["calls"][0]["cost_usd"] == pytest.approx(0.00014)
    assert store.next_step("a") == 2
    store.set_outcome("b", "open")
    assert store.overview()["metrics"]["task_success_rate"] == 1
    assert store.session_detail("does-not-exist") is None
    with pytest.raises(KeyError):
        store.set_outcome("does-not-exist", "success")
    with pytest.raises(ValueError):
        store.set_outcome("a", "unknown")
    store.close()


def test_recent_routes_show_this_sessions_latest_recorded_steps_in_order(tmp_path):
    store = Store(tmp_path / "recent.db")
    try:
        assert store.recent_routes("new") == []
        store.record("another", 1, decision("strong"), 9, PRICES)
        for step in range(1, 15):
            result = decision("weak" if step % 2 else "review")
            if step == 13:
                result["status"] = "failed"
            store.record("chat", step, result, 10, PRICES)

        recent = store.recent_routes("chat")
        assert [r["index"] for r in recent] == list(range(3, 15))
        assert recent[-2:] == [
            {"index": 13, "route": "weak", "status": "failed"},
            {"index": 14, "route": "review", "status": "completed"},
        ]
    finally:
        store.close()


def test_unknown_usage_and_failure_are_not_false_zeros_or_successes(tmp_path):
    store = Store(tmp_path / "db")
    initial = store.overview()["metrics"]
    assert initial["acceptance_rate"] is None
    assert initial["task_success_rate"] is None
    assert initial["avg_step_cost_usd"] is None
    store.record("a", 1, decision(), 10, PRICES)
    missing_price = {"strong": {"input": None, "output": 4}, "weak": PRICES["weak"]}
    store.record("a", 2, decision(), 10, missing_price)
    failed = decision()
    failed["status"] = "failed"
    failed["calls"][1].pop("output_tokens")
    store.record("a", 3, failed, 11, PRICES)
    detail = store.session_detail("a")
    assert detail["cost_usd"] is None
    assert detail["steps"][2]["calls"][1]["output_tokens"] is None
    assert detail["steps"][1]["calls"][0]["cost_usd"] == pytest.approx(0.00014)
    metrics = store.overview()["metrics"]
    assert metrics["steps"] == 3 and metrics["failed_steps"] == 1
    assert metrics["accepted_segments"] == 2 and metrics["reviewed_segments"] == 4
    assert metrics["total_cost_usd"] is None and metrics["unpriced_steps"] == 2
    assert metrics["known_cost_usd"] == pytest.approx(0.00064 + 2 * 0.00014)
    assert metrics["avg_step_cost_usd"] == pytest.approx(0.00064)
    assert metrics["completed_tasks"] == 0 and metrics["task_success_rate"] is None
    unknown = decision()
    unknown.pop("reviewed_segments")
    store.record("a", 4, unknown, 13, PRICES)
    assert store.overview()["metrics"]["reviewed_segments"] is None
    assert store.overview()["metrics"]["acceptance_rate"] is None
    store.close()


def test_zero_usage_is_known_and_audit_excludes_content(tmp_path):
    path = tmp_path / "db"
    store = Store(path)
    sensitive = "private-user-sentinel"
    value = decision()
    value["messages"] = [sensitive]
    value["requested_route"] = "auto"
    value["segments"][1]["reason"] = "a" * 300
    value["segments"][0]["content"] = sensitive
    value["calls"] = [
        {
            "role": "weak",
            "phase": "draft",
            "input_tokens": 0,
            "output_tokens": 0,
            "prompt": sensitive,
        }
    ]
    store.record("a", 1, value, 0, PRICES, response={"content": sensitive})
    detail = store.session_detail("a")
    assert detail["cost_usd"] == 0
    assert detail["steps"][0]["requested_route"] == "auto"
    assert detail["steps"][0]["segments"][1]["reason"] == "a" * 180
    assert sensitive not in json.dumps(store.session_detail("a"))
    store.close()
    with sqlite3.connect(path) as db:
        assert sensitive not in "".join(db.iterdump())


def test_idempotence_under_concurrency_eviction_and_conflicting_signature(tmp_path, monkeypatch):
    monkeypatch.setattr(persistence, "CACHE_ENTRIES", 1)
    path = tmp_path / "db"
    stores = [Store(path), Store(path)]
    value = {**decision(), "request_hash": "sha256-same"}
    reply = {"choices": [{"message": {"content": "cached sensitive response"}}]}

    def write(index):
        return stores[index % 2].record("s", 1, value, 3, PRICES, request_id="key1", response=reply)

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(write, range(12))) == [1] * 12
    store = stores[0]
    assert store.overview()["metrics"]["steps"] == 1
    assert store.get_cached("s", "key1")["response"] == reply
    assert store.get_cached("s", "key1")["decision"]["request_hash"] == "sha256-same"
    assert store.get_cached("different-session", "key1") is None
    assert "cached sensitive response" not in json.dumps(store.session_detail("s"))
    with pytest.raises(ValueError, match="different request"):
        store.record("s", 2, {**value, "request_hash": "another"}, 1, PRICES, request_id="key1")
    store.record("s", 2, value, 3, PRICES, request_id="key2", response=reply)
    assert store.get_cached("s", "key1")["expired"]
    assert store.get_cached("s", "key1")["response"] is None
    assert store.get_cached("s", "key2")["response"] == reply
    assert write(1) == 1 and store.next_step("s") == 3
    for instance in stores:
        instance.close()


def test_failed_replay_serialization_rolls_back_entire_step(tmp_path):
    store = Store(tmp_path / "db")
    with pytest.raises(TypeError):
        store.record("s", 1, decision(), 1, PRICES, request_id="retry", response=object())
    assert store.get_cached("s", "retry") is None
    assert store.next_step("s") == 1
    assert store.session_detail("s") is None
    store.close()
