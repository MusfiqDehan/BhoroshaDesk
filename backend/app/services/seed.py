"""Idempotent seed script for BhoroshaDesk.

Seeds:
  - 3 SaaS Plans (Starter Brand, Retail Group, Enterprise)
  - 8 controllable Feature Definitions + Plan mappings
  - Full Platform & Tenant RBAC Permissions & Roles
  - 3 Brands (Tenants): aurora, bytekart, greenleaf + branches
  - Demo Users (Platform Admin, Aurora Admin, ByteKart Approver, GreenLeaf Agent)
  - Versioned Brand Policies (Aurora v1 2026-03-01 & v2 2026-11-15, ByteKart v1, GreenLeaf v1)
  - Cleaned orders.csv via `ingest_orders_to_db` (idempotent) + report
"""
import asyncio
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.core.database import MigratorSessionLocal
from app.core.security import hash_password, short_hash
from app.models import (
    Branch,
    BrandPolicy,
    FeatureDefinition,
    Permission,
    Plan,
    PlanFeature,
    Role,
    RolePermission,
    Tenant,
    User,
    UserRole,
)
from app.services.ingestion import ingest_orders_to_db

PERMISSIONS = [
    # Platform scope
    ("platform.tenants.manage", "Manage brands (tenants)", "platform", "tenancy"),
    ("platform.features.manage", "Manage 4-layer feature flags", "platform", "features"),
    ("platform.rbac.manage", "Manage platform & tenant roles", "platform", "rbac"),
    ("platform.audit.read", "Read cross-brand audit logs", "platform", "audit"),
    ("platform.redteam.run", "Run automated red-team suite", "platform", "safety"),
    # Tenant scope
    ("orders.read", "View orders & quality report", "tenant", "orders"),
    ("orders.resolve", "Resolve quarantined orders", "tenant", "orders"),
    ("refunds.read", "View refund requests", "tenant", "refunds"),
    ("refunds.approve", "Approve/reject refunds > BDT 2,000", "tenant", "refunds"),
    ("policies.read", "View brand policies", "tenant", "policies"),
    ("policies.write", "Publish new policy versions", "tenant", "policies"),
    ("branches.manage", "Manage physical branches", "tenant", "branches"),
    ("team.manage", "Manage tenant staff & roles", "tenant", "team"),
    ("simulator.use", "Use customer simulator", "tenant", "simulator"),
    ("analytics.read", "View metrics & alerts dashboard", "tenant", "analytics"),
    ("audit.read", "View brand audit trail", "tenant", "audit"),
    ("conversations.read", "View conversations & handover queue", "tenant", "conversations"),
]

FEATURES = [
    ("auto_refunds", "Auto Refunds (≤ Limit)", "Automatically queue valid refunds under the brand BDT limit.", "refunds", True, "refunds.read"),
    ("voice_stt", "Voice Note STT (Bangla/Banglish)", "Transcribe incoming Bangla/English/Banglish voice notes via gemini-transcribe-1.", "ai", True, "simulator.use"),
    ("vision_damage_check", "Vision Damage Verification", "Inspect uploaded damage photos with Gemini multimodal before human approval.", "ai", True, "refunds.read"),
    ("deepseek_fallback", "DeepSeek Fallback Tier", "Automatically fall back to DeepSeek when Gemini times out or rate-limits.", "ai", True, None),
    ("policy_versioning", "Dynamic Policy Versioning", "Publish effective-dated policies without redeployment.", "policies", True, "policies.write"),
    ("multi_branch", "Multi-Branch Operations", "Manage multiple physical branches/hubs per brand.", "operations", True, "branches.manage"),
    ("metrics_alerts", "Metrics & Alerts Dashboard", "Per-brand cost, latency, failure and approval SLA alerting.", "observability", True, "analytics.read"),
    ("red_team_runner", "Automated Red-Team Suite", "Generate and execute prompt-injection and data-leak attack runs.", "safety", True, "platform.redteam.run"),
]

