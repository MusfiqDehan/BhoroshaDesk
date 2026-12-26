from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import case, desc, exists, func, or_, select

from app.api.deps import AuthContext, require_permission, resolve_current_tenant
from app.core.config import settings
from app.core.database import tenant_session
from app.core.pagination import Direction, InvalidCursorError, paginate_scalars
from app.core.responses import err, ok
from app.core.security import short_hash, verify_storage_signature
from app.models import (
    AlertEvent,
    AuditLog,
    Branch,
    BrandPolicy,
    Conversation,
    MediaAsset,
    Order,
    OrderIngestionIssue,
    OrderIngestionRun,
    RefundJob,
    RefundRequest,
    Role,
    Tenant,
    User,
    UserRole,
    WebhookEvent,
)
from app.services.ingestion import parse_order_date
from app.services.policy_engine import extract_structured_rules_from_md
from app.services.storage import get_storage

router = APIRouter(prefix="/api/v1", tags=["tenants"])


class BranchCreateIn(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    city: str = "Dhaka"
    address: str = ""
    phone: str = ""


class OrderResolveIn(BaseModel):
    status: str | None = None
    total_bdt: int | None = None
    order_date: str | None = None
    note: str = "Reviewed by operator"


class PolicyCreateIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    content_md: str = Field(min_length=10)
    effective_from: datetime
    structured_rules: dict = Field(default_factory=dict)


class RejectRefundIn(BaseModel):
    reason: str = "Rejected by human reviewer"


@router.get("/media/file")
async def download_local_media(key: str, token: str):
    if not verify_storage_signature(key, token):
        return err("INVALID_TOKEN", "Invalid or expired signed media URL", status_code=403)
    storage = get_storage()
    try:
        data = storage.get_bytes(key)
    except Exception:
        return err("NOT_FOUND", "Media object not found", status_code=404)
    mime = "image/jpeg"
    if key.endswith(".png"):
        mime = "image/png"
    elif key.endswith(".webp"):
        mime = "image/webp"
    elif key.endswith(".ogg"):
        mime = "audio/ogg"
    elif key.endswith(".wav"):
        mime = "audio/wav"
    elif key.endswith(".mp3"):
        mime = "audio/mpeg"
    elif key.endswith(".webm"):
        mime = "audio/webm"
    return Response(content=data, media_type=mime)


@router.get("/tenants/current/dashboard")
async def tenant_dashboard(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("analytics.read"))],
):
    async with tenant_session(tenant.id) as session:
        # 1. Single SQL aggregate over webhook_events (no ORM JSONB loading!)
        ev_agg = (
            await session.execute(
                select(
                    func.count(WebhookEvent.id).label("total_msgs"),
                    func.coalesce(func.avg(WebhookEvent.cost_usd), 0.0).label("avg_cost"),
                    func.coalesce(
                        func.percentile_cont(0.95).within_group(WebhookEvent.latency_ms), 0.0
                    ).label("p95_lat"),
                    func.count(WebhookEvent.id)
                    .filter(WebhookEvent.status == "failed_safe")
                    .label("failed_events"),
                ).where(WebhookEvent.tenant_id == tenant.id)
            )
        ).one()

        # 2. Lightweight 24-row projection for latency/cost chart (skips raw_payload/response_json)
        series_rows = (
            await session.execute(
                select(
                    WebhookEvent.event_id,
                    WebhookEvent.latency_ms,
                    WebhookEvent.cost_usd,
                    WebhookEvent.model_used,
                )
                .where(WebhookEvent.tenant_id == tenant.id)
                .order_by(desc(WebhookEvent.created_at))
                .limit(24)
            )
        ).all()

        # 3. Single GROUP BY query for refund status breakdown
        ref_counts = dict(
            (
                await session.execute(
                    select(RefundRequest.status, func.count(RefundRequest.id))
                    .where(RefundRequest.tenant_id == tenant.id)
                    .group_by(RefundRequest.status)
                )
            ).all()
        )
        pending_approvals = int(ref_counts.get("pending_approval", 0))
        completed_refunds = int(ref_counts.get("completed", 0))
        failed_refunds = int(ref_counts.get("failed_manual_review", 0))
        failed_events = int(ev_agg.failed_events or 0)

        # 4. Top 10 alerts & top 5 pending approvals (both backed by composite indexes)
        alerts = (
            await session.execute(
                select(AlertEvent)
                .where(AlertEvent.tenant_id == tenant.id)
                .order_by(desc(AlertEvent.created_at))
                .limit(10)
            )
        ).scalars().all()
        pending_list = (
            await session.execute(
                select(
                    RefundRequest.id,
                    RefundRequest.order_id,
                    RefundRequest.amount_bdt,
                    RefundRequest.policy_version_tag,
                    RefundRequest.created_at,
                )
                .where(RefundRequest.tenant_id == tenant.id, RefundRequest.status == "pending_approval")
                .order_by(desc(RefundRequest.created_at))
                .limit(5)
            )
        ).all()

        open_alerts_cnt = sum(1 for a in alerts if not a.acknowledged)

        series = [
            {
                "label": row.event_id,
                "latency_ms": int(row.latency_ms or 0),
                "cost_usd_milli": round(float(row.cost_usd or 0.0) * 1000, 4),
                "model": row.model_used,
            }
            for row in reversed(series_rows)
        ]

        return ok(
            {
                "tenant": {
                    "id": str(tenant.id),
                    "slug": tenant.slug,
                    "name": tenant.name,
                    "subdomain": tenant.subdomain,
                    "auto_refund_limit_bdt": tenant.auto_refund_limit_bdt,
                },
                "kpis": {
                    "total_messages": int(ev_agg.total_msgs or 0),
                    "avg_cost_usd": round(float(ev_agg.avg_cost or 0.0), 6),
                    "cost_budget_usd": settings.max_avg_cost_usd,
                    "p95_latency_ms": int(round(float(ev_agg.p95_lat or 0.0))),
                    "pending_approvals": pending_approvals,
                    "completed_refunds": completed_refunds,
                    "failed_refunds": failed_refunds,
                    "failed_events": failed_events,
                    "total_failures": failed_refunds + failed_events,
                    "open_alerts": open_alerts_cnt,
                },
                "series": series,
                "pending_list": [
                    {
                        "id": str(r.id),
                        "order_id": r.order_id,
                        "amount_bdt": r.amount_bdt,
                        "policy_version_tag": r.policy_version_tag,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in pending_list
                ],
                "alerts": [
                    {
                        "id": str(a.id),
                        "severity": a.severity,
                        "alert_type": a.alert_type,
                        "title": a.title,
                        "message": a.message,
                        "acknowledged": a.acknowledged,
                        "created_at": a.created_at.isoformat(),
                    }
                    for a in alerts
                ],
            }
        )


@router.get("/tenants/current/orders")
async def list_orders(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("orders.read"))],
    quality: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with tenant_session(tenant.id) as session:
        stmt = select(Order).where(Order.tenant_id == tenant.id)
        if quality:
            stmt = stmt.where(Order.data_quality_status == quality)
        if status:
            stmt = stmt.where(Order.status == status)
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Order.order_id.ilike(like),
                    Order.phone_e164.ilike(like),
                    Order.item.ilike(like),
                    Order.shipping_address.ilike(like),
                )
            )
        try:
            orders, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (Order.order_id, "asc", lambda o: o.order_id),
                    (Order.id, "asc", lambda o: o.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        last_run = (
            await session.execute(select(OrderIngestionRun).order_by(desc(OrderIngestionRun.created_at)).limit(1))
        ).scalar_one_or_none()
        issues = []
        if last_run:
            iss_rows = (
                await session.execute(
                    select(OrderIngestionIssue)
                    .where(
                        OrderIngestionIssue.run_id == last_run.id,
                        OrderIngestionIssue.tenant_slug == tenant.slug,
                        OrderIngestionIssue.disposition.in_(["undecided", "deduplicated", "rejected"]),
                    )
                    .limit(100)
                )
            ).scalars().all()
            issues = [
                {
                    "row_number": i.row_number,
                    "order_id": i.order_id,
                    "disposition": i.disposition,
                    "issue_type": i.issue_type,
                    "detail": i.detail,
                }
                for i in iss_rows
            ]

        return ok(
            {
                "orders": [
                    {
                        "id": str(o.id),
                        "customer_id": str(o.customer_id),
                        "order_id": o.order_id,
                        "phone_e164": o.phone_e164,
                        "item": o.item,
                        "qty": o.qty,
                        "total_bdt": o.total_bdt,
                        "order_date": o.order_date.isoformat() if o.order_date else None,
                        "order_date_raw": o.order_date_raw,
                        "status": o.status,
                        "payment_method": o.payment_method,
                        "shipping_address": o.shipping_address,
                        "data_quality_status": o.data_quality_status,
                        "data_quality_notes": o.data_quality_notes,
                    }
                    for o in orders
                ],
                "ingestion_summary": last_run.summary_json if last_run else None,
                "issues": issues,
            },
            pagination=page_meta,
        )


@router.patch("/tenants/current/orders/{order_uuid}/resolve")
async def resolve_order_issue(
    order_uuid: UUID,
    body: OrderResolveIn,
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    auth: Annotated[AuthContext, Depends(require_permission("orders.resolve"))],
):
    async with tenant_session(tenant.id) as session:
        order = await session.get(Order, order_uuid)
        if not order or order.tenant_id != tenant.id:
            return err("NOT_FOUND", "Order not found", status_code=404)
        if body.status:
            order.status = body.status
        if body.total_bdt is not None and body.total_bdt > 0:
            order.total_bdt = body.total_bdt
        if body.order_date:
            parsed_dt, _meta = parse_order_date(body.order_date)
            if parsed_dt is None:
                return err("INVALID_DATE", f"Invalid calendar date: '{body.order_date}'", status_code=400)
            order.order_date = parsed_dt
        order.data_quality_status = "resolved"
        order.data_quality_notes = list(order.data_quality_notes or []) + [f"resolved_by:{auth.user.email}:{body.note}"]
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="order.quality_resolved",
                resource_type="order",
                resource_id=order.order_id,
                inputs_json=body.model_dump(exclude_none=True),
                outputs_json={
                    "status": order.status,
                    "total_bdt": order.total_bdt,
                    "order_date": order.order_date.isoformat() if order.order_date else None,
                    "data_quality_status": order.data_quality_status,
                },
            )
        )
        return ok(
            {
                "id": str(order.id),
                "order_id": order.order_id,
                "status": order.status,
                "total_bdt": order.total_bdt,
                "order_date": order.order_date.isoformat() if order.order_date else None,
                "data_quality_status": order.data_quality_status,
            }
        )


