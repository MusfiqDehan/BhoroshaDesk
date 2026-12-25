"""Add refresh_tokens table and composite keyset pagination indexes.

Revision ID: 0003_refresh_pagination
Revises: 0002_customer_rls
Create Date: 2026-12-24
"""
from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0003_refresh_pagination"
down_revision: str | None = "0002_customer_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    # Separate statements required by asyncpg
    bind.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS refresh_tokens (
                id UUID PRIMARY KEY,
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                family_id UUID NOT NULL,
                token_hash VARCHAR(64) NOT NULL UNIQUE,
                user_agent VARCHAR(255) NOT NULL DEFAULT '',
                ip_address VARCHAR(64) NOT NULL DEFAULT '',
                expires_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ NULL,
                replaced_by_id UUID NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
    )
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_refresh_tokens_user_id ON refresh_tokens (user_id)"))
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_refresh_tokens_family_id ON refresh_tokens (family_id)"))
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_refresh_tokens_expires_at ON refresh_tokens (expires_at)"))
    bind.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON refresh_tokens TO bhorosha_app"))

    # Composite keyset-pagination indexes
    bind.execute(
        text("CREATE INDEX IF NOT EXISTS ix_orders_tenant_order_id_id ON orders (tenant_id, order_id ASC, id ASC)")
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_refund_requests_tenant_created_id "
            "ON refund_requests (tenant_id, created_at DESC, id DESC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_conversations_tenant_last_msg_id "
            "ON conversations (tenant_id, last_message_at DESC, id DESC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_audit_logs_tenant_created_id "
            "ON audit_logs (tenant_id, created_at DESC, id DESC)"
        )
    )
    bind.execute(
        text("CREATE INDEX IF NOT EXISTS ix_audit_logs_created_id ON audit_logs (created_at DESC, id DESC)")
    )
    bind.execute(
        text("CREATE INDEX IF NOT EXISTS ix_red_team_runs_created_id ON red_team_runs (created_at DESC, id DESC)")
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("DROP INDEX IF EXISTS ix_red_team_runs_created_id"))
    bind.execute(text("DROP INDEX IF EXISTS ix_audit_logs_created_id"))
    bind.execute(text("DROP INDEX IF EXISTS ix_audit_logs_tenant_created_id"))
    bind.execute(text("DROP INDEX IF EXISTS ix_conversations_tenant_last_msg_id"))
    bind.execute(text("DROP INDEX IF EXISTS ix_refund_requests_tenant_created_id"))
    bind.execute(text("DROP INDEX IF EXISTS ix_orders_tenant_order_id_id"))
    bind.execute(text("DROP INDEX IF EXISTS ix_refresh_tokens_expires_at"))
    bind.execute(text("DROP INDEX IF EXISTS ix_refresh_tokens_family_id"))
    bind.execute(text("DROP INDEX IF EXISTS ix_refresh_tokens_user_id"))
    bind.execute(text("DROP TABLE IF EXISTS refresh_tokens"))
