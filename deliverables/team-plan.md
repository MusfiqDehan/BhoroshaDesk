# Two-Week Engineering Plan (2 Junior Engineers)

**Goal:** Harden BhoroshaDesk's first safe production release for Aurora, ByteKart, and GreenLeaf while maintaining **0 safety/isolation regressions** and **< $0.005/msg**.

## Ownership Split

### Junior Engineer A — Reliability, Orders & Refund Operations
- **Week 1:**
  - Expand `orders.csv` ingestion edge cases (unit price drift alerts, encoding edge cases, downloadable CSV quarantine report).
  - Build admin UI actions for resolving quarantined rows (`aurora/ORD-1005`, `bytekart/ORD-1010`) with required audit note.
  - Add retry/backoff unit tests simulating `429`, `500`, `12s` slow responses, and `SIGKILL` recovery against `mock_payments.py`.
- **Week 2:**
  - Add approval SLA timer badges and one-click CSV/JSON export for Finance reconciliation (`provider_refund_id`, `idempotency_key`, `amount_bdt`).
  - Run nightly `load_test.py` with 50–100 concurrent webhooks and document p95/p99 trend.

### Junior Engineer B — Bangla/Banglish Quality, Policy UX & Observability
- **Week 1:**
  - Expand the evaluation dataset from 32 → **60 real-world Bangla/Banglish cases** (typos, Dhaka colloquialisms, multi-item orders, code-switching).
  - Build policy diff viewer in `/app/policies` (compare `v1` vs `v2` before publishing) and dry-run test preview ("test this draft policy against 10 sample events").
- **Week 2:**
  - Benchmark live `GEMINI_MODEL` vs `DEEPSEEK_MODEL` vs `gemini-transcribe-1` (`make eval-live`) on 30 real Bangla voice notes; tune circuit-breaker thresholds and cost alerts.
  - Add Telegram/Slack webhook notifier for critical alerts (refund exhausted retries, safety block spikes).

## What We Will NOT Build in These Two Weeks (Explicit Non-Goals)

- **No autonomous refunds above BDT 2,000** — human approval stays mandatory until Finance signs off on 30 days of clean audit logs.
- **No WhatsApp/Messenger native integration yet** — validate end-to-end reliability on the webhook + simulator first to avoid channel review delays.
- **No self-hosted fine-tuned Bangla LLM** — Gemini Flash + DeepSeek + deterministic local rules already keep cost at ~$0.0004/msg (12× under budget).
- **No automated chargeback/dispute workflows** or multi-currency payouts.
- **No full custom-domain automation UI** beyond wildcard `*.bhoroshadesk.musfiqdehan.com`.

## How I Will Review & Verify Their Work

1. **Small PRs (<400 lines)** with clear test evidence attached — no direct pushes to `main`.
2. **Automated CI Gate must pass:** `ruff`, `tsc`, `pytest` (including PostgreSQL RLS tests under `bhorosha_app`), and the 32→60-case eval suite with **100% safety pass rate** and avg cost **< $0.005/msg**.
3. **Failure-first code review checklist:** Every DB query is tenant-scoped; every mutation is idempotent and transactional; no secrets or raw customer phones logged; LLM output never executes money movement directly.
4. **Friday chaos demo:** Both engineers pair with me to trigger one live fault (provider timeout, worker `SIGKILL`, or dual-approver click) and verify the audit trail together.