@router.get("/tenants/current/refunds")
async def list_refunds(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("refunds.read"))],
    status: str | None = Query(default=None),
    requires_approval: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    storage = get_storage()
    async with tenant_session(tenant.id) as session:
        stmt = select(RefundRequest).where(RefundRequest.tenant_id == tenant.id)
        if status:
            stmt = stmt.where(RefundRequest.status == status)
        if requires_approval is not None:
            stmt = stmt.where(RefundRequest.requires_approval.is_(requires_approval))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    RefundRequest.order_id.ilike(like),
                    RefundRequest.phone_e164.ilike(like),
                    RefundRequest.customer_message.ilike(like),
                    RefundRequest.reason.ilike(like),
                    RefundRequest.approved_by_email.ilike(like),
                )
            )
        try:
            rows, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (RefundRequest.created_at, "desc", lambda r: r.created_at),
                    (RefundRequest.id, "desc", lambda r: r.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        # Batch-load all referenced MediaAssets in ONE query (eliminates N+1!)
        all_asset_ids: set[UUID] = set()
        for r in rows:
            for aid in r.evidence_asset_ids or []:
                try:
                    all_asset_ids.add(UUID(aid))
                except Exception:
                    pass
        assets_by_id: dict[UUID, MediaAsset] = {}
        if all_asset_ids:
            asset_rows = (
                await session.execute(select(MediaAsset).where(MediaAsset.id.in_(all_asset_ids)))
            ).scalars().all()
            assets_by_id = {a.id: a for a in asset_rows}

        items = []
        for r in rows:
            evidence_urls = []
            for aid in r.evidence_asset_ids or []:
                try:
                    asset = assets_by_id.get(UUID(aid))
                    if asset and asset.media_type == "image":
                        evidence_urls.append(storage.presign_download(asset.storage_key))
                except Exception:
                    pass
            items.append(
                {
                    "id": str(r.id),
                    "customer_id": str(r.customer_id),
                    "order_id": r.order_id,
                    "phone_e164": r.phone_e164,
                    "amount_bdt": r.amount_bdt,
                    "reason": r.reason,
                    "customer_message": r.customer_message,
                    "status": r.status,
                    "requires_approval": r.requires_approval,
                    "idempotency_key": r.idempotency_key,
                    "policy_version_tag": r.policy_version_tag,
                    "source_event_id": r.source_event_id,
                    "damage_assessment": r.damage_assessment_json,
                    "evidence_urls": evidence_urls,
                    "approved_by_email": r.approved_by_email,
                    "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                    "rejection_reason": r.rejection_reason,
                    "provider_refund_id": r.provider_refund_id,
                    "last_error": r.last_error,
                    "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                    "created_at": r.created_at.isoformat(),
                }
            )
        return ok(items, pagination=page_meta)


@router.post("/tenants/current/refunds/{refund_id}/approve")
async def approve_refund(
    refund_id: UUID,
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    auth: Annotated[AuthContext, Depends(require_permission("refunds.approve"))],
):
    """Atomic human approval with SELECT ... FOR UPDATE.

    If two approvers click simultaneously, exactly one succeeds (200) and
    the other receives 409 Conflict — guaranteeing at most one outbox job.
    """
    async with tenant_session(tenant.id) as session:
        stmt = (
            select(RefundRequest)
            .where(RefundRequest.id == refund_id, RefundRequest.tenant_id == tenant.id)
            .with_for_update()
        )
        req = (await session.execute(stmt)).scalar_one_or_none()
        if not req:
            return err("NOT_FOUND", "Refund request not found", status_code=404)
        if req.status != "pending_approval":
            return err(
                "ALREADY_DECIDED",
                f"Refund {req.order_id} is already '{req.status}'"
                + (f" (by {req.approved_by_email})" if req.approved_by_email else ""),
                status_code=409,
            )

        now = datetime.now(UTC)
        req.status = "approved_queued"
        req.approved_by = auth.user.id
        req.approved_by_email = auth.user.email
        req.approved_at = now

        existing_job = (
            await session.execute(select(RefundJob).where(RefundJob.refund_request_id == req.id))
        ).scalar_one_or_none()
        if existing_job is None:
            session.add(
                RefundJob(
                    tenant_id=tenant.id,
                    refund_request_id=req.id,
                    tenant_slug=tenant.slug,
                    order_id=req.order_id,
                    amount_bdt=req.amount_bdt,
                    idempotency_key=req.idempotency_key,
                    state="pending",
                    max_attempts=settings.refund_max_attempts,
                )
            )
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="refund.approved",
                resource_type="refund_request",
                resource_id=str(req.id),
                policy_version_id=req.policy_version_id,
                policy_version_tag=req.policy_version_tag,
                inputs_json={"order_id": req.order_id, "amount_bdt": req.amount_bdt},
                outputs_json={"status": "approved_queued", "idempotency_key": req.idempotency_key},
            )
        )
        return ok(
            {
                "id": str(req.id),
                "order_id": req.order_id,
                "status": req.status,
                "approved_by_email": req.approved_by_email,
                "idempotency_key": req.idempotency_key,
            }
        )


