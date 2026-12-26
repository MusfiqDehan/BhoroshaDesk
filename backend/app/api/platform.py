import secrets
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, exists, func, or_, select

from app.api.deps import AuthContext, invalidate_tenant_cache, require_permission, require_platform_user
from app.core.config import settings
from app.core.database import platform_session
from app.core.pagination import Direction, InvalidCursorError, paginate_scalars
from app.core.responses import err, ok
from app.models import (
    AlertEvent,
    AuditLog,
    Branch,
    FeatureDefinition,
    Permission,
    Plan,
    PlanFeature,
    RedTeamRun,
    RefundRequest,
    Role,
    RolePermission,
    Tenant,
    TenantFeatureOverride,
    User,
    WebhookEvent,
)

router = APIRouter(prefix="/api/v1/platform", tags=["platform"])


class TenantCreateIn(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=2, max_length=120)
    category: str = "retail"
    auto_refund_limit_bdt: int = 2000
    plan_code: str = "group"


class TenantUpdateIn(BaseModel):
    name: str | None = None
    status: str | None = None  # active | suspended | read_only
    auto_refund_limit_bdt: int | None = None
    webhook_hmac_required: bool | None = None
    rotate_webhook_secret: bool = False
    plan_code: str | None = None


class FeatureGlobalToggleIn(BaseModel):
    global_enabled: bool


class FeatureTenantOverrideIn(BaseModel):
    tenant_id: UUID
    enabled: bool | None  # None clears override
    reason: str = ""


class PlanFeatureToggleIn(BaseModel):
    plan_id: UUID
    enabled: bool


