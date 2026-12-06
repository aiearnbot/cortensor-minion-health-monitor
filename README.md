# Minion Health Monitor — Cortensor Hackathon #5

**Team Breaths VN** · DoraHacks · Cortensor Hackathon #5 · Prize $1,150 in $COR

A small, working agent that watches an OpenMinion worker pool and warns
**before** a worker goes silent, a run burns its token budget, or errors
spike. It is built for operators of decentralised agents, not for a demo
screenshot: every alert cites its evidence.

## Why this agent matters for DoraHacks & the $COR ecosystem

Cortensor runs inference across a decentralised network of minions.
When a minion stops heartbeating, burns 90% of its token budget, or
starts timing out, the network keeps routing work to it until someone
notices — wasting $COR compute and stalling the whole pool. This agent
is that someone: it turns raw runtime evidence (heartbeats, token
usage, error rate, latency) into explained alerts with a safe next
step, so a builder can act before the pool degrades. It is deliberately
read-only: it never kills, restarts or retries a worker on its own.

## How it works

1. **Deterministic rules (Python, `monitor.py`)** — the source of truth.
   Heartbeat staleness (>60 s), token budget (warn 80%, critical 90%),
   error rate over 5 min (warn 5%, critical 20%), p95 latency
   (warn 200 ms, critical 1000 ms). Error strings are classified
   (auth / rate-limit / timeout / network / unknown) as an advisory
   label, merged from the "Run Doctor" idea.
2. **OpenMinion Agent (`openminion_agent.py`)** — the LLM only
   summarises a report that already exists, through one `READ_ONLY`,
   idempotent `@tool` (`get_health_report`) with `forced_tools`.
   The model never decides whether a worker is healthy.
3. **Reproducible** — `requirements.txt` pins `openminion==0.1.25`,
   `Dockerfile` runs the same check anywhere, `fixtures/scenario.json`
   is the shared test input.

## Quick start

```bash
python -m pip install "openminion==0.1.25"   # only needed for the Agent summary
python3 monitor.py --input fixtures/scenario.json
python3 monitor.py --input fixtures/scenario.json --json --output report.json
python3 openminion_agent.py --report report.json   # needs a configured provider
```

Exit codes: `0` all ok, `1` warnings, `2` critical alerts.

Run the tests (no third-party dependency):

```bash
python3 tests/test_monitor.py
```

Or with Docker:

```bash
docker build -t minion-health-monitor .
docker run --rm minion-health-monitor
```

## Configuring the provider

The Agent summary needs a provider. Configure it the way the
OpenMinion docs describe (config file or environment variables,
API key in an environment variable — never hard-code a key in this
repo). Without a provider, `openminion_agent.py` prints setup
guidance and the offline monitor still works.

## Findings & feedback on the OpenMinion 0.1 SDK

Full report: [`FINDINGS.md`](FINDINGS.md). Headlines from our own
measurements (06/12/2026, `openminion==0.1.25`, Python 3.12.3):

- `Agent.run()` text-only completed in **49.5 s**, 2 LLM calls,
  9,675 input / 1,434 output tokens for a one-sentence answer.
  `metadata.model` returned `brain-orchestrator` although the config
  named `gpt-5-mini`.
- An Agent run with a tool timed out after **90 s**
  (`brain.tool_transcript.recovery_failed` / `ProgrammingError`);
  a direct probe of the same endpoint answered HTTP 200 with one
  tool call in 13.7 s — so the timeout sits in the full Agent path,
  but one run is not enough to blame the SDK with certainty.
- Docs label the current preview `0.1.22` (17/11/2026) while PyPI
  is already at `0.1.25` — a version-label mismatch worth fixing.
- 5 concrete improvement proposals in `FINDINGS.md`.

## What is NOT claimed

The offline benchmark in this repo checks rule wiring on a synthetic
fixture (all variants F1 = 1.0, 5/5 replays identical). That proves
the rules fire correctly; it is **not** a production accuracy
benchmark and is never presented as one.

## License

Apache-2.0 (same as the OpenMinion SDK).
