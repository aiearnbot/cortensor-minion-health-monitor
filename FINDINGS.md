# Findings & feedback on the OpenMinion 0.1 SDK

**Date:** 06/12/2026 · **SDK:** `openminion==0.1.25` (PyPI, released 03/12/2026) ·
**Environment:** Python 3.12.3, SQLite 3.45.1 · **Team:** Breaths VN, Cortensor Hackathon #5

These are our own measurements and observations from building the
Minion Health Monitor. One run is one sample: where a result is a
single observation, we say so instead of generalising.

## 1. What worked

- `pip install "openminion==0.1.25"` succeeded; `Agent`, `tool`,
  `ProviderError` import cleanly.
- The documented contract works as written: `@tool(min_scope="READ_ONLY",
  idempotent=True)`, `forced_tools`, `Agent.run(prompt, timeout_seconds=...)`,
  and `AgentRunResult` fields (`text`, `session_id`, `stats`, `metadata`).
- Observability is a real design strength: token usage per run/session,
  run events, phase timings and OTLP telemetry are documented. That is
  exactly the evidence a health monitor needs — and why this agent
  ingests runtime evidence instead of letting a model guess health
  from prose.

## 2. Measurements

| Probe | Result |
|---|---|
| `Agent.run()` text-only, 1 short answer | Completed, 49,535 ms; 2 LLM calls; 9,675 input / 1,434 output tokens |
| `metadata.model` on that run | `brain-orchestrator`, although config named `gpt-5-mini` |
| `Agent.run()` with a read-only tool (`forced_tools`) | `TurnTimeoutError` after 90.00 s (wall 91,058 ms); stderr `brain.tool_transcript.recovery_failed` / `ProgrammingError` |
| Direct probe, same endpoint, forced tool call | HTTP 200, 1 tool call, 13,717.7 ms |
| Offline rule benchmark (3 variants, same fixture, 5 runs each) | All F1 = 1.0, 5/5 replays identical — wiring check only, not production accuracy |
| Smoke tests in this repo | 4/4 pass |

## 3. What the measurements do — and do not — prove

- **Token cost of a short answer is high.** 9,675 input tokens for a
  one-sentence reply suggests substantial orchestrator/system prompt
  overhead. One run cannot set a baseline; 20–30 identical turns
  would be needed for a p50/p95.
- **The 90 s tool timeout is unresolved, not diagnosed.** The direct
  probe proves the endpoint can answer a forced tool call, so the
  failure sits in the full Agent/orchestrator/transcript path or in
  the sandbox environment — but with no stack trace or provider
  request id in the error, we cannot attribute it to the SDK with
  certainty. We report it as an open issue, not as a verdict.
- **The model label mismatch is a question, not a bug report.**
  `brain-orchestrator` may be a logical label rather than the real
  model id; the SDK should make that distinction visible.
- **Docs version drift.** PyPI and the docs home page are at 0.1.25,
  but the Development Status / Observability pages still say the
  current preview is 0.1.22 (created 17/11/2026). Anyone deciding
  which contract is public will be confused.

## 4. Five concrete improvement proposals

1. **Stable error envelope on timeout.** When `Agent.run()` times out,
   return the last phase, provider request id, retry count and
   tool-call count — even when transcript recovery fails. Never put
   prompt/tool bodies in default logs.
2. **Two-turn tool-call test in CI/docs.** Cover assistant tool-call →
   tool result → final answer end-to-end, including deadline
   propagation, so a transcript error cannot surface as a vague
   90 s timeout.
3. **Stable usage/phase-timing API.** Expose a documented helper to
   read persisted usage and phase timings from `AgentRunResult` /
   runtime. The docs point at CLI/telemetry today; health apps need
   the same data from the SDK.
4. **Sync version labels across docs.** One "current preview" version
   and build date, everywhere.
5. **Document the SQLite floor** (or check it at startup) so migration
   failures do not appear late. (Historical note: a public 0.1.17
   findings report described a SQLite migration failure on old
   SQLite; our fixture used SQLite 3.45.1, so we did not reproduce it
   on 0.1.25 — regression-check before opening a new issue.)

## 5. Method note (Harness²)

Three agent variants (Health Monitor, BountyScout, Run Doctor) were
proposed and run on the same fixture with the same criteria; the
Health Monitor was kept because it fits the judging weights best
(real operational value + direct SDK/tool/telemetry use + explainable
alerts), not because it out-scored the others — all three tied on
the synthetic fixture. The Run Doctor's error classification was
merged into the Health Monitor as an advisory label. Lessons are
logged in the repo as cue / lesson / evidence.
