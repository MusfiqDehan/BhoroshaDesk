"""4-layer feature flag evaluator (Global -> Plan -> Tenant override -> Role RBAC)."""
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FeatureDefinition, PlanFeature, Tenant, TenantFeatureOverride


async def resolve_tenant_features(
    session: AsyncSession,
    tenant: Tenant,
    user_permissions: set[str] | None = None,
) -> dict[str, dict[str, Any]]:
    features = (await session.execute(select(FeatureDefinition))).scalars().all()
    plan_map: dict[UUID, bool] = {}
    if tenant.plan_id:
        pfs = (
            await session.execute(select(PlanFeature).where(PlanFeature.plan_id == tenant.plan_id))
        ).scalars().all()
        plan_map = {pf.feature_id: pf.enabled for pf in pfs}

    overrides = (
        await session.execute(
            select(TenantFeatureOverride).where(TenantFeatureOverride.tenant_id == tenant.id)
        )
    ).scalars().all()
    override_map = {ov.feature_id: ov.enabled for ov in overrides}

    resolved: dict[str, dict[str, Any]] = {}
    for feat in features:
        global_on = feat.global_enabled
        plan_on = plan_map.get(feat.id, global_on)
        override_val = override_map.get(feat.id, None)
        effective = global_on and (override_val if override_val is not None else plan_on)

        rbac_allowed = True
        if user_permissions is not None and feat.required_permission:
            rbac_allowed = ("*" in user_permissions) or (feat.required_permission in user_permissions)

        resolved[feat.key] = {
            "key": feat.key,
            "name": feat.name,
            "category": feat.category,
            "global_enabled": global_on,
            "plan_enabled": plan_on,
            "tenant_override": override_val,
            "enabled": bool(effective and rbac_allowed),
            "tenant_enabled": bool(effective),
            "rbac_allowed": rbac_allowed,
        }
    return resolved


async def is_feature_enabled(session: AsyncSession, tenant: Tenant, key: str) -> bool:
    feats = await resolve_tenant_features(session, tenant)
    entry = feats.get(key)
    return bool(entry["tenant_enabled"]) if entry else False
