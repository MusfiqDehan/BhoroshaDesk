"""Initial schema with PostgreSQL Row-Level Security (RLS) enforcement.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-23
"""
from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_RLS_TABLES = [
    "branches",
    "tenant_feature_overrides",
    "orders",
    "brand_policies",
    "conversations",
    "webhook_events",
    "refund_requests",
    "refund_jobs",
    "media_assets",
]

# audit_logs and alert_events allow nullable tenant_id for platform-level entries
NULLABLE_TENANT_RLS_TABLES = [
    "audit_logs",
    "alert_events",
]


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    # Ensure non-superuser app role exists and has DML grants (idempotent)
    bind.execute(
        text(
            """
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'bhorosha_app') THEN
                CREATE ROLE bhorosha_app LOGIN PASSWORD 'bhorosha_app_dev_password'
                  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
              END IF;
            END
            $$;
            """
        )
    )
    bind.execute(text("GRANT USAGE ON SCHEMA public TO bhorosha_app;"))
    bind.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO bhorosha_app;"))
    bind.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO bhorosha_app;"))

    # Strict RLS on every tenant-scoped table
    for tbl in TENANT_RLS_TABLES:
        bind.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
        bind.execute(text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;"))
        bind.execute(text(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl};"))
        bind.execute(
            text(
                f"""
                CREATE POLICY {tbl}_tenant_isolation ON {tbl}
                USING (
                    current_setting('app.is_platform_admin', true) = 'true'
                    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                )
                WITH CHECK (
                    current_setting('app.is_platform_admin', true) = 'true'
                    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                );
                """
            )
        )

    for tbl in NULLABLE_TENANT_RLS_TABLES:
        bind.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
        bind.execute(text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;"))
        bind.execute(text(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl};"))
        bind.execute(
            text(
                f"""
                CREATE POLICY {tbl}_tenant_isolation ON {tbl}
                USING (
                    current_setting('app.is_platform_admin', true) = 'true'
                    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                )
                WITH CHECK (
                    current_setting('app.is_platform_admin', true) = 'true'
                    OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                );
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    for tbl in TENANT_RLS_TABLES + NULLABLE_TENANT_RLS_TABLES:
        bind.execute(text(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl};"))
    Base.metadata.drop_all(bind=bind)
