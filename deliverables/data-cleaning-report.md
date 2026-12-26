# Order Data Cleaning & Quarantine Report

**Source:** `orders.csv`  
**Generated:** 2026-12-26 05:07 UTC

## Summary

| Metric | Count |
| --- | ---: |
| Raw CSV rows | 185 |
| Unique orders loaded | 184 |
| Clean records | 182 |
| Quarantined (`needs_review`) | 2 |
| Preserved as `status = unknown` | 26 |
| Suspected near-duplicate groups | 1 |
| Exact duplicates removed | 1 |
| Rejected rows | 0 |
| Phone numbers normalized to E.164 | 134 |
| Unique normalized customers | 43 |
| Cross-brand `order_id` collisions | 61 (incl. `ORD-2001`) |

## Brand Breakdown (Loaded)

| Tenant (Brand) | Orders |
| --- | ---: |
| `aurora` | 62 |
| `bytekart` | 61 |
| `greenleaf` | 61 |

## Fixed Automatically (Deterministic, Lossless)

- **Phone normalization (134 rows)**: Standardized `+8801...`, `8801...`, `01...`, and `01XXX-XXXXXX` to E.164 (`+8801XXXXXXXXX`).
- **Date normalization**: Parsed `{'%d %b %Y': 46, '%d/%m/%Y': 61, '%Y-%m-%d': 76}` into ISO-8601 `YYYY-MM-DD` while keeping `order_date_raw` for auditability.
- **Composite key scoping**: Keyed all orders by `(tenant_id, order_id)` instead of bare `order_id` so the 61 colliding IDs (including `ORD-2001` in both `aurora` and `bytekart`) never overwrite or leak across brands.

## Deduplicated

- Row 182 `aurora/ORD-1010` — Exact duplicate of row 12 for (aurora, ORD-1010); skipped.

## Quarantined / Could Not Decide (No Silent Guessing)

- Row 7 `aurora/ORD-1005` (`negative_or_zero_total`) — Quarantined (aurora, ORD-1005): total_bdt=-13600 (qty=2, item='Jamdani saree'). Never auto-flipped or auto-refunded.
- Row 72 `bytekart/ORD-1010` (`invalid_calendar_date`) — Quarantined (bytekart, ORD-1010): impossible/missing date '31/11/2026'. Never guessed.
- Row 77 `bytekart/ORD-1014 / ORD-1015` (`suspected_near_duplicate`) — Possible duplicate orders (ORD-1014, ORD-1015) for bytekart/+8801763241552: identical item '27-inch monitor' × 3, BDT 73,500, date 2026-12-05, payment card. Kept both and flagged for operator review rather than silently dropping.
- **Missing status (26 unique rows)**: Preserved explicitly as `status = 'unknown'`. Any policy-gated cancel, address change, or refund on these orders escalates safely to a human operator.

## Rejected Rows

- None (all remaining rows were safely preserved with explicit quality flags).
