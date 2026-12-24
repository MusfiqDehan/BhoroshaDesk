# BhoroshaDesk — Load & Concurrency Test Report

**Run UTC:** 2026-12-23 07:43:49 UTC  
**Result:** PASS

## 50-Concurrent Webhook Burst

| Metric | Result |
| --- | ---: |
| Total concurrent requests | 50 (40 unique + 10 exact duplicates) |
| HTTP 200 responses | 50 |
| Duplicates safely deduplicated | 10 / 10 |
| Total wall time | 532 ms |
| Latency p50 / p95 / p99 | 385 ms / 499 ms / 512 ms |

## Dual-Approver Concurrency Race (BDT 6,800 Refund)

| Check | Expected | Actual |
| --- | --- | --- |
| Two simultaneous approver clicks | `[200, 409]` | `[200, 409]` |
| Provider refunds recorded (`GET /refunds?order_id=ORD-LOAD-9e5197`) | `<= 1` (0 duplicates) | `1` |

## Takeaways

- PostgreSQL advisory locks (`pg_advisory_xact_lock`) serialized duplicate events without dropping any request.
- `SELECT ... FOR UPDATE` on `refund_requests` guaranteed exactly one winning approver (`200`) and rejected the concurrent click (`409 Conflict`).
- Unmodified `mock_payments.py` recorded zero duplicate refunds.
