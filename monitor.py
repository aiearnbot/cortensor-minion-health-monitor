"""
Minion Health Monitor — Cortensor Hackathon #5 (team Breaths VN).

Deterministic health monitoring for OpenMinion worker pools.
Rules live in plain Python on purpose: alerts are computed from
measured evidence (heartbeat, token usage, error rate, latency),
never guessed by a model. The LLM (via OpenMinion Agent, see
openminion_agent.py) only summarises a report that already exists;
it never kills, restarts or retries a worker.

Input: JSON with "workers" and optional "runs".
Output: human-readable report, or --json for machines.
Exit code: 0 = all ok, 1 = warnings, 2 = critical alerts.
"""

import argparse
import json
import sys
from datetime import datetime, timezone

# Thresholds (deterministic, documented in README.md)
HEARTBEAT_STALE_SECONDS = 60
TOKEN_BUDGET_WARN = 0.80
TOKEN_BUDGET_CRITICAL = 0.90
ERROR_RATE_WARN = 0.05
ERROR_RATE_CRITICAL = 0.20
LATENCY_WARN_MS = 200
LATENCY_CRITICAL_MS = 1000


def parse_time(value):
    """Parse an ISO-8601 timestamp into an aware datetime, or None."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def classify_error(text):
    """Advisory classification of an error string (Run Doctor, merged in).

    Labels are evidence-based keywords only; unknown stays 'unknown'.
    Classification never changes the alert level on its own.
    """
    if not text:
        return "unknown"
    lowered = text.lower()
    if "401" in lowered or "unauthorized" in lowered or "auth" in lowered:
        return "auth"
    if "429" in lowered or "rate limit" in lowered or "rate_limit" in lowered:
        return "rate-limit"
    if "timeout" in lowered or "timed out" in lowered:
        return "timeout"
    if "connection" in lowered or "network" in lowered or "dns" in lowered:
        return "network"
    return "unknown"


def check_worker(worker, now):
    """Return a list of alert dicts for one worker. Empty list = healthy."""
    alerts = []
    wid = worker.get("id", "unknown")

    # 1. Heartbeat staleness
    last = parse_time(worker.get("last_heartbeat_at"))
    if last is None:
        alerts.append({
            "level": "warning", "worker": wid, "metric": "heartbeat",
            "observed": "missing", "threshold": "timestamp present",
            "evidence": "last_heartbeat_at is missing or unparsable",
            "recommendation": "Check whether the worker is still running and reporting.",
        })
    else:
        age = (now - last).total_seconds()
        if age > HEARTBEAT_STALE_SECONDS:
            alerts.append({
                "level": "critical", "worker": wid, "metric": "heartbeat",
                "observed": f"{age:.0f}s since last heartbeat",
                "threshold": f"<= {HEARTBEAT_STALE_SECONDS}s",
                "evidence": f"last_heartbeat_at={worker['last_heartbeat_at']}",
                "recommendation": "Investigate the worker before trusting its status; do not route new work to it.",
            })

    # 2. Token budget
    used = worker.get("token_used")
    budget = worker.get("token_budget")
    if isinstance(used, (int, float)) and isinstance(budget, (int, float)) and budget > 0:
        ratio = used / budget
        if ratio >= TOKEN_BUDGET_CRITICAL:
            level = "critical"
        elif ratio >= TOKEN_BUDGET_WARN:
            level = "warning"
        else:
            level = None
        if level:
            alerts.append({
                "level": level, "worker": wid, "metric": "token_budget",
                "observed": f"{ratio:.0%} used ({used}/{budget})",
                "threshold": f"warn {TOKEN_BUDGET_WARN:.0%}, critical {TOKEN_BUDGET_CRITICAL:.0%}",
                "evidence": f"token_used={used}, token_budget={budget}",
                "recommendation": "Reduce load or raise the budget before the run is cut off mid-turn.",
            })

    # 3. Error rate over the last 5 minutes
    errors = worker.get("errors_5m")
    requests = worker.get("requests_5m")
    if isinstance(errors, (int, float)) and isinstance(requests, (int, float)) and requests > 0:
        rate = errors / requests
        if rate >= ERROR_RATE_CRITICAL:
            level = "critical"
        elif rate >= ERROR_RATE_WARN:
            level = "warning"
        else:
            level = None
        if level:
            kind = classify_error(worker.get("last_error", ""))
            alerts.append({
                "level": level, "worker": wid, "metric": "error_rate_5m",
                "observed": f"{rate:.0%} ({errors}/{requests} requests)",
                "threshold": f"warn {ERROR_RATE_WARN:.0%}, critical {ERROR_RATE_CRITICAL:.0%}",
                "evidence": f"errors_5m={errors}, requests_5m={requests}, last_error_class={kind}",
                "recommendation": "Check provider status and the last error class before retrying anything.",
            })

    # 4. Latency (p95)
    latency = worker.get("latency_ms_p95")
    if isinstance(latency, (int, float)):
        if latency >= LATENCY_CRITICAL_MS:
            level = "critical"
        elif latency >= LATENCY_WARN_MS:
            level = "warning"
        else:
            level = None
        if level:
            alerts.append({
                "level": level, "worker": wid, "metric": "latency_p95_ms",
                "observed": f"{latency:.0f} ms",
                "threshold": f"warn {LATENCY_WARN_MS} ms, critical {LATENCY_CRITICAL_MS} ms",
                "evidence": f"latency_ms_p95={latency}",
                "recommendation": "Check provider latency and network path; a slow worker can stall the whole pool.",
            })

    return alerts


def check_run(run):
    """Advisory check for one recorded run (timeout / error class)."""
    alerts = []
    rid = run.get("id", "unknown")
    if run.get("timed_out"):
        alerts.append({
            "level": "warning", "worker": run.get("worker", "unknown"),
            "metric": "run_timeout", "observed": f"run {rid} timed out",
            "threshold": "turn completes before its deadline",
            "evidence": f"run_id={rid}, error={run.get('error', '')}",
            "recommendation": "Re-run with a longer deadline and capture the provider request id for the report.",
        })
    return alerts


def analyse(data, now=None):
    """Analyse a full input dict. Returns a report dict."""
    now = now or datetime.now(timezone.utc)
    alerts = []
    for worker in data.get("workers", []):
        alerts.extend(check_worker(worker, now))
    for run in data.get("runs", []):
        alerts.extend(check_run(run))
    levels = [a["level"] for a in alerts]
    status = "critical" if "critical" in levels else ("warning" if "warning" in levels else "ok")
    return {
        "generated_at": now.isoformat(),
        "status": status,
        "workers_checked": len(data.get("workers", [])),
        "alerts": alerts,
    }


def format_report(report):
    """Human-readable rendering of a report dict."""
    lines = [f"Minion Health Monitor — status: {report['status'].upper()}",
             f"Workers checked: {report['workers_checked']}"]
    if not report["alerts"]:
        lines.append("All workers healthy: heartbeats fresh, token budgets ok, error rates low, latency normal.")
        return "\n".join(lines)
    for alert in report["alerts"]:
        lines.append("")
        lines.append(f"[{alert['level'].upper()}] {alert['worker']} — {alert['metric']}")
        lines.append(f"  observed:  {alert['observed']} (threshold: {alert['threshold']})")
        lines.append(f"  evidence:  {alert['evidence']}")
        lines.append(f"  next step: {alert['recommendation']}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Minion Health Monitor (Cortensor #5, Breaths VN)")
    parser.add_argument("--input", required=True, help="Input JSON: workers + runs")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    parser.add_argument("--output", help="Also write the JSON report to this file")
    args = parser.parse_args(argv)

    with open(args.input, encoding="utf-8") as fh:
        data = json.load(fh)
    report = analyse(data)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_report(report))
    return 0 if report["status"] == "ok" else (1 if report["status"] == "warning" else 2)


if __name__ == "__main__":
    sys.exit(main())
