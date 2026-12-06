"""Tests for the deterministic monitor. Run: python3 -m tests.test_monitor
(or: python3 tests/test_monitor.py). No third-party dependency needed.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from monitor import analyse, check_worker, classify_error  # noqa: E402


def test_healthy_worker():
    now = datetime(2026, 12, 6, 9, 30, tzinfo=timezone.utc)
    worker = {"id": "w1", "last_heartbeat_at": "2026-12-06T09:29:30Z",
              "token_used": 1000, "token_budget": 100000,
              "errors_5m": 0, "requests_5m": 100, "latency_ms_p95": 120}
    assert check_worker(worker, now) == []


def test_stale_heartbeat_is_critical():
    now = datetime(2026, 12, 6, 9, 30, tzinfo=timezone.utc)
    worker = {"id": "w2", "last_heartbeat_at": "2026-12-06T09:20:00Z"}
    alerts = check_worker(worker, now)
    assert len(alerts) == 1 and alerts[0]["level"] == "critical"
    assert alerts[0]["metric"] == "heartbeat"


def test_token_budget_thresholds():
    now = datetime(2026, 12, 6, 9, 30, tzinfo=timezone.utc)
    warn = {"id": "w3", "last_heartbeat_at": "2026-12-06T09:29:30Z",
            "token_used": 85000, "token_budget": 100000}
    crit = {"id": "w4", "last_heartbeat_at": "2026-12-06T09:29:30Z",
            "token_used": 91000, "token_budget": 100000}
    assert check_worker(warn, now)[0]["level"] == "warning"
    assert check_worker(crit, now)[0]["level"] == "critical"


def test_error_rate_and_classification():
    assert classify_error("429 Too Many Requests") == "rate-limit"
    assert classify_error("TurnTimeoutError: timed out after 90s") == "timeout"
    assert classify_error("something odd") == "unknown"
    now = datetime(2026, 12, 6, 9, 30, tzinfo=timezone.utc)
    worker = {"id": "w5", "last_heartbeat_at": "2026-12-06T09:29:30Z",
              "errors_5m": 5, "requests_5m": 20,
              "last_error": "429 rate limit"}
    alerts = check_worker(worker, now)
    assert len(alerts) == 1 and alerts[0]["level"] == "critical"
    assert "rate-limit" in alerts[0]["evidence"]


def test_fixture_scenario():
    import json
    data = json.loads(Path(__file__).resolve().parent.parent.joinpath(
        "fixtures", "scenario.json").read_text(encoding="utf-8"))
    # Fixture timestamps are relative to when it was generated; use its
    # own generated_at as "now" so the test is time-independent.
    now = datetime.fromisoformat(data["generated_at"].replace("Z", "+00:00"))
    report = analyse(data, now=now)
    assert report["status"] == "critical"
    assert report["workers_checked"] == 3
    metrics = {a["metric"] for a in report["alerts"]}
    assert {"heartbeat", "token_budget", "error_rate_5m", "latency_p95_ms"} <= metrics


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("All tests passed.")