@router.post("/tenants/current/refunds/{refund_id}/reject")
async def reject_refund(
    refund_id: UUID,
    body: RejectRefundIn,
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    auth: Annotated[AuthContext, Depends(require_permission("refunds.approve"))],
):
    async with tenant_session(tenant.id) as session:
        stmt = (
            select(RefundRequest)
            .where(RefundRequest.id == refund_id, RefundRequest.tenant_id == tenant.id)
            .with_for_update()
        )
        req = (await session.execute(stmt)).scalar_one_or_none()
        if not req:
            return err("NOT_FOUND", "Refund request not found", status_code=404)
        if req.status != "pending_approval":
            return err("ALREADY_DECIDED", f"Refund {req.order_id} is already '{req.status}'", status_code=409)

        req.status = "rejected"
        req.approved_by = auth.user.id
        req.approved_by_email = auth.user.email
        req.approved_at = datetime.now(UTC)
        req.rejection_reason = body.reason
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="refund.rejected",
                resource_type="refund_request",
                resource_id=str(req.id),
                policy_version_id=req.policy_version_id,
                policy_version_tag=req.policy_version_tag,
                inputs_json={"order_id": req.order_id, "amount_bdt": req.amount_bdt},
                outputs_json={"status": "rejected", "reason": body.reason},
            )
        )
        return ok({"id": str(req.id), "status": req.status})


