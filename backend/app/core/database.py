from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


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
    is_platform_admin: bool = False,
) -> None:
    """Set transaction-local PostgreSQL RLS context variables.

    MUST be called inside an active transaction. Using SET LOCAL guarantees
    pooled connections never leak tenant context across requests.
    """
    tid = str(tenant_id) if tenant_id else ""
    admin_flag = "true" if is_platform_admin else "false"
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tid, true), set_config('app.is_platform_admin', :adm, true)"),
        {"tid": tid, "adm": admin_flag},
    )


@asynccontextmanager
async def tenant_session(tenant_id: UUID | str) -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(session, tenant_id=tenant_id, is_platform_admin=False)
            yield session


@asynccontextmanager
async def platform_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await set_rls_context(session, tenant_id=None, is_platform_admin=True)
            yield session


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
