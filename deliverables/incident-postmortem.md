# Incident Postmortem: Duplicate Refunds (18 Dec 2026)

**Date:** 18 December 2026  
**Window:** 02:00 – 02:30 +06:00  
**Severity:** SEV-1 (direct financial loss)  
**Impact:** **12 orders double-refunded** out of 60 processed; **BDT 16,510 over-refunded** (BDT 33,020 disbursed vs. BDT 16,510 owed).

## Timeline & Affected Orders

Finance reported duplicate refunds on the morning of 18 Dec. Analysis of `worker.log` (339 lines, 60 orders) confirmed **72 payment requests** and **65 HTTP 200 responses** across 60 unique orders — every one of the 12 duplicated orders received two separate payouts because the payment provider completes slow requests in ~8 seconds even after the client disconnects.

| Order ID | Amount (BDT) | Extra Paid (BDT) | Root Cause | Workers |
| --- | ---: | ---: | --- | --- |
| `ORD-3004` | 820 | 820 | ReadTimeout (5s) blind retry | `worker-1` → `worker-1` |
| `ORD-3013` | 1,600 | 1,600 | ReadTimeout (5s) blind retry | `worker-1` → `worker-1` |
| `ORD-3022` | 1,450 | 1,450 | ReadTimeout (5s) blind retry | `worker-2` → `worker-2` |
| `ORD-3031` | 1,900 | 1,900 | ReadTimeout (5s) blind retry | `worker-1` → `worker-1` |
| `ORD-3040` | 820 | 820 | ReadTimeout (5s) blind retry | `worker-1` → `worker-1` |
| `ORD-3049` | 820 | 820 | ReadTimeout (5s) blind retry | `worker-1` → `worker-1` |
| `ORD-3058` | 1,450 | 1,450 | ReadTimeout (5s) blind retry | `worker-2` → `worker-2` |
| `ORD-3007` | 1,900 | 1,900 | Visibility timeout (30s) redelivery | `worker-2` → `worker-1` |
| `ORD-3020` | 1,600 | 1,600 | Visibility timeout (30s) redelivery | `worker-2` → `worker-1` |
| `ORD-3033` | 1,900 | 1,900 | Visibility timeout (30s) redelivery | `worker-1` → `worker-2` |
| `ORD-3046` | 1,600 | 1,600 | Visibility timeout (30s) redelivery | `worker-1` → `worker-2` |
| `ORD-3059` | 650 | 650 | Visibility timeout (30s) redelivery | `worker-1` → `worker-2` |
| **Total (12 orders)** | **16,510** | **16,510** | **7 timeout + 5 redelivery** | — |

## Root Causes

1. **Client `ReadTimeout` (5s) shorter than provider completion time (~8s), with blind retries and no idempotency key (7 orders, BDT 8,860):** The worker timed out at 5s while the provider kept processing and completed the charge at ~8s. One second later, the worker issued `attempt=2` with no `Idempotency-Key` and without querying `GET /refunds`.
2. **Queue `visibility_timeout` (30s) shorter than primary LLM latency spikes (41s), with no lease extension or per-order lock (5 orders, BDT 7,650):** While `worker-1` waited 41s on the primary LLM, the message became visible again at `t+30s`. `worker-2` picked it up, finished the LLM in ~2s, and refunded the order. Seconds later `worker-1` resumed and issued a second refund for the exact same order.
3. **No database uniqueness or state machine:** Nothing prevented two concurrent workers from inserting or dispatching refunds for the same `(tenant_id, order_id)`.

## Immediate Fix

- Pause automatic refunds and reconcile all 12 duplicated orders with the payment provider and Finance to initiate recovery / customer credit adjustments totaling **BDT 16,510**.
- Raise client HTTP timeout above the provider's worst-case latency (18s vs. 12s slow path) and disable blind retries until idempotency keys and reconciliation are deployed.

## Permanent Architectural Changes (Implemented in BhoroshaDesk)

- **Deterministic `Idempotency-Key`:** Every refund generates `sha256(tenant_id:order_id:refund:v1)` and sends it on every `POST /refund` attempt.
- **Database uniqueness + transactional outbox:** Partial unique index on `refund_requests (tenant_id, order_id)` where status is active, plus `refund_jobs` claimed with `FOR UPDATE SKIP LOCKED` and a 30s lease.
- **Decoupled LLM from payment execution:** The LLM never blocks or sits inside the payment worker's visibility window; refunds execute asynchronously after the decision is committed.
- **Mandatory `GET /refunds` reconciliation:** On any retry (`attempt > 1`), network timeout, or expired-lease crash recovery, the worker queries `GET /refunds?tenant=...&order_id=...` **before** calling `POST /refund`.
- **Circuit breaker + timeout:** Cloud LLM calls time out at 8s and fall back automatically (`Gemini → DeepSeek → local rules`).
