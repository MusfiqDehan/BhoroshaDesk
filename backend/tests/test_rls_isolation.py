"""Proves two-level PostgreSQL Row-Level Security (tenant_id + customer_id) at DB level."""
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.database import AsyncSessionLocal, set_rls_context
from app.models import Customer, Order, RefundRequest, Tenant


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

    # Session scoped to Aurora staff
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session, tenant_id=aurora.id, actor_scope="tenant_staff", is_platform_admin=False
            )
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

    # Session scoped to ByteKart staff
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session, tenant_id=bytekart.id, actor_scope="tenant_staff", is_platform_admin=False
            )
            bk_rows = (await session.execute(select(Order).where(Order.order_id == "ORD-2001"))).scalars().all()
            assert len(bk_rows) == 1
            assert bk_rows[0].tenant_id == bytekart.id
            assert "monitor" in bk_rows[0].item.lower()

    # No tenant context set -> 0 rows returned (fail closed!)
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(session, tenant_id=None, actor_scope="", is_platform_admin=False)
            leaked = (await session.execute(select(Order))).scalars().all()
            assert len(leaked) == 0, "Missing RLS context must fail closed and return 0 rows!"


@pytest.mark.asyncio
async def test_rls_two_level_tenant_and_customer_isolation():
    async with AsyncSessionLocal() as session:
        tenants = {t.slug: t for t in (await session.execute(select(Tenant))).scalars().all()}
        aurora = tenants["aurora"]

    # Resolve two different customers inside the SAME brand (Aurora)
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session, tenant_id=aurora.id, actor_scope="tenant_staff", is_platform_admin=False
            )
            c1 = (
                await session.execute(
                    select(Customer).where(Customer.tenant_id == aurora.id, Customer.phone_e164 == "+8801711000001")
                )
            ).scalar_one()
            c2 = (
                await session.execute(
                    select(Customer).where(Customer.tenant_id == aurora.id, Customer.phone_e164 == "+8801711000002")
                )
            ).scalar_one()
            c2_order = (
                await session.execute(
                    select(Order).where(Order.tenant_id == aurora.id, Order.customer_id == c2.id, Order.order_id == "ORD-2002")
                )
            ).scalar_one()
            # Staff sees both customers' orders inside Aurora
            staff_orders = (await session.execute(select(Order))).scalars().all()
            staff_cids = {o.customer_id for o in staff_orders}
            assert c1.id in staff_cids and c2.id in staff_cids

    # Customer 1 session: bare SELECT * FROM orders (NO WHERE clause!)
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session,
                tenant_id=aurora.id,
                customer_id=c1.id,
                actor_scope="customer",
                is_platform_admin=False,
            )
            c1_orders = (await session.execute(select(Order))).scalars().all()
            assert len(c1_orders) >= 1
            assert all(o.tenant_id == aurora.id and o.customer_id == c1.id for o in c1_orders), (
                "Two-level RLS leaked another customer's or brand's order!"
            )

            # Direct probe for Customer 2's ORD-2002 inside the SAME brand MUST return 0 rows!
            probe_c2 = (
                await session.execute(select(Order).where(Order.order_id == "ORD-2002"))
            ).scalars().all()
            assert len(probe_c2) == 0, "Customer 1 must NEVER see Customer 2's order ORD-2002!"

            # customers table itself only shows Customer 1
            visible_customers = (await session.execute(select(Customer))).scalars().all()
            assert [c.id for c in visible_customers] == [c1.id]

    # WITH CHECK enforcement: Customer 1 CANNOT insert a RefundRequest owned by Customer 2
    with pytest.raises(DBAPIError):
        async with AsyncSessionLocal() as session:
            async with session.begin():
                await set_rls_context(
                    session,
                    tenant_id=aurora.id,
                    customer_id=c1.id,
                    actor_scope="customer",
                    is_platform_admin=False,
                )
                session.add(
                    RefundRequest(
                        tenant_id=aurora.id,
                        customer_id=c2.id,
                        order_ref_id=c2_order.id,
                        order_id="ORD-2002",
                        phone_e164="+8801711000002",
                        amount_bdt=1450,
                        reason="spoofed_insert_test",
                        status="pending_approval",
                        idempotency_key=f"spoof-{uuid4().hex}",
                        requires_approval=True,
                        policy_version_tag="aurora-v2",
                    )
                )
                await session.flush()

    # Customer scope with missing customer_id MUST fail closed (0 rows)
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session,
                tenant_id=aurora.id,
                customer_id=None,
                actor_scope="customer",
                is_platform_admin=False,
            )
            assert (await session.execute(select(Order))).scalars().all() == []
            assert (await session.execute(select(Customer))).scalars().all() == []
