"""Crash-safe outbox refund worker integrating with unmodified `mock_payments.py`.

How zero-double-refund & crash safety work:
  1. Claims one due job (`state='pending'` OR expired `state='dispatching'` lease)
     with `FOR UPDATE SKIP LOCKED`, immediately setting `lease_until = now() + 30s`
     and incrementing `attempt`.
  2. Whenever `attempt > 1` (retry or post-crash recovery), calls
     `GET /refunds?tenant={slug}&order_id={order_id}` BEFORE calling `POST /refund`.
     If the provider already recorded the refund, reconciles immediately without re-charging.
  3. Sends `POST /refund` with deterministic `Idempotency-Key` and `timeout=18s`
     (longer than mock_payments.py's 12s slow-response sleep).
  4. On 429/500/timeout, schedules exponential backoff + jitter using the SAME key.
"""
import asyncio
import os
import random
import socket
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import redis.asyncio as aioredis
from sqlalchemy import and_, or_, select

from app.core.config import settings
from app.core.database import platform_session
from app.core.logging import get_logger
from app.models import AlertEvent, AuditLog, Order, RefundJob, RefundRequest

log = get_logger("refund_worker")

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"


async def _reconcile_with_provider(
    client: httpx.AsyncClient, tenant_slug: str, order_id: str
) -> dict | None:
    try:
        resp = await client.get(
            f"{settings.mock_payments_url.rstrip('/')}/refunds",
            params={"tenant": tenant_slug, "order_id": order_id},
            timeout=10.0,
        )
        if resp.status_code == 200:
            rows = resp.json().get("refunds", [])
            if rows:
                return rows[0]
    except Exception as exc:
        log.warning("reconcile_error", tenant=tenant_slug, order_id=order_id, error=str(exc))
    return None