@router.get("/tenants/current/policies")
async def list_policies(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("policies.read"))],
    status: Literal["all", "active", "scheduled", "inactive"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    now = datetime.now(UTC)
    async with tenant_session(tenant.id) as session:
        stmt = select(BrandPolicy).where(BrandPolicy.tenant_id == tenant.id)
        if status == "active":
            stmt = stmt.where(BrandPolicy.is_active.is_(True), BrandPolicy.effective_from <= now)
        elif status == "scheduled":
            stmt = stmt.where(BrandPolicy.is_active.is_(True), BrandPolicy.effective_from > now)
        elif status == "inactive":
            stmt = stmt.where(BrandPolicy.is_active.is_(False))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    BrandPolicy.title.ilike(like),
                    BrandPolicy.version_tag.ilike(like),
                    BrandPolicy.content_md.ilike(like),
                )
            )
        try:
            rows, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (BrandPolicy.version, "desc", lambda p: p.version),
                    (BrandPolicy.id, "desc", lambda p: p.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        return ok(
            [
                {
                    "id": str(p.id),
                    "version": p.version,
                    "version_tag": p.version_tag,
                    "title": p.title,
                    "content_md": p.content_md,
                    "structured_rules": p.structured_rules,
                    "checksum": p.checksum,
                    "effective_from": p.effective_from.isoformat(),
                    "is_active": p.is_active,
                    "created_at": p.created_at.isoformat(),
                }
                for p in rows
            ],
            pagination=page_meta,
        )


@router.post("/tenants/current/policies")
async def publish_policy(
    body: PolicyCreateIn,
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    auth: Annotated[AuthContext, Depends(require_permission("policies.write"))],
):
    async with tenant_session(tenant.id) as session:
        max_ver = int(
            (await session.execute(select(func.max(BrandPolicy.version)).where(BrandPolicy.tenant_id == tenant.id))).scalar() or 0
        )
        next_ver = max_ver + 1
        tag = f"{tenant.slug}-v{next_ver}"
        eff = body.effective_from if body.effective_from.tzinfo else body.effective_from.replace(tzinfo=UTC)
        resolved_rules = body.structured_rules or extract_structured_rules_from_md(body.content_md)
        pol = BrandPolicy(
            tenant_id=tenant.id,
            version=next_ver,
            version_tag=tag,
            title=body.title,
            content_md=body.content_md,
            structured_rules=resolved_rules,
            checksum=short_hash(body.content_md, 16),
            effective_from=eff,
            created_by=auth.user.id,
        )
        session.add(pol)
        await session.flush()
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="policy.published",
                resource_type="brand_policy",
                resource_id=tag,
                policy_version_id=pol.id,
                policy_version_tag=tag,
                outputs_json={"effective_from": eff.isoformat(), "checksum": pol.checksum},
            )
        )
        return ok({"id": str(pol.id), "version": pol.version, "version_tag": tag, "effective_from": eff.isoformat()}, status_code=201)