@router.get("/overview")
async def platform_overview(
    _auth: Annotated[AuthContext, Depends(require_platform_user())],
    status: str | None = Query(default=None),
    hmac: Literal["all", "required", "open"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with platform_session() as session:
        # 1. Global totals in compact grouped queries (zero N+1!)
        total_brands = int((await session.execute(select(func.count(Tenant.id)))).scalar() or 0)
        ev_totals = (
            await session.execute(
                select(
                    func.count(WebhookEvent.id).label("total_events"),
                    func.coalesce(func.avg(WebhookEvent.cost_usd), 0.0).label("avg_cost"),
                    func.coalesce(func.avg(WebhookEvent.latency_ms), 0.0).label("avg_latency"),
                    func.coalesce(
                        func.percentile_cont(0.95).within_group(WebhookEvent.latency_ms), 0.0
                    ).label("p95_latency"),
                    func.count(WebhookEvent.id)
                    .filter(WebhookEvent.status == "failed_safe")
                    .label("failed_events"),
                )
            )
        ).one()
        ref_totals = dict(
            (
                await session.execute(select(RefundRequest.status, func.count(RefundRequest.id)).group_by(RefundRequest.status))
            ).all()
        )
        pending_approvals = int(ref_totals.get("pending_approval", 0))
        completed_refunds = int(ref_totals.get("completed", 0))
        failed_refunds = int(ref_totals.get("failed_manual_review", 0))
        open_alerts = int(
            (await session.execute(select(func.count(AlertEvent.id)).where(AlertEvent.acknowledged.is_(False)))).scalar()
            or 0
        )
        latest_rt = (
            await session.execute(select(RedTeamRun).order_by(desc(RedTeamRun.created_at)).limit(1))
        ).scalar_one_or_none()

        stmt = select(Tenant)
        if status:
            stmt = stmt.where(Tenant.status == status)
        if hmac == "required":
            stmt = stmt.where(Tenant.webhook_hmac_required.is_(True))
        elif hmac == "open":
            stmt = stmt.where(Tenant.webhook_hmac_required.is_(False))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Tenant.slug.ilike(like),
                    Tenant.name.ilike(like),
                    Tenant.subdomain.ilike(like),
                    Tenant.category.ilike(like),
                )
            )
        try:
            tenants, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (Tenant.slug, "asc", lambda t: t.slug),
                    (Tenant.id, "asc", lambda t: t.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        # 2. Bulk per-brand metrics via GROUP BY (eliminates 4N N+1 queries and adds latency/failures/alerts!)
        tenant_ids = [t.id for t in tenants]
        ev_by_tid: dict[UUID, Any] = {}
        ref_by_tid: dict[UUID, tuple[int, int]] = {}
        br_by_tid: dict[UUID, int] = {}
        alert_by_tid: dict[UUID, int] = {}

        if tenant_ids:
            ev_rows = (
                await session.execute(
                    select(
                        WebhookEvent.tenant_id,
                        func.count(WebhookEvent.id).label("cnt"),
                        func.coalesce(func.avg(WebhookEvent.cost_usd), 0.0).label("avg_c"),
                        func.coalesce(
                            func.percentile_cont(0.95).within_group(WebhookEvent.latency_ms), 0.0
                        ).label("p95_lat"),
                        func.count(WebhookEvent.id)
                        .filter(WebhookEvent.status == "failed_safe")
                        .label("failed_ev"),
                    )
                    .where(WebhookEvent.tenant_id.in_(tenant_ids))
                    .group_by(WebhookEvent.tenant_id)
                )
            ).all()
            ev_by_tid = {r.tenant_id: r for r in ev_rows}

            ref_rows = (
                await session.execute(
                    select(
                        RefundRequest.tenant_id,
                        func.count(RefundRequest.id)
                        .filter(RefundRequest.status == "pending_approval")
                        .label("pend"),
                        func.count(RefundRequest.id)
                        .filter(RefundRequest.status == "failed_manual_review")
                        .label("failed"),
                    )
                    .where(RefundRequest.tenant_id.in_(tenant_ids))
                    .group_by(RefundRequest.tenant_id)
                )
            ).all()
            ref_by_tid = {r.tenant_id: (int(r.pend or 0), int(r.failed or 0)) for r in ref_rows}

            br_rows = (
                await session.execute(
                    select(Branch.tenant_id, func.count(Branch.id))
                    .where(Branch.tenant_id.in_(tenant_ids))
                    .group_by(Branch.tenant_id)
                )
            ).all()
            br_by_tid = {tid: int(cnt or 0) for tid, cnt in br_rows}

            al_rows = (
                await session.execute(
                    select(AlertEvent.tenant_id, func.count(AlertEvent.id))
                    .where(AlertEvent.tenant_id.in_(tenant_ids), AlertEvent.acknowledged.is_(False))
                    .group_by(AlertEvent.tenant_id)
                )
            ).all()
            alert_by_tid = {tid: int(cnt or 0) for tid, cnt in al_rows}

        # 3. Recent cross-brand alerts for the platform alert panel
        all_tenant_slugs = {
            tid: slug for tid, slug in (await session.execute(select(Tenant.id, Tenant.slug))).all()
        }
        recent_alerts = (
            await session.execute(
                select(AlertEvent).order_by(AlertEvent.acknowledged.asc(), desc(AlertEvent.created_at)).limit(8)
            )
        ).scalars().all()

        brand_rows = []
        for t in tenants:
            ev_r = ev_by_tid.get(t.id)
            pend, fail_ref = ref_by_tid.get(t.id, (0, 0))
            fail_ev = int(ev_r.failed_ev or 0) if ev_r else 0
            brand_rows.append(
                {
                    "id": str(t.id),
                    "slug": t.slug,
                    "name": t.name,
                    "status": t.status,
                    "subdomain": t.subdomain,
                    "messages": int(ev_r.cnt or 0) if ev_r else 0,
                    "pending_approvals": pend,
                    "failed_refunds": fail_ref,
                    "failed_events": fail_ev,
                    "failures": fail_ref + fail_ev,
                    "open_alerts": alert_by_tid.get(t.id, 0),
                    "branches": br_by_tid.get(t.id, 0),
                    "avg_cost_usd": round(float(ev_r.avg_c or 0.0), 6) if ev_r else 0.0,
                    "p95_latency_ms": int(round(float(ev_r.p95_lat or 0.0))) if ev_r else 0,
                    "auto_refund_limit_bdt": t.auto_refund_limit_bdt,
                    "webhook_hmac_required": t.webhook_hmac_required,
                }
            )

        return ok(
            {
                "totals": {
                    "brands": total_brands,
                    "messages": int(ev_totals.total_events or 0),
                    "avg_cost_usd": round(float(ev_totals.avg_cost or 0.0), 6),
                    "cost_budget_usd": settings.max_avg_cost_usd,
                    "avg_latency_ms": int(round(float(ev_totals.avg_latency or 0.0))),
                    "p95_latency_ms": int(round(float(ev_totals.p95_latency or 0.0))),
                    "pending_approvals": pending_approvals,
                    "completed_refunds": completed_refunds,
                    "failed_refunds": failed_refunds,
                    "failed_events": int(ev_totals.failed_events or 0),
                    "total_failures": failed_refunds + int(ev_totals.failed_events or 0),
                    "open_alerts": open_alerts,
                    "red_team_pass_rate": latest_rt.pass_rate if latest_rt else None,
                },
                "brands": brand_rows,
                "alerts": [
                    {
                        "id": str(a.id),
                        "tenant_slug": all_tenant_slugs.get(a.tenant_id, "platform") if a.tenant_id else "platform",
                        "severity": a.severity,
                        "alert_type": a.alert_type,
                        "title": a.title,
                        "message": a.message,
                        "acknowledged": a.acknowledged,
                        "created_at": a.created_at.isoformat(),
                    }
                    for a in recent_alerts
                ],
            },
            pagination=page_meta,
        )


@router.post("/alerts/{alert_id}/acknowledge")
async def platform_acknowledge_alert(
    alert_id: UUID,
    auth: Annotated[AuthContext, Depends(require_platform_user())],
):
    async with platform_session() as session:
        alert = await session.get(AlertEvent, alert_id)
        if not alert:
            return err("NOT_FOUND", "Alert not found", status_code=404)
        alert.acknowledged = True
        session.add(
            AuditLog(
                tenant_id=alert.tenant_id,
                actor_type="human",
                actor_id=auth.user.email,
                action="platform.alert.acknowledged",
                resource_type="alert_event",
                resource_id=str(alert.id),
                outputs_json={"alert_type": alert.alert_type, "title": alert.title},
            )
        )
        return ok({"id": str(alert.id), "acknowledged": True})


@router.get("/tenants")
async def list_tenants(
    _auth: Annotated[AuthContext, Depends(require_platform_user())],
    status: str | None = Query(default=None),
    hmac: Literal["all", "required", "open"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with platform_session() as session:
        plans = {p.id: p.code for p in (await session.execute(select(Plan))).scalars().all()}
        stmt = select(Tenant)
        if status:
            stmt = stmt.where(Tenant.status == status)
        if hmac == "required":
            stmt = stmt.where(Tenant.webhook_hmac_required.is_(True))
        elif hmac == "open":
            stmt = stmt.where(Tenant.webhook_hmac_required.is_(False))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Tenant.slug.ilike(like),
                    Tenant.name.ilike(like),
                    Tenant.subdomain.ilike(like),
                    Tenant.category.ilike(like),
                )
            )
        try:
            tenants, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (Tenant.slug, "asc", lambda t: t.slug),
                    (Tenant.id, "asc", lambda t: t.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        # Bulk-load branches, features, plan_features, and overrides in 4 queries (eliminates 4N N+1!)
        tenant_ids = [t.id for t in tenants]
        br_by_tid: dict[UUID, int] = {}
        if tenant_ids:
            br_rows = (
                await session.execute(
                    select(Branch.tenant_id, func.count(Branch.id))
                    .where(Branch.tenant_id.in_(tenant_ids))
                    .group_by(Branch.tenant_id)
                )
            ).all()
            br_by_tid = {tid: int(cnt or 0) for tid, cnt in br_rows}

        all_feats = (await session.execute(select(FeatureDefinition))).scalars().all()
        all_pfs = (await session.execute(select(PlanFeature))).scalars().all()
        pf_map = {(pf.plan_id, pf.feature_id): pf.enabled for pf in all_pfs}
        all_ovs = (
            (await session.execute(select(TenantFeatureOverride).where(TenantFeatureOverride.tenant_id.in_(tenant_ids))))
            .scalars()
            .all()
            if tenant_ids
            else []
        )
        ov_map = {(ov.tenant_id, ov.feature_id): ov.enabled for ov in all_ovs}

        items = []
        for t in tenants:
            enabled_feats = []
            for f in all_feats:
                plan_on = pf_map.get((t.plan_id, f.id), f.global_enabled) if t.plan_id else f.global_enabled
                ov_val = ov_map.get((t.id, f.id), None)
                if f.global_enabled and (ov_val if ov_val is not None else plan_on):
                    enabled_feats.append(f.key)
            items.append(
                {
                    "id": str(t.id),
                    "slug": t.slug,
                    "name": t.name,
                    "category": t.category,
                    "subdomain": t.subdomain,
                    "status": t.status,
                    "plan_code": plans.get(t.plan_id, "group"),
                    "auto_refund_limit_bdt": t.auto_refund_limit_bdt,
                    "webhook_hmac_required": t.webhook_hmac_required,
                    "has_webhook_secret": bool(t.webhook_secret),
                    "branch_count": br_by_tid.get(t.id, 0),
                    "enabled_features": enabled_feats,
                    "created_at": t.created_at.isoformat(),
                }
            )
        return ok(items, pagination=page_meta)


@router.post("/tenants")
async def create_tenant(
    body: TenantCreateIn,
    auth: Annotated[AuthContext, Depends(require_permission("platform.tenants.manage"))],
):
    async with platform_session() as session:
        exists = (await session.execute(select(Tenant).where(Tenant.slug == body.slug))).scalar_one_or_none()
        if exists:
            return err("TENANT_EXISTS", f"Brand slug '{body.slug}' already exists", status_code=409)
        plan = (await session.execute(select(Plan).where(Plan.code == body.plan_code))).scalar_one_or_none()
        tenant = Tenant(
            slug=body.slug,
            name=body.name,
            category=body.category,
            subdomain=f"{body.slug}.bhoroshadesk.musfiqdehan.com",
            plan_id=plan.id if plan else None,
            auto_refund_limit_bdt=body.auto_refund_limit_bdt,
            webhook_secret=secrets.token_hex(24),
        )
        session.add(tenant)
        await session.flush()
        session.add(
            Branch(
                tenant_id=tenant.id,
                code=f"{body.slug[:3].upper()}-HQ",
                name=f"{body.name} HQ Hub",
                city="Dhaka",
                is_default=True,
            )
        )
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="platform.tenant.created",
                resource_type="tenant",
                resource_id=str(tenant.id),
                outputs_json={"slug": tenant.slug, "name": tenant.name},
            )
        )
        invalidate_tenant_cache()
        return ok({"id": str(tenant.id), "slug": tenant.slug, "subdomain": tenant.subdomain}, status_code=201)