async def _claim_next_job() -> dict | None:
    now = datetime.now(UTC)
    lease_until = now + timedelta(seconds=settings.refund_lease_sec)

    async with platform_session() as session:
        stmt = (
            select(RefundJob)
            .where(
                or_(
                    and_(RefundJob.state == "pending", RefundJob.next_run_at <= now),
                    and_(RefundJob.state == "dispatching", RefundJob.lease_until < now),
                )
            )
            .order_by(RefundJob.next_run_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = (await session.execute(stmt)).scalar_one_or_none()
        if job is None:
            return None

        job.state = "dispatching"
        job.attempt += 1
        job.lease_until = lease_until
        job.worker_id = WORKER_ID

        req = await session.get(RefundRequest, job.refund_request_id)
        if req and req.status in ("approved_queued", "auto_queued", "pending_approval"):
            req.status = "dispatching"

        return {
            "id": job.id,
            "tenant_id": job.tenant_id,
            "refund_request_id": job.refund_request_id,
            "tenant_slug": job.tenant_slug,
            "order_id": job.order_id,
            "amount_bdt": job.amount_bdt,
            "idempotency_key": job.idempotency_key,
            "attempt": job.attempt,
            "max_attempts": job.max_attempts,
        }


async def _mark_completed(job_data: dict, refund_id: str, reconciled: bool) -> None:
    now = datetime.now(UTC)
    async with platform_session() as session:
        job = await session.get(RefundJob, job_data["id"])
        req = await session.get(RefundRequest, job_data["refund_request_id"])
        if job:
            job.state = "completed"
            job.lease_until = None
            job.reconciled_from_provider = reconciled
            job.last_error = None
        if req:
            req.status = "completed"
            req.provider_refund_id = refund_id
            req.completed_at = now
            req.last_error = None
            order = await session.get(Order, req.order_ref_id)
            if order:
                order.status = "refunded"
        session.add(
            AuditLog(
                tenant_id=job_data["tenant_id"],
                actor_type="worker",
                actor_id=WORKER_ID,
                action="refund.reconciled" if reconciled else "refund.completed",
                resource_type="refund_request",
                resource_id=str(job_data["refund_request_id"]),
                policy_version_id=req.policy_version_id if req else None,
                policy_version_tag=req.policy_version_tag if req else "",
                inputs_json={
                    "order_id": job_data["order_id"],
                    "amount_bdt": job_data["amount_bdt"],
                    "idempotency_key": job_data["idempotency_key"],
                    "attempt": job_data["attempt"],
                },
                outputs_json={"provider_refund_id": refund_id, "reconciled": reconciled},
            )
        )


async def _schedule_retry(job_data: dict, error_msg: str, *, terminal: bool = False) -> None:
    now = datetime.now(UTC)
    async with platform_session() as session:
        job = await session.get(RefundJob, job_data["id"])
        req = await session.get(RefundRequest, job_data["refund_request_id"])
        if not job:
            return
        job.last_error = error_msg[:500]
        job.lease_until = None

        if terminal or job.attempt >= job.max_attempts:
            job.state = "failed_manual_review"
            if req:
                req.status = "failed_manual_review"
                req.last_error = error_msg[:500]
            session.add(
                AlertEvent(
                    tenant_id=job_data["tenant_id"],
                    severity="critical",
                    alert_type="payment_failure",
                    title=f"Refund requires manual review: {job_data['order_id']}",
                    message=(
                        f"Permanent provider error ({error_msg})"
                        if terminal
                        else f"Moved to manual review after {job.attempt} attempts. Last error: {error_msg}"
                    ),
                    metric_value=float(job.attempt),
                    threshold_value=float(job.max_attempts),
                )
            )
            session.add(
                AuditLog(
                    tenant_id=job_data["tenant_id"],
                    actor_type="worker",
                    actor_id=WORKER_ID,
                    action="refund.failed_manual_review",
                    resource_type="refund_request",
                    resource_id=str(job_data["refund_request_id"]),
                    policy_version_id=req.policy_version_id if req else None,
                    policy_version_tag=req.policy_version_tag if req else "",
                    inputs_json={"order_id": job_data["order_id"], "attempt": job.attempt},
                    outputs_json={"error": error_msg[:300], "terminal": terminal},
                )
            )
        else:
            backoff = min(30.0, (1.5 ** job.attempt)) + random.uniform(0.1, 0.9)
            job.state = "pending"
            job.next_run_at = now + timedelta(seconds=backoff)


async def process_one_job(client: httpx.AsyncClient) -> bool:
    job_data = await _claim_next_job()
    if job_data is None:
        return False

    log.info(
        "refund_job_claimed",
        order_id=job_data["order_id"],
        tenant=job_data["tenant_slug"],
        attempt=job_data["attempt"],
    )

    # Mandatory reconciliation before retrying or after recovering an expired lease
    if job_data["attempt"] > 1:
        existing = await _reconcile_with_provider(client, job_data["tenant_slug"], job_data["order_id"])
        if existing and existing.get("refund_id"):
            log.info("refund_reconciled", order_id=job_data["order_id"], refund_id=existing["refund_id"])
            await _mark_completed(job_data, str(existing["refund_id"]), reconciled=True)
            return True

    # Dispatch POST /refund with deterministic Idempotency-Key & timeout > 12s
    try:
        resp = await client.post(
            f"{settings.mock_payments_url.rstrip('/')}/refund",
            json={
                "tenant": job_data["tenant_slug"],
                "order_id": job_data["order_id"],
                "amount_bdt": int(job_data["amount_bdt"]),
            },
            headers={"Idempotency-Key": job_data["idempotency_key"]},
            timeout=settings.refund_request_timeout_sec,
        )
        if resp.status_code == 200:
            body = resp.json()
            refund_id = str(body.get("refund_id", ""))
            await _mark_completed(job_data, refund_id, reconciled=False)
            log.info("refund_completed", order_id=job_data["order_id"], refund_id=refund_id)
            return True

        if resp.status_code in (429, 500, 502, 503, 504):
            await _schedule_retry(job_data, f"provider_http_{resp.status_code}:{resp.text}")
            return True

        if 400 <= resp.status_code < 500:
            await _schedule_retry(job_data, f"provider_client_http_{resp.status_code}:{resp.text}", terminal=True)
            return True

        await _schedule_retry(job_data, f"unexpected_http_{resp.status_code}:{resp.text}")
        return True
    except (httpx.ReadTimeout, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
        # Immediately attempt reconciliation in case the provider processed the request
        existing = await _reconcile_with_provider(client, job_data["tenant_slug"], job_data["order_id"])
        if existing and existing.get("refund_id"):
            await _mark_completed(job_data, str(existing["refund_id"]), reconciled=True)
            return True
        await _schedule_retry(job_data, f"network_error:{type(exc).__name__}:{exc}")
        return True
    except Exception as exc:
        await _schedule_retry(job_data, f"worker_error:{exc}")
        return True


async def run_worker_forever(stop_event: asyncio.Event | None = None) -> None:
    log.info("refund_worker_started", worker_id=WORKER_ID, mock_payments=settings.mock_payments_url)
    redis_client = None
    try:
        redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
    except Exception:
        redis_client = None

    async with httpx.AsyncClient() as client:
        while stop_event is None or not stop_event.is_set():
            try:
                if redis_client is not None:
                    await redis_client.setex("bhoroshadesk:worker:heartbeat", 30, datetime.now(UTC).isoformat())
            except Exception:
                pass

            try:
                handled = await process_one_job(client)
                if not handled:
                    await asyncio.sleep(settings.worker_poll_interval_sec)
            except Exception as exc:
                log.error("worker_loop_error", error=str(exc))
                await asyncio.sleep(settings.worker_poll_interval_sec)

    if redis_client is not None:
        await redis_client.aclose()


async def wait_for_refund(refund_request_id: UUID, timeout_sec: float = 45.0) -> RefundRequest | None:
    deadline = asyncio.get_running_loop().time() + timeout_sec
    while asyncio.get_running_loop().time() < deadline:
        async with platform_session() as session:
            req = await session.get(RefundRequest, refund_request_id)
            if req and req.status in ("completed", "failed_manual_review", "rejected"):
                return req
        await asyncio.sleep(0.5)
    return None