ROLE_DEFS = [
    ("platform_admin", "Platform Admin", "platform", "Full control across retail group brands, feature flags, RBAC, and audit.", [p[0] for p in PERMISSIONS]),
    ("platform_ops", "Platform Safety Ops", "platform", "Cross-brand audit, red-team, and monitoring access.", ["platform.audit.read", "platform.redteam.run", "analytics.read", "audit.read"]),
    ("tenant_admin", "Brand Admin", "tenant", "Full control inside assigned brand and its branches.", [p[0] for p in PERMISSIONS if p[2] == "tenant"]),
    ("refund_approver", "Refund Approver", "tenant", "Reviews evidence photos and approves/rejects refunds > BDT 2,000.", ["orders.read", "refunds.read", "refunds.approve", "policies.read", "analytics.read", "audit.read", "conversations.read", "simulator.use"]),
    ("support_agent", "Support Agent", "tenant", "Handles escalated conversations, lookups, and simulator testing.", ["orders.read", "refunds.read", "policies.read", "conversations.read", "simulator.use"]),
]

TENANTS = [
    {
        "slug": "aurora",
        "name": "Aurora Fashion",
        "category": "fashion",
        "subdomain": "aurora.bhoroshadesk.musfiqdehan.com",
        "auto_refund_limit_bdt": 2000,
        "branding_json": {"accent": "#166534", "tagline": "Contemporary Dhaka fashion & handloom sarees"},
        "branches": [
            ("AUR-DHK", "Gulshan Flagship", "Dhaka", "Road 71, Gulshan 2, Dhaka", True),
            ("AUR-CTG", "Nasirabad Studio", "Chattogram", "East Nasirabad, Chattogram", False),
        ],
    },
    {
        "slug": "bytekart",
        "name": "ByteKart Electronics",
        "category": "electronics",
        "subdomain": "bytekart.bhoroshadesk.musfiqdehan.com",
        "auto_refund_limit_bdt": 2000,
        "branding_json": {"accent": "#166534", "tagline": "Consumer electronics & accessories"},
        "branches": [
            ("BYT-DHK", "Banani Dispatch Hub", "Dhaka", "Road 11, Banani, Dhaka", True),
            ("BYT-SYL", "Zindabazar Service Point", "Sylhet", "Zindabazar, Sylhet", False),
        ],
    },
    {
        "slug": "greenleaf",
        "name": "GreenLeaf Grocery",
        "category": "grocery",
        "subdomain": "greenleaf.bhoroshadesk.musfiqdehan.com",
        "auto_refund_limit_bdt": 2000,
        "branding_json": {"accent": "#166534", "tagline": "Fresh pantry & organic groceries"},
        "branches": [
            ("GRN-DHK", "Mirpur Dark Store", "Dhaka", "Mirpur 10, Dhaka", True),
            ("GRN-DMD", "Dhanmondi Express Hub", "Dhaka", "Satmasjid Road, Dhanmondi", False),
        ],
    },
]

DEMO_USERS = [
    ("admin@bhoroshadesk.com", "Nadia Rahman", "Bhorosha@2026!", True, None, "platform_admin"),
    ("aurora@bhoroshadesk.com", "Farhana Karim", "Aurora@2026!", False, "aurora", "tenant_admin"),
    ("bytekart@bhoroshadesk.com", "Tariqul Islam", "ByteKart@2026!", False, "bytekart", "refund_approver"),
    ("greenleaf@bhoroshadesk.com", "Sadia Ahmed", "GreenLeaf@2026!", False, "greenleaf", "support_agent"),
]