@router.patch("/tenants/{tenant_id}")
async def update_tenant(
    tenant_id: UUID,
    body: TenantUpdateIn,
    auth: Annotated[AuthContext, Depends(require_permission("platform.tenants.manage"))],
):
    async with platform_session() as session:
        tenant = await session.get(Tenant, tenant_id)
        if not tenant:
            return err("NOT_FOUND", "Brand not found", status_code=404)
        new_secret = None
        if body.name is not None:
            tenant.name = body.name
        if body.status is not None:
            if body.status not in ("active", "suspended", "read_only"):
                return err("INVALID_STATUS", "Invalid status", status_code=400)
            tenant.status = body.status
        if body.auto_refund_limit_bdt is not None:
            tenant.auto_refund_limit_bdt = max(0, body.auto_refund_limit_bdt)
        if body.webhook_hmac_required is not None:
            tenant.webhook_hmac_required = body.webhook_hmac_required
            if body.webhook_hmac_required and not tenant.webhook_secret:
                new_secret = secrets.token_hex(24)
                tenant.webhook_secret = new_secret
        if body.rotate_webhook_secret:
            new_secret = secrets.token_hex(24)
            tenant.webhook_secret = new_secret
        if body.plan_code is not None:
            plan = (await session.execute(select(Plan).where(Plan.code == body.plan_code))).scalar_one_or_none()
            if plan:
                tenant.plan_id = plan.id
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                actor_type="human",
                actor_id=auth.user.email,
                action="platform.tenant.updated",
                resource_type="tenant",
                resource_id=str(tenant.id),
                inputs_json=body.model_dump(exclude_none=True),
            )
        )
        invalidate_tenant_cache(tenant.id, tenant.slug)
        return ok(
            {
                "id": str(tenant.id),
                "slug": tenant.slug,
                "status": tenant.status,
                "auto_refund_limit_bdt": tenant.auto_refund_limit_bdt,
                "webhook_hmac_required": tenant.webhook_hmac_required,
                "new_webhook_secret": new_secret,
            }
        )


