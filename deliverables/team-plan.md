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

## Example: Two-Week AI-Assisted Development Plan

**Goal:** Deliver the same reliability and quality outcomes as the plan above, while using AI assistants to speed up discovery, test design, implementation, and documentation. AI-generated work is a draft; engineers remain accountable for every change and release decision.

### Team Working Agreement

- Use an organization-approved assistant and share only repository code and synthetic or anonymized examples. Never include credentials, production data, customer messages, or personal information in prompts.
- Keep a human-written issue, acceptance criteria, and explicit non-goals as the source of truth. Ask AI to explain existing patterns or propose a small approach before asking it to edit.
- Have AI help draft focused tests and code in small chunks. The engineer checks every diff, runs the relevant tests, and verifies behavior against the acceptance criteria; generated output is not evidence that a requirement is met.
- No AI-generated change can approve a refund, weaken tenant isolation or safety controls, publish a policy, or deploy to production. Those decisions stay with authorized people and existing review gates.

### Ownership and Two-Week Sequence

**Engineer A — Reliability, Orders & Refund Operations**
- **Week 1:** Use AI to map the existing CSV-ingestion and refund-retry paths, then draft edge-case tests for price drift, encoding, `429`/`500`, slow responses, and worker recovery. Implement only after reviewing the tests and confirming tenant scoping and audit behavior.
- **Week 2:** Add the Finance export and approval-SLA improvements. Use AI to help generate representative fixtures and review checklist questions; verify idempotency, transaction boundaries, and export fields manually and with tests.

**Engineer B — Bangla/Banglish Quality, Policy UX & Observability**
- **Week 1:** Use AI to suggest categories and synthetic examples for expanding the evaluation set to 60 cases. A human reviews every case for natural language, expected behavior, and safety; do not use customer conversations as prompt material.
- **Week 2:** Implement the policy diff/dry-run experience and alerting. AI may help draft UI tests, sample policy comparisons, and alert documentation; an engineer verifies policy behavior and confirms alerts contain no sensitive data.

### Daily AI-Assisted Delivery Loop

1. The engineer defines a small task with acceptance criteria and identifies data/security boundaries.
2. AI helps inspect relevant repository patterns and proposes tests or an implementation outline; the engineer corrects assumptions before coding.
3. The engineer reviews each generated diff, runs focused tests, and asks AI to critique the change only as a secondary review—not as a substitute for code review.
4. Open a small PR with the human-written rationale, test commands and results, known limitations, and any AI-assisted portions that need extra scrutiny. A teammate reviews it and CI remains the release authority.

### Completion and Review Gates

- Keep the existing gates: `ruff`, `tsc`, `pytest` including PostgreSQL RLS tests, the evaluation suite with a **100% safety pass rate**, and average cost **< $0.005/msg**.
- Each PR includes evidence for its acceptance criteria; reviewers independently check tenant isolation, idempotency, audit logs, privacy, and the rule that LLM output cannot directly execute money movement.
- Friday demo: engineers explain one AI-assisted change and its verification, then pair on a fault-injection scenario and confirm the audit trail. AI use does not change the existing non-goals or human approval requirements.

