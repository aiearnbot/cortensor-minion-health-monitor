"""
OpenMinion integration for the Minion Health Monitor (Cortensor #5).

The Agent's only job here is to summarise a health report that the
deterministic monitor (monitor.py) already produced. It reads the
report through a READ_ONLY, idempotent @tool and answers in plain
text. It never kills, restarts or retries a worker.

Requires a configured provider (see README.md). Without one, the
script prints how to configure it and exits 0 — the offline monitor
still works on its own.
"""

import argparse
import json
import os
import sys

try:
    from openminion import Agent, ProviderError, TurnTimeoutError, tool
except ImportError:  # pragma: no cover - handled gracefully below
    Agent = None


def load_report(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def make_tool(report_path):
    """A read-only tool: the agent may only read the finished report."""
    @tool(min_scope="READ_ONLY", idempotent=True)
    def get_health_report() -> str:
        """Return the finished Minion Health Monitor report as JSON text."""
        with open(report_path, encoding="utf-8") as fh:
            return fh.read()

    return get_health_report


def summarise(report_path, timeout_seconds=90):
    """Ask the OpenMinion Agent to summarise the report. Returns text."""
    if Agent is None:
        return ("openminion is not installed. Install it with:\n"
                "  python -m pip install \"openminion==0.1.25\"\n"
                "then configure a provider (see README.md) and re-run.")
    report_tool = make_tool(report_path)
    try:
        with Agent(
            instructions=("You summarise Minion Health Monitor reports. "
                          "Use get_health_report and answer in 3 short bullet points: "
                          "the worst problem, its evidence, and the safest next step. "
                          "Never suggest killing or restarting a worker automatically."),
            tools=[report_tool],
            forced_tools=["get_health_report"],
            session_id="health-summary",
        ) as agent:
            result = agent.run(
                "Summarise the current health report.",
                timeout_seconds=timeout_seconds,
            )
        return result.text
    except TurnTimeoutError:
        return ("The Agent run timed out. The offline report is still valid; "
                "see the JSON report for the full evidence.")
    except ProviderError as exc:
        return f"Provider error ({exc.code}): {exc.message}"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Summarise a health report with OpenMinion")
    parser.add_argument("--report", required=True, help="JSON report from monitor.py --output")
    parser.add_argument("--timeout", type=int, default=90, help="Agent turn deadline in seconds")
    args = parser.parse_args(argv)

    if not os.path.exists(args.report):
        print(f"Report not found: {args.report}. Run monitor.py --output first.", file=sys.stderr)
        return 2
    print(summarise(args.report, timeout_seconds=args.timeout))
    return 0


if __name__ == "__main__":
    sys.exit(main())
