import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from app.api.deps import AuthContext, require_permission, require_platform_user
from app.core.config import settings
from app.core.database import platform_session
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
from app.services.features import resolve_tenant_features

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
async def platform_overview(_auth: Annotated[AuthContext, Depends(require_platform_user())]):
    async with platform_session() as session:
        tenants = (await session.execute(select(Tenant).order_by(Tenant.slug.asc()))).scalars().all()
        total_events = int((await session.execute(select(func.count(WebhookEvent.id)))).scalar() or 0)
        avg_cost = float((await session.execute(select(func.avg(WebhookEvent.cost_usd)))).scalar() or 0.0)
        avg_latency = int((await session.execute(select(func.avg(WebhookEvent.latency_ms)))).scalar() or 0)
        pending_approvals = int(
            (await session.execute(select(func.count(RefundRequest.id)).where(RefundRequest.status == "pending_approval"))).scalar() or 0
        )
        completed_refunds = int(
            (await session.execute(select(func.count(RefundRequest.id)).where(RefundRequest.status == "completed"))).scalar() or 0
        )
        open_alerts = int(
            (await session.execute(select(func.count(AlertEvent.id)).where(AlertEvent.acknowledged.is_(False)))).scalar() or 0
        )
        latest_rt = (
            await session.execute(select(RedTeamRun).order_by(desc(RedTeamRun.created_at)).limit(1))
        ).scalar_one_or_none()

        brand_rows = []
        for t in tenants:
            cnt = int((await session.execute(select(func.count(WebhookEvent.id)).where(WebhookEvent.tenant_id == t.id))).scalar() or 0)
            pend = int(
                (await session.execute(select(func.count(RefundRequest.id)).where(RefundRequest.tenant_id == t.id, RefundRequest.status == "pending_approval"))).scalar() or 0
            )
            br_cnt = int((await session.execute(select(func.count(Branch.id)).where(Branch.tenant_id == t.id))).scalar() or 0)
            avg_c = float((await session.execute(select(func.avg(WebhookEvent.cost_usd)).where(WebhookEvent.tenant_id == t.id))).scalar() or 0.0)
            brand_rows.append(
                {
                    "id": str(t.id),
                    "slug": t.slug,
                    "name": t.name,
                    "status": t.status,
                    "subdomain": t.subdomain,
                    "messages": cnt,
                    "pending_approvals": pend,
                    "branches": br_cnt,
                    "avg_cost_usd": round(avg_c, 6),
                    "auto_refund_limit_bdt": t.auto_refund_limit_bdt,
                    "webhook_hmac_required": t.webhook_hmac_required,
                }
            )

        return ok(
            {
                "totals": {
                    "brands": len(tenants),
                    "messages": total_events,
                    "avg_cost_usd": round(avg_cost, 6),
                    "cost_budget_usd": settings.max_avg_cost_usd,
                    "avg_latency_ms": avg_latency,
                    "pending_approvals": pending_approvals,
                    "completed_refunds": completed_refunds,
                    "open_alerts": open_alerts,
                    "red_team_pass_rate": latest_rt.pass_rate if latest_rt else None,
                },
                "brands": brand_rows,
            }
        )


@router.get("/tenants")
async def list_tenants(_auth: Annotated[AuthContext, Depends(require_platform_user())]):
    async with platform_session() as session:
        plans = {p.id: p.code for p in (await session.execute(select(Plan))).scalars().all()}
        tenants = (await session.execute(select(Tenant).order_by(Tenant.slug.asc()))).scalars().all()
        items = []
        for t in tenants:
            br_cnt = int((await session.execute(select(func.count(Branch.id)).where(Branch.tenant_id == t.id))).scalar() or 0)
            feats = await resolve_tenant_features(session, t)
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
                    "branch_count": br_cnt,
                    "enabled_features": [k for k, v in feats.items() if v["tenant_enabled"]],
                    "created_at": t.created_at.isoformat(),
                }
            )
        return ok(items)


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
async def get_feature_matrix(_auth: Annotated[AuthContext, Depends(require_platform_user())]):
    async with platform_session() as session:
        feats = (await session.execute(select(FeatureDefinition).order_by(FeatureDefinition.category, FeatureDefinition.key))).scalars().all()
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
            }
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
async def list_rbac(_auth: Annotated[AuthContext, Depends(require_platform_user())]):
    async with platform_session() as session:
        roles = (await session.execute(select(Role).order_by(Role.scope, Role.code))).scalars().all()
        perms = (await session.execute(select(Permission).order_by(Permission.scope, Permission.code))).scalars().all()
        rps = (await session.execute(select(RolePermission))).scalars().all()
        users = (await session.execute(select(User).order_by(User.email))).scalars().all()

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
                "user_count": len(users),
            }
        )


@router.get("/audit")
async def platform_audit(
    _auth: Annotated[AuthContext, Depends(require_permission("platform.audit.read"))],
    limit: int = 100,
):
    async with platform_session() as session:
        tenants = {t.id: t.slug for t in (await session.execute(select(Tenant))).scalars().all()}
        logs = (
            await session.execute(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(min(limit, 250)))
        ).scalars().all()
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
            ]
        )


@router.get("/red-team")
async def list_red_team_runs(_auth: Annotated[AuthContext, Depends(require_platform_user())]):
    async with platform_session() as session:
        runs = (await session.execute(select(RedTeamRun).order_by(desc(RedTeamRun.created_at)).limit(20))).scalars().all()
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
            ]
        )


@router.post("/red-team/run")
async def trigger_red_team(auth: Annotated[AuthContext, Depends(require_permission("platform.redteam.run"))]):
    from evals.red_team import run_red_team_suite

    report = await run_red_team_suite(triggered_by=auth.user.email, persist=True)
    return ok(report)