@router.get("/tenants/current/branches")
async def list_branches(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("orders.read"))],
    status: Literal["all", "active", "inactive"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with tenant_session(tenant.id) as session:
        stmt = select(Branch).where(Branch.tenant_id == tenant.id)
        if status == "active":
            stmt = stmt.where(Branch.is_active.is_(True))
        elif status == "inactive":
            stmt = stmt.where(Branch.is_active.is_(False))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Branch.code.ilike(like),
                    Branch.name.ilike(like),
                    Branch.city.ilike(like),
                    Branch.address.ilike(like),
                )
            )
        try:
            rows, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (Branch.is_default, "desc", lambda b: b.is_default),
                    (Branch.name, "asc", lambda b: b.name),
                    (Branch.id, "asc", lambda b: b.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        return ok(
            [
                {
                    "id": str(b.id),
                    "code": b.code,
                    "name": b.name,
                    "city": b.city,
                    "address": b.address,
                    "phone": b.phone,
                    "is_default": b.is_default,
                    "is_active": b.is_active,
                }
                for b in rows
            ],
            pagination=page_meta,
        )


@router.post("/tenants/current/branches")
async def create_branch(
    body: BranchCreateIn,
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("branches.manage"))],
):
    async with tenant_session(tenant.id) as session:
        br = Branch(
            tenant_id=tenant.id,
            code=body.code.upper(),
            name=body.name,
            city=body.city,
            address=body.address,
            phone=body.phone,
        )
        session.add(br)
        await session.flush()
        return ok({"id": str(br.id), "code": br.code, "name": br.name}, status_code=201)


