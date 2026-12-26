"""Add performance indexes and partial idempotency_key uniqueness constraints.

Revision ID: 0004_perf_indexes_and_refunds
Revises: 0003_refresh_pagination
Create Date: 2026-12-26
"""
import os
from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0004_perf_indexes_and_refunds"
down_revision: str | None = "0003_refresh_pagination"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    # Sync bhorosha_app password with APP_DB_PASSWORD if configured in production
    app_db_pw = os.environ.get("APP_DB_PASSWORD", "").strip()
    if app_db_pw:
        escaped_pw = app_db_pw.replace("'", "''")
        bind.execute(text(f"ALTER ROLE bhorosha_app WITH PASSWORD '{escaped_pw}'"))

    # Replace full unique constraints on idempotency_key with partial unique indexes
    # so rejected / failed_manual_review orders can cleanly accept a subsequent refund request
    # while still guaranteeing at most one active refund / job per (tenant_id, order_id).
    bind.execute(
        text(
            """
            DO $$
            DECLARE cname text;
            BEGIN
              FOR cname IN
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'refund_requests'::regclass
                  AND contype = 'u'
                  AND pg_get_constraintdef(oid) LIKE '%idempotency_key%'
              LOOP
                EXECUTE format('ALTER TABLE refund_requests DROP CONSTRAINT IF EXISTS %I', cname);
              END LOOP;
            END
            $$;
            """
        )
    )
    bind.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_refund_idempotency_key "
            "ON refund_requests (idempotency_key) "
            "WHERE status NOT IN ('rejected', 'failed_manual_review')"
        )
    )
    bind.execute(
        text(
            """
            DO $$
            DECLARE cname text;
            BEGIN
              FOR cname IN
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'refund_jobs'::regclass
                  AND contype = 'u'
                  AND pg_get_constraintdef(oid) LIKE '%idempotency_key%'
              LOOP
                EXECUTE format('ALTER TABLE refund_jobs DROP CONSTRAINT IF EXISTS %I', cname);
              END LOOP;
            END
            $$;
            """
        )
    )
    bind.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_refund_job_idempotency_key "
            "ON refund_jobs (idempotency_key) "
            "WHERE state <> 'failed_manual_review'"
        )
    )

    # Hot-path composite & partial indexes eliminating sequential scans on dashboard/list/worker queries
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_webhook_events_tenant_created_desc "
            "ON webhook_events (tenant_id, created_at DESC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_webhook_events_conv_seq_created "
            "ON webhook_events (conversation_id, seq ASC, created_at ASC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_webhook_events_tenant_status "
            "ON webhook_events (tenant_id, status)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_refund_requests_tenant_status_created "
            "ON refund_requests (tenant_id, status, created_at DESC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_refund_jobs_pending_next_run "
            "ON refund_jobs (next_run_at ASC) WHERE state = 'pending'"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_refund_jobs_dispatching_lease "
            "ON refund_jobs (lease_until ASC) WHERE state = 'dispatching'"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_brand_policies_active_lookup "
            "ON brand_policies (tenant_id, effective_from DESC, version DESC) "
            "WHERE is_active = true"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_alert_events_tenant_created_desc "
            "ON alert_events (tenant_id, created_at DESC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_alert_events_unacked_tenant "
            "ON alert_events (tenant_id, created_at DESC) WHERE acknowledged = false"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_orders_tenant_quality_order_id "
            "ON orders (tenant_id, data_quality_status, order_id ASC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_orders_tenant_status_order_id "
            "ON orders (tenant_id, status, order_id ASC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_order_ingestion_runs_created_desc "
            "ON order_ingestion_runs (created_at DESC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_order_ingestion_issues_run_tenant_disp "
            "ON order_ingestion_issues (run_id, tenant_slug, disposition)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_branches_tenant_default_name_id "
            "ON branches (tenant_id, is_default DESC, name ASC, id ASC)"
        )
    )
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_users_tenant_name_id "
            "ON users (tenant_id, full_name ASC, id ASC)"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    for idx in [
        "ix_users_tenant_name_id",
        "ix_branches_tenant_default_name_id",
        "ix_order_ingestion_issues_run_tenant_disp",
        "ix_order_ingestion_runs_created_desc",
        "ix_orders_tenant_status_order_id",
        "ix_orders_tenant_quality_order_id",
        "ix_alert_events_unacked_tenant",
        "ix_alert_events_tenant_created_desc",
        "ix_brand_policies_active_lookup",
        "ix_refund_jobs_dispatching_lease",
        "ix_refund_jobs_pending_next_run",
        "ix_refund_requests_tenant_status_created",
        "ix_webhook_events_tenant_status",
        "ix_webhook_events_conv_seq_created",
        "ix_webhook_events_tenant_created_desc",
        "uq_active_refund_job_idempotency_key",
        "uq_active_refund_idempotency_key",
    ]:
        bind.execute(text(f"DROP INDEX IF EXISTS {idx}"))
