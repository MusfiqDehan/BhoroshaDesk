# Pull Request Code Review: `pr/refund.py`

**Verdict:** **Request changes (DO NOT MERGE)**  
This PR has multiple critical security, tenant-isolation, and double-refund defects that directly risk cross-brand data exposure and unbounded financial loss.

---

## Findings Ordered by Severity

### 1. [CRITICAL] SQL Injection on `order_id`
**Lines:** `row = db.execute("SELECT total_bdt, status FROM orders WHERE order_id = '%s'" % order_id)` and `UPDATE orders SET status = 'refunded' WHERE order_id = '%s' % order_id`  
**Comment:**
> String interpolation (`%s`) allows arbitrary SQL injection (e.g., `ORD-1' OR '1'='1`). Use parameterized queries (`WHERE tenant_id = ? AND order_id = ?`) or SQLAlchemy bound parameters everywhere.

### 2. [CRITICAL] Missing `tenant` Isolation (Cross-Brand Order Collision)
**Lines:** `SELECT ... WHERE order_id = '%s'` and `UPDATE ... WHERE order_id = '%s'`  
**Comment:**
> The `tenant` argument is accepted but never used in either SQL query. In our data pack, **61 order IDs collide across brands** (including `ORD-2001` in both Aurora and ByteKart). Refunding Aurora's `ORD-2001` would corrupt ByteKart's order status and could refund the wrong amount. Scope every query by `(tenant_id, order_id)` and rely on PostgreSQL RLS.

### 3. [CRITICAL] Hardcoded Production Secret & Credential Leaked to Logs
**Lines:** `PAY_KEY = "sk_live_REPLACE_ME_EXAMPLE"` and `print("refunded", tenant, order_id, amount, PAY_KEY)`  
**Comment:**
> Never commit API keys to source control, and never print secrets to stdout/logs. Load credentials from environment/secret manager, rotate the exposed key immediately, and use structured logging with sensitive fields redacted.

### 4. [CRITICAL] Double-Refund Risk: No `Idempotency-Key`, No Timeout, No Reconciliation, and Blind Retries
**Lines:** `for attempt in range(3): requests.post(...)`  
**Comment:**
> Our payment provider can take 8–12s and return 500/429 or drop connections *after* moving money. Retrying without an `Idempotency-Key`, without a request `timeout`, and without checking `GET /refunds` first guarantees duplicate refunds (the exact cause of our BDT 16,510 incident). Add a deterministic `Idempotency-Key`, set `timeout=18`, reconcile via `GET /refunds` before retrying, and respect `429` backoff.

### 5. [CRITICAL] Marks Order `refunded` Even If All 3 Payment Attempts Failed
**Lines:** `db.execute("UPDATE orders SET status = 'refunded' ...")` runs unconditionally after the loop.  
**Comment:**
> If all 3 `POST` calls raise exceptions or return 500/429, the loop exits normally and we mark the order `refunded` and return `{"status": "ok"}` even though no money moved. Track an explicit state machine (`pending_approval → approved_queued → dispatching → completed | failed_manual_review`) and only mark `refunded` on verified provider success.

### 6. [HIGH] Refund Amount Never Validated Against Order Total, Balance, or Payment Method
**Lines:** `amount = float(amount)` (and `row` is fetched but never checked!).  
**Comment:**
> `row` can be `None` (missing order), `amount` could be negative, zero, greater than `total_bdt`, or the order could already be `refunded`, `cancelled`, `COD`, or quarantined (`ORD-1005` has `-13600`). Always validate order existence, status, payment eligibility, `0 < amount <= total_bdt`, and `amount == int` (BDT).

### 7. [HIGH] Approval Bypass via Caller-Controlled `approved=False` Parameter
**Lines:** `def refund(tenant, order_id, amount, approved=False):`  
**Comment:**
> Any caller (or prompt-injected tool call) can pass `approved=True` to bypass the BDT 2,000 limit. Approval must come from a persisted, RBAC-protected `refund_requests` record created by an authenticated human approver inside a DB transaction.

### 8. [HIGH] Concurrency Race & Shared SQLite Connection Across Threads
**Lines:** `db = sqlite3.connect("shop.db", check_same_thread=False)` and no locking/transaction around check-then-refund.  
**Comment:**
> Two simultaneous calls pass the `status` check before either updates the row, issuing two refunds. Sharing one global SQLite connection with `check_same_thread=False` also risks corruption under concurrent traffic. Move to PostgreSQL with per-request sessions, `SELECT ... FOR UPDATE`, and a partial unique constraint on active refunds per `(tenant_id, order_id)`.

### 9. [MEDIUM] Floating-Point Arithmetic for Currency & Weak Equality Check
**Lines:** `amount = float(amount)` and `approved == False`  
**Comment:**
> Use integer BDT (`int`) or `Decimal` for money — never `float` — to prevent rounding drift. Use `not approved` instead of `== False`.

### 10. [MEDIUM] Missing Request Body Fields & Missing Audit Trail
**Lines:** `json={"order": order_id, "amount": amount}`  
**Comment:**
> The provider contract expects `{tenant, order_id, amount_bdt}`, not `{order, amount}`. Also record an immutable audit log with actor, policy version, idempotency key, provider `refund_id`, and timestamp.

### 11. [LOW] Broad `except Exception: pass` Swallows Errors Silently
**Comment:**
> Swallowing all exceptions hides bugs, network failures, and malformed responses. Catch specific HTTP/network exceptions, log structured error context (without secrets), and increment failure metrics.