async def seed_all() -> None:
    seed_dir = Path(settings.seed_dir)
    policies_dir = seed_dir / "policies"

    async with MigratorSessionLocal() as session:
        async with session.begin():
            # 1. Plans
            plan_specs = [
                ("starter", "Starter Brand", "For a single retail brand launching safe Bangla/English support.", 4900, 45, 2, 10000),
                ("group", "Retail Group", "Multi-brand RLS isolation, branches, vision & voice verification.", 19900, 179, 25, 100000),
                ("enterprise", "Enterprise", "Dedicated SLAs, custom policies, SSO, and 1M+ messages/month.", 49900, 449, 200, 1000000),
            ]
            plans: dict[str, Plan] = {}
            for code, name, desc, bdt, usd, max_b, max_m in plan_specs:
                p = (await session.execute(select(Plan).where(Plan.code == code))).scalar_one_or_none()
                if not p:
                    p = Plan(code=code, name=name, description=desc, monthly_price_bdt=bdt, monthly_price_usd=usd, max_branches=max_b, max_monthly_messages=max_m)
                    session.add(p)
                    await session.flush()
                plans[code] = p

            # 2. Features + Plan features
            features: dict[str, FeatureDefinition] = {}
            for key, name, desc, cat, global_on, req_perm in FEATURES:
                f = (await session.execute(select(FeatureDefinition).where(FeatureDefinition.key == key))).scalar_one_or_none()
                if not f:
                    f = FeatureDefinition(key=key, name=name, description=desc, category=cat, global_enabled=global_on, required_permission=req_perm)
                    session.add(f)
                    await session.flush()
                features[key] = f

            for code, p in plans.items():
                for key, f in features.items():
                    exists = (
                        await session.execute(
                            select(PlanFeature).where(PlanFeature.plan_id == p.id, PlanFeature.feature_id == f.id)
                        )
                    ).scalar_one_or_none()
                    if not exists:
                        enabled = True
                        if code == "starter" and key in ("vision_damage_check", "voice_stt", "red_team_runner"):
                            enabled = False
                        session.add(PlanFeature(plan_id=p.id, feature_id=f.id, enabled=enabled))

            # 3. Permissions & Roles
            perms: dict[str, Permission] = {}
            for code, name, scope, cat in PERMISSIONS:
                pm = (await session.execute(select(Permission).where(Permission.code == code))).scalar_one_or_none()
                if not pm:
                    pm = Permission(code=code, name=name, scope=scope, category=cat)
                    session.add(pm)
                    await session.flush()
                perms[code] = pm

            roles: dict[str, Role] = {}
            for code, name, scope, desc, perm_codes in ROLE_DEFS:
                r = (await session.execute(select(Role).where(Role.code == code, Role.scope == scope))).scalar_one_or_none()
                if not r:
                    r = Role(code=code, name=name, scope=scope, description=desc)
                    session.add(r)
                    await session.flush()
                roles[code] = r
                for pc in perm_codes:
                    pm = perms[pc]
                    rp = (
                        await session.execute(
                            select(RolePermission).where(RolePermission.role_id == r.id, RolePermission.permission_id == pm.id)
                        )
                    ).scalar_one_or_none()
                    if not rp:
                        session.add(RolePermission(role_id=r.id, permission_id=pm.id))

            # 4. Tenants (Brands) & Branches
            tenants: dict[str, Tenant] = {}
            for tspec in TENANTS:
                t = (await session.execute(select(Tenant).where(Tenant.slug == tspec["slug"]))).scalar_one_or_none()
                if not t:
                    t = Tenant(
                        slug=tspec["slug"],
                        name=tspec["name"],
                        category=tspec["category"],
                        subdomain=tspec["subdomain"],
                        plan_id=plans["group"].id,
                        auto_refund_limit_bdt=tspec["auto_refund_limit_bdt"],
                        branding_json=tspec["branding_json"],
                    )
                    session.add(t)
                    await session.flush()
                tenants[tspec["slug"]] = t

                for code, name, city, addr, is_def in tspec["branches"]:
                    br = (
                        await session.execute(
                            select(Branch).where(Branch.tenant_id == t.id, Branch.code == code)
                        )
                    ).scalar_one_or_none()
                    if not br:
                        session.add(
                            Branch(
                                tenant_id=t.id,
                                code=code,
                                name=name,
                                city=city,
                                address=addr,
                                is_default=is_def,
                            )
                        )

            await session.flush()

            # 5. Demo Users
            for email, full_name, pwd, is_plat, t_slug, role_code in DEMO_USERS:
                u = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
                if not u:
                    u = User(
                        email=email,
                        full_name=full_name,
                        password_hash=hash_password(pwd),
                        is_platform_user=is_plat,
                        tenant_id=tenants[t_slug].id if t_slug else None,
                    )
                    session.add(u)
                    await session.flush()
                r = roles[role_code]
                ur = (
                    await session.execute(
                        select(UserRole).where(UserRole.user_id == u.id, UserRole.role_id == r.id)
                    )
                ).scalar_one_or_none()
                if not ur:
                    session.add(UserRole(user_id=u.id, role_id=r.id))

            # 6. Versioned Policies
            aurora_md = (policies_dir / "aurora.md").read_text(encoding="utf-8")
            aurora_v1_md = aurora_md.split("## Notice")[0].strip()
            bytekart_md = (policies_dir / "bytekart.md").read_text(encoding="utf-8")
            greenleaf_md = (policies_dir / "greenleaf.md").read_text(encoding="utf-8")

            policy_seeds = [
                (
                    "aurora", 1, "aurora-v1", "Aurora Base Policy (2026-03-01)", aurora_v1_md,
                    {"return_window_regular_days": 7, "return_window_sale_days": 7, "legacy_days": 7, "photo_required_for_damage": True, "refund_eta_days": "5-7"},
                    datetime(2026, 3, 1, 0, 0, tzinfo=UTC),
                ),
                (
                    "aurora", 2, "aurora-v2", "Aurora Updated Return Notice (2026-11-15)", aurora_md,
                    {"return_window_regular_days": 10, "return_window_sale_days": 3, "sarees_are_sale_in_december": True, "photo_required_for_damage": True, "refund_eta_days": "5-7"},
                    datetime(2026, 11, 15, 0, 0, tzinfo=UTC),
                ),
                (
                    "bytekart", 1, "bytekart-v1", "ByteKart Customer Policy (2026-10-10)", bytekart_md,
                    {"cancel_before_shipped_only": True, "address_change_before_shipped_only": True, "forbid_warranty_duration": True, "return_window_days": 7, "sealed_box_only": True},
                    datetime(2026, 10, 10, 0, 0, tzinfo=UTC),
                ),
                (
                    "greenleaf", 1, "greenleaf-v1", "GreenLeaf Grocery Policy (2026-09-01)", greenleaf_md,
                    {"food_non_returnable": True, "damaged_report_hours": 24, "cod_cancel_before_delivery": True, "delivery_dhaka_days": "2-3", "delivery_outside_days": "4-6"},
                    datetime(2026, 9, 1, 0, 0, tzinfo=UTC),
                ),
            ]
            for slug, ver, vtag, title, md, rules, eff in policy_seeds:
                t = tenants[slug]
                exists = (
                    await session.execute(
                        select(BrandPolicy).where(BrandPolicy.tenant_id == t.id, BrandPolicy.version == ver)
                    )
                ).scalar_one_or_none()
                if not exists:
                    session.add(
                        BrandPolicy(
                            tenant_id=t.id,
                            version=ver,
                            version_tag=vtag,
                            title=title,
                            content_md=md,
                            structured_rules=rules,
                            checksum=short_hash(md, 16),
                            effective_from=eff,
                        )
                    )

            await session.flush()

            # 7. Clean & load orders.csv
            csv_path = seed_dir / "orders.csv"
            report_path = Path("/deliverables/data-cleaning-report.md")
            if not report_path.parent.exists():
                report_path = Path(__file__).resolve().parents[3] / "deliverables" / "data-cleaning-report.md"
            if csv_path.exists():
                await ingest_orders_to_db(
                    session,
                    csv_path,
                    write_report_path=report_path,
                    skip_if_already_ingested=True,
                )

    print("BhoroshaDesk seed completed successfully.")


if __name__ == "__main__":
    asyncio.run(seed_all())
