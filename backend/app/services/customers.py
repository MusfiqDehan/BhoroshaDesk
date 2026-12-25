"""Race-safe Customer identity lookup/creation scoped strictly by (tenant_id, phone_e164)."""
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer


async def get_or_create_customer(
    session: AsyncSession,
    tenant_id: UUID,
    phone_e164: str,
    display_name: str = "",
) -> Customer:
    stmt = (
        pg_insert(Customer)
        .values(
            id=uuid4(),
            tenant_id=tenant_id,
            phone_e164=phone_e164,
            display_name=display_name,
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "phone_e164"])
    )
    await session.execute(stmt)
    row = (
        await session.execute(
            select(Customer).where(
                Customer.tenant_id == tenant_id,
                Customer.phone_e164 == phone_e164,
            )
        )
    ).scalar_one()
    return row
