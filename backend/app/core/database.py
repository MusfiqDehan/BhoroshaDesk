from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

ActorScope = Literal["platform_admin", "tenant_staff", "customer", ""]


class Base(DeclarativeBase):
    pass


engine = create_async_engine(
    settings.database_url,
    pool_size=20,
    max_overflow=30,
    pool_pre_ping=True,
    future=True,
)

migrator_engine = create_async_engine(
    settings.migrator_database_url,
    pool_size=5,
    max_overflow=5,
    pool_pre_ping=True,
    future=True,
)

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
MigratorSessionLocal = async_sessionmaker(migrator_engine, expire_on_commit=False, class_=AsyncSession)


async def set_rls_context(
    session: AsyncSession,
    *,
    tenant_id: UUID | str | None = None,
    customer_id: UUID | str | None = None,
    actor_scope: ActorScope = "tenant_staff",
    is_platform_admin: bool = False,
) -> None:
    """Set transaction-local PostgreSQL two-level RLS context variables.

    MUST be called inside an active transaction. Using `set_config(..., true)`
    guarantees pooled connections never leak tenant or customer context across requests.

    Scopes:
      - `platform_admin`: full access across tenants & customers.
      - `tenant_staff`:   scoped to `tenant_id` (sees all customers in that brand).
      - `customer`:       scoped to BOTH `tenant_id` AND `customer_id`.
    """
    resolved_scope = "platform_admin" if is_platform_admin else actor_scope
    tid = str(tenant_id) if tenant_id else ""
    cid = str(customer_id) if customer_id else ""
    admin_flag = "true" if resolved_scope == "platform_admin" else "false"
    await session.execute(
        text(
            "SELECT "
            "set_config('app.tenant_id', :tid, true), "
            "set_config('app.customer_id', :cid, true), "
            "set_config('app.actor_scope', :scope, true), "
            "set_config('app.is_platform_admin', :adm, true)"
        ),
        {"tid": tid, "cid": cid, "scope": resolved_scope, "adm": admin_flag},
    )


@asynccontextmanager
async def tenant_session(tenant_id: UUID | str) -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session,
                tenant_id=tenant_id,
                actor_scope="tenant_staff",
                is_platform_admin=False,
            )
            yield session


@asynccontextmanager
async def customer_session(
    tenant_id: UUID | str, customer_id: UUID | str
) -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session,
                tenant_id=tenant_id,
                customer_id=customer_id,
                actor_scope="customer",
                is_platform_admin=False,
            )
            yield session


@asynccontextmanager
async def platform_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(
                session,
                tenant_id=None,
                customer_id=None,
                actor_scope="platform_admin",
                is_platform_admin=True,
            )
            yield session


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
