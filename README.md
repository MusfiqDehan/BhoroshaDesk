# BhoroshaDesk

Multi-brand, multi-branch AI customer support and crash-safe refund operations platform built for Bangladeshi retail groups (**Aurora**, **ByteKart**, and **GreenLeaf**).

- **Backend:** FastAPI + SQLAlchemy 2.0 (async) + PostgreSQL 17 with **Row-Level Security (`FORCE ROW LEVEL SECURITY`)** + Redis 7 + standalone crash-safe refund worker.
- **Frontend:** Next.js 16 (App Router, Turbopack) + React 19 + Bun + Tailwind CSS v4.
- **AI Router:** Gemini API (`GEMINI_MODEL`, vision, `gemini-transcribe-1` Bangla/English/Banglish STT) → DeepSeek fallback (`DEEPSEEK_MODEL`) → deterministic local BN/EN/Banglish engine ($0 fallback).
- **Storage:** Local signed URLs in dev; private **Cloudflare R2** bucket in production.
- **Deployment:** Docker Compose + externally managed Traefik v3 proxy (`bhoroshadesk.musfiqdehan.com` + `*.bhoroshadesk.musfiqdehan.com`) + Terraform IaC + GitHub Actions eval-gated CI/CD.
- **Live Demo:** https://bhoroshadesk.musfiqdehan.com

---

## Quick Start

### Prerequisites

- Docker & Docker Compose v2
- GNU Make
- Bun (optional, for host-side frontend checks)

### 1. Start the full local stack

```bash
make up-build
```

This automatically starts:

- **Frontend:** `http://localhost:3005`
- **Backend API & Webhook:** `http://localhost:8005` (`POST /webhook`, Swagger at `/api/docs`)
- **Unmodified `mock_payments.py`:** `http://localhost:9005`
- **PostgreSQL 17 (RLS enabled):** `localhost:5435`
- **Redis 7:** `localhost:6385`
- **Crash-safe Refund Worker**

### 2. Verify health & send a test webhook

```bash
make health

curl -X POST http://localhost:8005/webhook \
  -H "Content-Type: application/json" \
  -d '{"event_id":"demo-1","tenant":"aurora","from":"+8801711000001","seq":1,"sent_at":"2026-12-21T10:00:00+06:00","text":"Amar saree ta te ekta chhera ache, taka ferot chai. ORD-2001"}'
```

### 3. Demo Accounts (for RBAC & Approval Console at `/login`)

| Role               | Email                          | Password            | Scope                                        |
| ------------------ | ------------------------------ | ------------------- | -------------------------------------------- |
| Platform Admin     | `admin@bhoroshadesk.com`     | `Bhorosha@2026!`  | All brands, feature flags, RBAC, red-team    |
| Aurora Brand Admin | `aurora@bhoroshadesk.com`    | `Aurora@2026!`    | Aurora approvals, policies, branches, orders |
| ByteKart Approver  | `bytekart@bhoroshadesk.com`  | `ByteKart@2026!`  | ByteKart refund approvals > BDT 2,000        |
| GreenLeaf Agent    | `greenleaf@bhoroshadesk.com` | `GreenLeaf@2026!` | GreenLeaf lookups & simulator                |

### 4. Optional Live AI Keys (Gemini & DeepSeek)

Copy `backend/.env.example` to `backend/.env.local` and set `GEMINI_API_KEY` (enables live `gemini-3.5-flash-lite` and `gemini-decision-2` models for Gemini text, multimodal vision damage scoring, and `gemini-transcribe-1` voice transcription) and `DEEPSEEK_API_KEY`. Without API keys, the platform safely runs on Tier 3 deterministic Bangla/English/Banglish rules at `$0.00/msg`.

---

## Testing, Evaluation & Chaos Commands

```bash
make test-be      # Pytest: PostgreSQL RLS isolation, CSV cleaning, dedupe, out-of-order, RBAC, dual-approver race
make eval         # 36-case automated evaluation suite (CI release gate -> deliverables/eval-report.md)
make load-test    # 50 concurrent webhooks + dual-approver race vs live mock_payments.py
make crash-test   # SIGKILL refund worker mid-flight & verify exact-once reconciliation
make red-team     # Automated prompt-injection & data-leak attack run
make typecheck && make lint && make test-fe
```

---

## Deliverables Index

| Deliverable                                 | File                                                                        |
| ------------------------------------------- | --------------------------------------------------------------------------- |
| Incident Postmortem (12 orders, BDT 16,510) | [deliverables/incident-postmortem.md](deliverables/incident-postmortem.md)   |
| Architecture (200 brands, 1M msgs/day)      | [deliverables/architecture.md](deliverables/architecture.md)                 |
| PR Code Review (`pr/refund.py`)           | [deliverables/pr-code-review.md](deliverables/pr-code-review.md)             |
| Two-Week Team Plan                          | [deliverables/team-plan.md](deliverables/team-plan.md)                       |
| Client Message (≤250 words)                | [deliverables/client-message.md](deliverables/client-message.md)             |
| Order Data Cleaning Report                  | [deliverables/data-cleaning-report.md](deliverables/data-cleaning-report.md) |
| 36-Case Evaluation Report (Deterministic)   | [deliverables/eval-report.md](deliverables/eval-report.md)                   |
| 36-Case Evaluation Report (Live AI)         | [deliverables/eval-report-live.md](deliverables/eval-report-live.md)         |
| 50-Concurrent Load Test Report              | [deliverables/load-test-report.md](deliverables/load-test-report.md)         |
| Automated Red-Team Report                   | [deliverables/red-team-report.md](deliverables/red-team-report.md)           |

---

## Repository Layout

- `backend/` — FastAPI app, Alembic migrations with RLS, seed data, AI router, webhook processor, crash-safe worker, tests, and evals.
- `frontend/` — Next.js 16 (Bun + Turbopack) landing page, platform admin panel, and brand operations workspace.
- `services/mock-payments/` — Byte-for-byte **unmodified** `mock_payments.py`.
- `infra/postgres/` — Non-superuser `bhorosha_app` RLS bootstrap SQL.
- `infra/terraform/` — Cloudflare DNS (`bhoroshadesk` + wildcard) and private R2 bucket IaC.
- `deliverables/` — Committed reports and Part B documentation.

---

## AI Tools Disclosure

I have used **Google Antigravity + GitHub Copilot**. Examples of where AI-generated outputs were checked and corrected:

1. Initial image generation (`gemini-nano-banana-3`) returned a `503` capacity error, so the landing hero uses a live coded `Aurora ORD-2001` refund-approval preview instead of a broken/placeholder image slot.
2. PostgreSQL RLS requires a non-superuser `NOBYPASSRLS` runtime role (`bhorosha_app`) separate from `postgres` migrations; tests explicitly assert `rolsuper = false AND rolbypassrls = false` so RLS cannot silently pass under superuser privileges.
3. Order cleaning initially counted duplicate row `('aurora', 'ORD-1010')` inside blank-status totals before deduplication; counts were fixed and asserted in `test_ingestion.py` (185 raw → 184 unique, 26 unique `unknown` status, 2 quarantined).