@router.get("/tenants/current/conversations")
async def list_conversations(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("conversations.read"))],
    handover: Literal["all", "true", "false"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with tenant_session(tenant.id) as session:
        totals_row = (
            await session.execute(
                select(
                    func.count(Conversation.id).label("all_total"),
                    func.coalesce(
                        func.sum(case((Conversation.assigned_to_human.is_(True), 1), else_=0)), 0
                    ).label("needs_human_total"),
                ).where(Conversation.tenant_id == tenant.id)
            )
        ).one()
        all_total = int(totals_row.all_total or 0)
        needs_human_total = int(totals_row.needs_human_total or 0)

        stmt = select(Conversation).where(Conversation.tenant_id == tenant.id)
        if handover == "true":
            stmt = stmt.where(Conversation.assigned_to_human.is_(True))
        elif handover == "false":
            stmt = stmt.where(Conversation.assigned_to_human.is_(False))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Conversation.phone_e164.ilike(like),
                    Conversation.last_order_id.ilike(like),
                    Conversation.last_intent.ilike(like),
                    Conversation.handover_reason.ilike(like),
                )
            )
        try:
            convs, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (Conversation.last_message_at, "desc", lambda c: c.last_message_at),
                    (Conversation.id, "desc", lambda c: c.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
                extra_meta={"all_total": all_total, "needs_human_total": needs_human_total},
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        # Batch-load lightweight event projections for all conversations in ONE query (eliminates N+1!)
        conv_ids = [c.id for c in convs]
        events_by_conv: dict[UUID, list[dict]] = {cid: [] for cid in conv_ids}
        if conv_ids:
            ev_rows = (
                await session.execute(
                    select(
                        WebhookEvent.conversation_id,
                        WebhookEvent.event_id,
                        WebhookEvent.seq,
                        WebhookEvent.message_text,
                        WebhookEvent.transcript_text,
                        WebhookEvent.reply_text,
                        WebhookEvent.action_taken,
                        WebhookEvent.status,
                        WebhookEvent.model_used,
                        WebhookEvent.cost_usd,
                        WebhookEvent.latency_ms,
                        WebhookEvent.response_json["receipt_stamp"].astext.label("receipt_stamp"),
                    )
                    .where(WebhookEvent.conversation_id.in_(conv_ids))
                    .order_by(WebhookEvent.seq.asc(), WebhookEvent.created_at.asc())
                )
            ).all()
            for e in ev_rows:
                if e.conversation_id in events_by_conv:
                    events_by_conv[e.conversation_id].append(
                        {
                            "event_id": e.event_id,
                            "seq": e.seq,
                            "message_text": e.message_text,
                            "transcript_text": e.transcript_text,
                            "reply_text": e.reply_text,
                            "action_taken": e.action_taken,
                            "status": e.status,
                            "model_used": e.model_used,
                            "cost_usd": e.cost_usd,
                            "latency_ms": e.latency_ms,
                            "receipt_stamp": e.receipt_stamp or "",
                        }
                    )

        items = [
            {
                "id": str(c.id),
                "phone_e164": c.phone_e164,
                "highest_seq": c.highest_seq,
                "last_intent": c.last_intent,
                "last_order_id": c.last_order_id,
                "assigned_to_human": c.assigned_to_human,
                "handover_reason": c.handover_reason,
                "last_message_at": c.last_message_at.isoformat(),
                "events": events_by_conv.get(c.id, []),
            }
            for c in convs
        ]
        return ok(items, pagination=page_meta)


@router.post("/tenants/current/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: UUID,
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    auth: Annotated[AuthContext, Depends(require_permission("analytics.read"))],
):
    async with tenant_session(tenant.id) as session:
        alert = await session.get(AlertEvent, alert_id)
        if not alert or alert.tenant_id != tenant.id:
            return err("NOT_FOUND", "Alert not found", status_code=404)
        alert.acknowledged = True
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="alert.acknowledged",
                resource_type="alert_event",
                resource_id=str(alert.id),
                outputs_json={"alert_type": alert.alert_type, "title": alert.title},
            )
        )
        return ok({"id": str(alert.id), "acknowledged": True})


