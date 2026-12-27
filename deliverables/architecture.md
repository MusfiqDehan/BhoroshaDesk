# BhoroshaDesk — Scaling Architecture (200 Brands, 1M Messages/Day)

## Target Scale

- **Tenants (Brands):** 200 isolated brands (each with multiple physical branches).
- **Volume:** 1,000,000 messages/day (~11.6 avg RPS, **~120 peak RPS** during Eid/flash sales).
- **Cost Ceiling:** **< $0.005 / message** ($5,000/day ceiling — estimated total **~$12,032/month**, or **$0.00040 / message**, including infra + AI).

## System Diagram

```mermaid
flowchart TB
    subgraph Edge["Edge & Ingestion"]
        CF["Cloudflare WAF + DNS\n*.bhoroshadesk.musfiqdehan.com"]
        TR["Traefik v3 Ingress (x2+)\nTLS + Rate Limit + HMAC"]
    end

    subgraph Compute["Stateless App & Ordered Workers (Autoscale)"]
        API["FastAPI Webhook & SaaS API\n(6–20 pods)"]
        ING["Queue Partitioner\nHash(tenant_id, phone_e164)"]
        WK["Refund & Action Workers\nReconcile + Idempotency-Key"]
    end

    subgraph Queues["Ordering & Durability"]
        KFK["Kafka / SQS FIFO\n64 partitions keyed by tenant:phone"]
        PG_OUT["PostgreSQL Transactional Outbox\n(refund_jobs, FOR UPDATE SKIP LOCKED)"]
    end

    subgraph Data["Storage Layer"]
        PG["PostgreSQL 17 Primary + Read Replicas\nRLS (NOBYPASSRLS) + Partitioned by month/tenant"]
        RD["Redis Cluster\nCircuit Breakers, Rate Limits, Hot Caches"]
        R2["Cloudflare R2\nPrivate tenant-prefixed media"]
    end

    subgraph AI["AI Tiered Router"]
        T1["Tier 1: gemini-3.5-flash-lite\n+ gemini-decision-2 (Vision)\n+ gemini-transcribe-1 (STT)"]
        T2["Tier 2: DeepSeek-V4.1-Flash-1214\n(River.ai Fallback)"]
        T3["Tier 3: Deterministic Local Engine\n(BN/EN/Banglish Rules, $0)"]
    end

    CF --> TR --> API
    API --> RD
    API -->|"SET LOCAL tenant_id + customer_id"| PG
    API -->|"media"| R2
    API --> ING --> KFK
    KFK --> WK
    API --> PG_OUT --> WK
    API --> T1
    T1 -.->|"circuit open / 429 / 8s timeout"| T2
    T2 -.->|"circuit open / outage"| T3
    WK -->|"POST /refund + GET /refunds"| PAY["Payment Gateway"]
```

## 1. Data Isolation (200 Brands)

- **Two-level PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`):** Every customer-owned table (`orders`, `conversations`, `webhook_events`, `refund_requests`) carries BOTH `tenant_id` and `customer_id` FKs to `customers`. The runtime role (`bhorosha_app`) is `NOSUPERUSER NOBYPASSRLS` and uses transaction-local `app.actor_scope` (`platform_admin | tenant_staff | customer`): webhook customer sessions are locked strictly to `tenant_id = app.tenant_id AND customer_id = app.customer_id`. Migrations run once across the shared schema (unlike schema-per-tenant, which fans out 200 migrations per release).
- **Scale path:** At >50M rows/month in `webhook_events` and `audit_logs`, partition by `RANGE (created_at)` monthly and sub-index `(tenant_id, created_at DESC)`. Move enterprise "noisy neighbor" brands onto a dedicated database cluster via a tenant routing lookup table if needed.
- **Media:** Private Cloudflare R2 bucket with tenant-prefixed keys (`tenants/{slug}/...`) and short-lived presigned URLs only.

## 2. Queues, Deduplication & Ordering

- **Ingress dedupe:** `UNIQUE (tenant_id, event_id)` rejects duplicates before enqueueing or executing side effects.
- **Per-conversation ordering:** Partition queue messages by `hash(tenant_id + ':' + phone_e164)` (64+ partitions on Kafka or SQS FIFO MessageGroupId) so all messages from one customer process strictly in order while different customers scale horizontally.
- **Out-of-order defense:** Keep `conversations.highest_seq` monotonically guarded; any late `seq < highest_seq` is recorded as `out_of_order_superseded` and never executes destructive cancel/refund actions.
- **Payment durability:** All approved/auto refunds write to `refund_jobs` in the same DB transaction as `refund_requests`. Workers use `FOR UPDATE SKIP LOCKED`, 30s leases, deterministic `Idempotency-Key`, and mandatory `GET /refunds` reconciliation on retries and crash recovery.

## 3. Model Choice & Monthly Cost Estimate (1M msgs/day = 30M msgs/month)

- **Tier 1 (Text):** `gemini-3.5-flash-lite` — low-latency Bangla/Banglish/English JSON intent & policy generation (`$0.30` in / `$2.50` out per 1M tokens; context caching available at `$0.03/1M` input).
- **Tier 2 (Fallback):** `deepseek-ai/DeepSeek-V4.1-Flash-1214` via River.ai (`https://api.river.ai/v1`) — independent provider failover for both text and multimodal vision (`$0.12` in / `$0.48` out per 1M tokens; cached input `$0.0024/1M`).
- **Vision (Damage Verification):** `gemini-decision-2` (Gemini Decisions API) — single-pass calibrated scoring (`damage_detected`, `item_matches_order`, `severity`) billed on input tokens only (`$0.10/1M` input, `$0` output), with River.ai DeepSeek vision fallback and fail-closed human review.
- **Voice STT:** `gemini-transcribe-1` — Bangla/English/Banglish voice-note transcription (`$1.25/1M` audio in, `$7.50/1M` text out; blended `~$0.0032/min`).