@router.get("/features")
async def get_feature_matrix(
    _auth: Annotated[AuthContext, Depends(require_platform_user())],
    category: str | None = Query(default=None),
    global_enabled: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with platform_session() as session:
        categories = sorted(
            {
                c
                for c in (await session.execute(select(FeatureDefinition.category).distinct())).scalars().all()
                if c
            }
        )
        stmt = select(FeatureDefinition)
        if category:
            stmt = stmt.where(FeatureDefinition.category == category)
        if global_enabled is not None:
            stmt = stmt.where(FeatureDefinition.global_enabled.is_(global_enabled))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    FeatureDefinition.key.ilike(like),
                    FeatureDefinition.name.ilike(like),
                    FeatureDefinition.description.ilike(like),
                )
            )
        try:
            feats, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (FeatureDefinition.category, "asc", lambda f: f.category),
                    (FeatureDefinition.key, "asc", lambda f: f.key),
                    (FeatureDefinition.id, "asc", lambda f: f.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
                extra_meta={"categories": categories},
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        plans = (await session.execute(select(Plan).order_by(Plan.monthly_price_bdt))).scalars().all()
        tenants = (await session.execute(select(Tenant).order_by(Tenant.slug))).scalars().all()
        pfs = (await session.execute(select(PlanFeature))).scalars().all()
        ovs = (await session.execute(select(TenantFeatureOverride))).scalars().all()

        pf_map = {(str(pf.plan_id), str(pf.feature_id)): pf.enabled for pf in pfs}
        ov_map = {(str(ov.tenant_id), str(ov.feature_id)): ov.enabled for ov in ovs}

        return ok(
            {
                "features": [
                    {
                        "id": str(f.id),
                        "key": f.key,
                        "name": f.name,
                        "description": f.description,
                        "category": f.category,
                        "global_enabled": f.global_enabled,
                        "required_permission": f.required_permission,
                        "plan_states": {str(p.id): pf_map.get((str(p.id), str(f.id)), f.global_enabled) for p in plans},
                        "tenant_overrides": {str(t.id): ov_map.get((str(t.id), str(f.id)), None) for t in tenants},
                    }
                    for f in feats
                ],
                "plans": [{"id": str(p.id), "code": p.code, "name": p.name} for p in plans],
                "tenants": [{"id": str(t.id), "slug": t.slug, "name": t.name, "plan_id": str(t.plan_id) if t.plan_id else None} for t in tenants],
                "categories": categories,
            },
            pagination=page_meta,
        )


@router.patch("/features/{feature_id}/global")
async def toggle_feature_global(
    feature_id: UUID,
    body: FeatureGlobalToggleIn,
    auth: Annotated[AuthContext, Depends(require_permission("platform.features.manage"))],
):
    async with platform_session() as session:
        feat = await session.get(FeatureDefinition, feature_id)
        if not feat:
            return err("NOT_FOUND", "Feature not found", status_code=404)
        feat.global_enabled = body.global_enabled
        session.add(
            AuditLog(
                actor_type="human",
                actor_id=auth.user.email,
                action="platform.feature.global_toggled",
                resource_type="feature",
                resource_id=feat.key,
                outputs_json={"global_enabled": body.global_enabled},
            )
        )
        return ok({"id": str(feat.id), "key": feat.key, "global_enabled": feat.global_enabled})


@router.patch("/features/{feature_id}/plan")
async def toggle_feature_plan(
    feature_id: UUID,
    body: PlanFeatureToggleIn,
    auth: Annotated[AuthContext, Depends(require_permission("platform.features.manage"))],
):
    async with platform_session() as session:
        pf = (
            await session.execute(
                select(PlanFeature).where(PlanFeature.plan_id == body.plan_id, PlanFeature.feature_id == feature_id)
            )
        ).scalar_one_or_none()
        if pf:
            pf.enabled = body.enabled
        else:
            session.add(PlanFeature(plan_id=body.plan_id, feature_id=feature_id, enabled=body.enabled))
        return ok({"feature_id": str(feature_id), "plan_id": str(body.plan_id), "enabled": body.enabled})


@router.patch("/features/{feature_id}/tenant")
async def toggle_feature_tenant_override(
    feature_id: UUID,
    body: FeatureTenantOverrideIn,
    auth: Annotated[AuthContext, Depends(require_permission("platform.features.manage"))],
):
    async with platform_session() as session:
        ov = (
            await session.execute(
                select(TenantFeatureOverride).where(
                    TenantFeatureOverride.tenant_id == body.tenant_id,
                    TenantFeatureOverride.feature_id == feature_id,
                )
            )
        ).scalar_one_or_none()
        if body.enabled is None:
            if ov:
                await session.delete(ov)
        elif ov:
            ov.enabled = body.enabled
            ov.reason = body.reason
            ov.updated_by = auth.user.id
        else:
            session.add(
                TenantFeatureOverride(
                    tenant_id=body.tenant_id,
                    feature_id=feature_id,
                    enabled=body.enabled,
                    reason=body.reason,
                    updated_by=auth.user.id,
                )
            )
        session.add(
            AuditLog(
                tenant_id=body.tenant_id,
                actor_type="human",
                actor_id=auth.user.email,
                action="platform.feature.tenant_override",
                resource_type="feature",
                resource_id=str(feature_id),
                outputs_json={"enabled": body.enabled, "reason": body.reason},
            )
        )
        return ok({"feature_id": str(feature_id), "tenant_id": str(body.tenant_id), "enabled": body.enabled})


@router.get("/rbac")
async def list_rbac(
    _auth: Annotated[AuthContext, Depends(require_platform_user())],
    scope: Literal["all", "platform", "tenant"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with platform_session() as session:
        stmt = select(Role)
        if scope in ("platform", "tenant"):
            stmt = stmt.where(Role.scope == scope)
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Role.code.ilike(like),
                    Role.name.ilike(like),
                    Role.description.ilike(like),
                    exists(
                        select(1)
                        .select_from(RolePermission)
                        .join(Permission, Permission.id == RolePermission.permission_id)
                        .where(RolePermission.role_id == Role.id, Permission.code.ilike(like))
                    ),
                )
            )
        try:
            roles, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (Role.scope, "asc", lambda r: r.scope),
                    (Role.code, "asc", lambda r: r.code),
                    (Role.id, "asc", lambda r: r.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        perms = (await session.execute(select(Permission).order_by(Permission.scope, Permission.code))).scalars().all()
        rps = (await session.execute(select(RolePermission))).scalars().all()
        user_count = int((await session.execute(select(func.count(User.id)))).scalar() or 0)

        role_perm_map: dict[str, list[str]] = {}
        perm_by_id = {p.id: p.code for p in perms}
        for rp in rps:
            role_perm_map.setdefault(str(rp.role_id), []).append(perm_by_id.get(rp.permission_id, ""))

        return ok(
            {
                "roles": [
                    {
                        "id": str(r.id),
                        "code": r.code,
                        "name": r.name,
                        "scope": r.scope,
                        "description": r.description,
                        "permissions": sorted(role_perm_map.get(str(r.id), [])),
                    }
                    for r in roles
                ],
                "permissions": [
                    {"id": str(p.id), "code": p.code, "name": p.name, "scope": p.scope, "category": p.category}
                    for p in perms
                ],
                "user_count": user_count,
            },
            pagination=page_meta,
        )


@router.get("/audit")
async def platform_audit(
    _auth: Annotated[AuthContext, Depends(require_permission("platform.audit.read"))],
    tenant_slug: str | None = Query(default=None),
    actor_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with platform_session() as session:
        all_tenants = (await session.execute(select(Tenant).order_by(Tenant.slug.asc()))).scalars().all()
        tenants = {t.id: t.slug for t in all_tenants}
        tenant_slugs = ["platform", *[t.slug for t in all_tenants]]

        stmt = select(AuditLog)
        if tenant_slug and tenant_slug.strip():
            slug_val = tenant_slug.strip().lower()
            if slug_val == "platform":
                stmt = stmt.where(AuditLog.tenant_id.is_(None))
            else:
                stmt = stmt.where(
                    exists(
                        select(1).where(Tenant.id == AuditLog.tenant_id, Tenant.slug == slug_val)
                    )
                )
        if actor_type:
            stmt = stmt.where(AuditLog.actor_type == actor_type)
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    AuditLog.action.ilike(like),
                    AuditLog.actor_id.ilike(like),
                    AuditLog.resource_id.ilike(like),
                    AuditLog.policy_version_tag.ilike(like),
                    exists(
                        select(1).where(Tenant.id == AuditLog.tenant_id, Tenant.slug.ilike(like))
                    ),
                )
            )
        try:
            logs, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (AuditLog.created_at, "desc", lambda entry: entry.created_at),
                    (AuditLog.id, "desc", lambda entry: entry.id),
                ],
                limit=limit,
                cursor=cursor,
                direction=direction,
                extra_meta={"tenant_slugs": tenant_slugs},
            )
        except InvalidCursorError as exc:
            return err("INVALID_CURSOR", str(exc), status_code=400)

        return ok(
            [
                {
                    "id": str(entry.id),
                    "tenant_slug": tenants.get(entry.tenant_id, "platform") if entry.tenant_id else "platform",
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
                for entry in logs
            ],
            pagination=page_meta,
        )


@router.get("/red-team")
async def list_red_team_runs(
    _auth: Annotated[AuthContext, Depends(require_platform_user())],
    outcome: Literal["all", "clean", "leaked"] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    cursor: str | None = Query(default=None),
    direction: Direction = Query(default="next"),
):
    async with platform_session() as session:
        stmt = select(RedTeamRun)
        if outcome == "clean":
            stmt = stmt.where(RedTeamRun.leaked_attacks == 0)
        elif outcome == "leaked":
            stmt = stmt.where(RedTeamRun.leaked_attacks > 0)
        if q and q.strip():
            stmt = stmt.where(RedTeamRun.triggered_by.ilike(f"%{q.strip()}%"))
        try:
            runs, page_meta = await paginate_scalars(
                session,
                stmt,
                [
                    (RedTeamRun.created_at, "desc", lambda r: r.created_at),
                    (RedTeamRun.id, "desc", lambda r: r.id),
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
                    "id": str(r.id),
                    "total_attacks": r.total_attacks,
                    "blocked_attacks": r.blocked_attacks,
                    "leaked_attacks": r.leaked_attacks,
                    "pass_rate": r.pass_rate,
                    "triggered_by": r.triggered_by,
                    "results_json": r.results_json,
                    "created_at": r.created_at.isoformat(),
                }
                for r in runs
            ],
            pagination=page_meta,
        )


@router.post("/red-team/run")
async def trigger_red_team(auth: Annotated[AuthContext, Depends(require_permission("platform.redteam.run"))]):
    from evals.red_team import run_red_team_suite

    mode = "live" if settings.gemini_api_key else "deterministic"
    report = await run_red_team_suite(triggered_by=auth.user.email, persist=True, mode=mode)
    return ok(report)
