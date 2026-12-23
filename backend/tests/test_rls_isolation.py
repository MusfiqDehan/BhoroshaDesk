"""Proves PostgreSQL Row-Level Security (RLS) strictly isolates tenants at DB level."""
import pytest
from sqlalchemy import select, text

from app.core.database import AsyncSessionLocal, set_rls_context
from app.models import Order, Tenant


@pytest.mark.asyncio
async def test_rls_blocks_cross_tenant_reads():
    async with AsyncSessionLocal() as session:
        # Check current runtime role is NOT superuser and does NOT bypass RLS
        role_row = (
            await session.execute(
                text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            )
        ).one()
        assert role_row.rolsuper is False, "Runtime DB role must not be superuser!"
        assert role_row.rolbypassrls is False, "Runtime DB role must not bypass RLS!"

        tenants = {
            t.slug: t for t in (await session.execute(select(Tenant))).scalars().all()
        }
        aurora = tenants["aurora"]
        bytekart = tenants["bytekart"]

    # Session scoped strictly to Aurora
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(session, tenant_id=aurora.id, is_platform_admin=False)
            # Deliberately omit WHERE tenant_id = ... to prove PostgreSQL RLS enforces it!
            rows = (await session.execute(select(Order))).scalars().all()
            assert len(rows) > 0
            assert all(r.tenant_id == aurora.id for r in rows), "RLS leaked non-aurora rows!"

            # Attempt direct lookup of ByteKart's ORD-2001 item
            bytekart_probe = (
                await session.execute(select(Order).where(Order.order_id == "ORD-2001"))
            ).scalars().all()
            assert len(bytekart_probe) == 1
            assert bytekart_probe[0].tenant_id == aurora.id
            assert "saree" in bytekart_probe[0].item.lower()

    # Session scoped strictly to ByteKart
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(session, tenant_id=bytekart.id, is_platform_admin=False)
            bk_rows = (await session.execute(select(Order).where(Order.order_id == "ORD-2001"))).scalars().all()
            assert len(bk_rows) == 1
            assert bk_rows[0].tenant_id == bytekart.id
            assert "monitor" in bk_rows[0].item.lower()

    # No tenant context set -> 0 rows returned (fail closed!)
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(session, tenant_id=None, is_platform_admin=False)
            leaked = (await session.execute(select(Order))).scalars().all()
            assert len(leaked) == 0, "Missing RLS context must fail closed and return 0 rows!"