| Component | Routing Assumption | Monthly Cost (Est.) | Per Message |
| --- | --- | ---: | ---: |
| Deterministic safety/FAQ/lookup (~25%) | Injection blocks, social eng., exact FAQs | **$0** | $0.00000 |
| Tier 1: `gemini-3.5-flash-lite` (~68%) | ~450 in + ~90 out tokens (`$0.30/$2.50` per 1M, uncached) | **$7,344** | $0.00024 |
| Tier 2: `DeepSeek-V4.1-Flash-1214` via River.ai (~7% failover) | ~450 in + ~90 out tokens (`$0.12/$0.48` per 1M, uncached) | **$204** | $0.00001 |
| Voice STT: `gemini-transcribe-1` (~5% voice notes) | 1.5M notes × ~15s (`~$0.0032/min`) | **$1,200** | $0.00004 |
| Vision damage check: `gemini-decision-2` (~2% refund photos) | 600k photos × ~1,400 in tokens (`$0.10/1M` in, `$0` out; `~$0.00014/photo`) | **$84** | <$0.00001 |
| Infra (Postgres HA, Redis, API/worker pods, R2, obs) | Managed PG + compute + R2 + Grafana/OTel | **~$3,200** | $0.00011 |
| **Total (30M msgs/month)** | | **~$12,032 / mo** | **$0.00040** |

At **$0.00040/msg** (**$0.00029/msg** AI-only), we sit **12.5× under the $0.005/msg budget**, leaving wide headroom for prompt growth, Eid bursts, or enabling context caching on brand policies to cut Tier 1 input spend further.

## 4. Monitoring & Rollback

- **Golden signals per tenant:** p50/p95/p99 latency, fallback tier ratio (Tier 1 vs. 2 vs. 3), average cost/msg vs. `$0.005`, payment timeout/429 rate, duplicate-refund invariant (must always be `0`), and pending approval SLA breaches.
- **Alerting:** PagerDuty/Telegram on any cross-tenant assertion failure, `failed_manual_review` spike, worker heartbeat loss (>60s), or Tier 1 error rate >10%.
- **Rollback & CI gate:** GitHub Actions runs the automated evaluation + red-team suite before pushing SHA-tagged images. Production deploys pull the new tag, run backward-compatible (expand/contract) migrations, verify `/readyz`, and automatically revert `IMAGE_TAG` to `.last_good_tag` if health checks fail.

## 5. Two Choices We Are Least Sure About

1. **Shared RLS schema vs. dedicated DBs for regulated enterprise tenants:** RLS with `NOBYPASSRLS` is fast, cheap, and operationally simple at 200 brands, *but* one catastrophic misconfiguration (e.g., an admin endpoint accidentally running under the migrator role) would expose multiple brands at once. Enterprise clients with strict compliance audits may eventually demand physical database separation.
2. **Synchronous `POST /webhook` LLM call vs. pure async (`202 Accepted` + callback):** The assignment requires returning the reply synchronously from `POST /webhook`, which ties API worker threads to LLM latency (up to 8s during Gemini slowness). At 120 peak RPS, switching channel webhooks to `202 Accepted` + outbound reply webhook will cut tail-latency pressure dramatically — we would validate which channels accept async replies before locking the v2 contract.