@router.post("/tenants/current/conversations/{conv_id}/resolve-handover")
async def resolve_conversation_handover(
    conv_id: UUID,
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    auth: Annotated[AuthContext, Depends(require_permission("conversations.read"))],
):
    async with tenant_session(tenant.id) as session:
        conv = await session.get(Conversation, conv_id)
        if not conv or conv.tenant_id != tenant.id:
            return err("NOT_FOUND", "Conversation not found", status_code=404)
        conv.assigned_to_human = False
        conv.handover_reason = None
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="conversation.handover_resolved",
                resource_type="conversation",
                resource_id=str(conv.id),
                outputs_json={"phone_e164": conv.phone_e164},
            )
        )
        return ok({"id": str(conv.id), "assigned_to_human": False})


@router.get("/tenants/current/audit")
async def tenant_audit(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("audit.read"))],
    actor_type: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with tenant_session(tenant.id) as session:
        stmt = select(AuditLog).where(AuditLog.tenant_id == tenant.id)
        if actor_type:
            stmt = stmt.where(AuditLog.actor_type == actor_type)
        if resource_type:
            stmt = stmt.where(AuditLog.resource_type == resource_type)
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    AuditLog.action.ilike(like),
                    AuditLog.actor_id.ilike(like),
                    AuditLog.resource_id.ilike(like),
                    AuditLog.policy_version_tag.ilike(like),
                )
            )
        resource_types = sorted(
            {
                r
                for r in (
                    await session.execute(
                        select(AuditLog.resource_type).where(AuditLog.tenant_id == tenant.id).distinct()
                    )
                )
                .scalars()
                .all()
                if r
            }
        )
        try:
            rows, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (AuditLog.created_at, "desc", lambda entry: entry.created_at),
                    (AuditLog.id, "desc", lambda entry: entry.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
                extra_meta={"resource_types": resource_types},
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        return ok(
            [
                {
                    "id": str(entry.id),
                    "actor_type": entry.actor_type,
                    "actor_id": entry.actor_id,
                    "action": entry.action,
                    "resource_type": entry.resource_type,
                    "resource_id": entry.resource_id,
                    "policy_version_tag": entry.policy_version_tag,
                    "model_tier": entry.model_tier,
                    "cost_usd": entry.cost_usd,
                    "latency_ms": entry.latency_ms,
                    "inputs_json": entry.inputs_json,
                    "outputs_json": entry.outputs_json,
                    "created_at": entry.created_at.isoformat(),
                }
                for entry in rows
            ],
            pagination=page_meta,
        )


@router.get("/tenants/current/team")
async def tenant_team(
    tenant: Annotated[Tenant, Depends(resolve_current_tenant)],
    _auth: Annotated[AuthContext, Depends(require_permission("team.manage"))],
    role: str | None = Query(default=None),
    status: Literal["all", "active", "disabled"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with tenant_session(tenant.id) as session:
        stmt = select(User).where(User.tenant_id == tenant.id)
        if status == "active":
            stmt = stmt.where(User.is_active.is_(True))
        elif status == "disabled":
            stmt = stmt.where(User.is_active.is_(False))
        if role and role.strip():
            stmt = stmt.where(
                exists(
                    select(1)
                    .select_from(UserRole)
                    .join(Role, Role.id == UserRole.role_id)
                    .where(UserRole.user_id == User.id, Role.code == role.strip())
                )
            )
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like)))

        available_roles = sorted(
            {
                r
                for r in (
                    await session.execute(
                        select(Role.code)
                        .join(UserRole, UserRole.role_id == Role.id)
                        .join(User, User.id == UserRole.user_id)
                        .where(User.tenant_id == tenant.id)
                        .distinct()
                    )
                )
                .scalars()
                .all()
                if r
            }
        )
        try:
            users, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (User.full_name, "asc", lambda u: u.full_name),
                    (User.id, "asc", lambda u: u.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
                extra_meta={"available_roles": available_roles},
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        # Batch-load roles for all page users in ONE query (eliminates N+1!)
        user_ids = [u.id for u in users]
        roles_by_user: dict[UUID, list[str]] = {uid: [] for uid in user_ids}
        if user_ids:
            ur_rows = (
                await session.execute(
                    select(UserRole.user_id, Role.code)
                    .join(Role, Role.id == UserRole.role_id)
                    .where(UserRole.user_id.in_(user_ids))
                )
            ).all()
            for uid, rcode in ur_rows:
                roles_by_user.setdefault(uid, []).append(rcode)

        items = [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "roles": sorted(roles_by_user.get(u.id, [])),
                "branch_ids": u.branch_ids or [],
                "is_active": u.is_active,
            }
            for u in users
        ]
        return ok(items, pagination=page_meta)
