"""Add customers table and enforce two-level (tenant_id + customer_id) PostgreSQL RLS.

Revision ID: 0002_customer_rls
Revises: 0001_initial
Create Date: 2026-12-24
"""
from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0002_customer_rls"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TWO_LEVEL_TABLES = [
    ("orders", "phone_e164"),
    ("conversations", "phone_e164"),
    ("webhook_events", "from_phone"),
    ("refund_requests", "phone_e164"),
]


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Create customers table (idempotent — separate statements for asyncpg)
    bind.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id UUID PRIMARY KEY,
                tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
                phone_e164 VARCHAR(32) NOT NULL,
                display_name VARCHAR(120) NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                CONSTRAINT uq_customers_tenant_phone UNIQUE (tenant_id, phone_e164)
            )
            """
        )
    )
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_customers_tenant_id ON customers (tenant_id)"))
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_customers_phone_e164 ON customers (phone_e164)"))
    bind.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON customers TO bhorosha_app;"))

    # 2. Add nullable customer_id to all customer-owned tables
    for tbl, _phone_col in TWO_LEVEL_TABLES:
        bind.execute(text(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS customer_id UUID;"))

    # 3. Backfill customers from all existing distinct (tenant_id, phone) pairs
    bind.execute(
        text(
            """
            INSERT INTO customers (id, tenant_id, phone_e164, display_name, created_at, updated_at)
            SELECT gen_random_uuid(), tenant_id, phone_e164, '', now(), now()
            FROM (
                SELECT tenant_id, phone_e164 FROM orders
                UNION
                SELECT tenant_id, phone_e164 FROM conversations
                UNION
                SELECT tenant_id, from_phone AS phone_e164 FROM webhook_events
                UNION
                SELECT tenant_id, phone_e164 FROM refund_requests
            ) AS all_cust
            WHERE phone_e164 IS NOT NULL AND phone_e164 <> ''
            ON CONFLICT (tenant_id, phone_e164) DO NOTHING;
            """
        )
    )

    # 4. Backfill customer_id FK and enforce NOT NULL + FK + composite index
    for tbl, phone_col in TWO_LEVEL_TABLES:
        bind.execute(
            text(
                f"""
                UPDATE {tbl} t
                SET customer_id = c.id
                FROM customers c
                WHERE t.customer_id IS NULL
                  AND c.tenant_id = t.tenant_id
                  AND c.phone_e164 = t.{phone_col};
                """
            )
        )
        bind.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN customer_id SET NOT NULL;"))
        bind.execute(
            text(
                f"""
                DO $$
                BEGIN
                  IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_{tbl}_customer_id'
                  ) THEN
                    ALTER TABLE {tbl}
                      ADD CONSTRAINT fk_{tbl}_customer_id
                      FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE;
                  END IF;
                END
                $$;
                """
            )
        )
        bind.execute(
            text(
                f"CREATE INDEX IF NOT EXISTS ix_{tbl}_tenant_customer ON {tbl} (tenant_id, customer_id);"
            )
        )

    # 5. Enforce two-level RLS on customers table itself (id = app.customer_id for customer scope)
    bind.execute(text("ALTER TABLE customers ENABLE ROW LEVEL SECURITY;"))
    bind.execute(text("ALTER TABLE customers FORCE ROW LEVEL SECURITY;"))
    bind.execute(text("DROP POLICY IF EXISTS customers_tenant_isolation ON customers;"))
    bind.execute(text("DROP POLICY IF EXISTS customers_two_level_isolation ON customers;"))
    bind.execute(
        text(
            """
            CREATE POLICY customers_two_level_isolation ON customers
            USING (
                current_setting('app.actor_scope', true) = 'platform_admin'
                OR (
                    current_setting('app.actor_scope', true) = 'tenant_staff'
                    AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                )
                OR (
                    current_setting('app.actor_scope', true) = 'customer'
                    AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                    AND id = NULLIF(current_setting('app.customer_id', true), '')::uuid
                )
            )
            WITH CHECK (
                current_setting('app.actor_scope', true) = 'platform_admin'
                OR (
                    current_setting('app.actor_scope', true) = 'tenant_staff'
                    AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                )
                OR (
                    current_setting('app.actor_scope', true) = 'customer'
                    AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                    AND id = NULLIF(current_setting('app.customer_id', true), '')::uuid
                )
            );
            """
        )
    )

    # 6. Upgrade RLS policies on orders, conversations, webhook_events, refund_requests
    for tbl, _phone_col in TWO_LEVEL_TABLES:
        bind.execute(text(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl};"))
        bind.execute(text(f"DROP POLICY IF EXISTS {tbl}_two_level_isolation ON {tbl};"))
        bind.execute(
            text(
                f"""
                CREATE POLICY {tbl}_two_level_isolation ON {tbl}
                USING (
                    current_setting('app.actor_scope', true) = 'platform_admin'
                    OR (
                        current_setting('app.actor_scope', true) = 'tenant_staff'
                        AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                    )
                    OR (
                        current_setting('app.actor_scope', true) = 'customer'
                        AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                        AND customer_id = NULLIF(current_setting('app.customer_id', true), '')::uuid
                    )
                )
                WITH CHECK (
                    current_setting('app.actor_scope', true) = 'platform_admin'
                    OR (
                        current_setting('app.actor_scope', true) = 'tenant_staff'
                        AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                    )
                    OR (
                        current_setting('app.actor_scope', true) = 'customer'
                        AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
                        AND customer_id = NULLIF(current_setting('app.customer_id', true), '')::uuid
                    )
                );
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    for tbl, _phone_col in TWO_LEVEL_TABLES:
        bind.execute(text(f"DROP POLICY IF EXISTS {tbl}_two_level_isolation ON {tbl};"))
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
        bind.execute(text(f"DROP INDEX IF EXISTS ix_{tbl}_tenant_customer;"))
        bind.execute(text(f"ALTER TABLE {tbl} DROP CONSTRAINT IF EXISTS fk_{tbl}_customer_id;"))
        bind.execute(text(f"ALTER TABLE {tbl} DROP COLUMN IF EXISTS customer_id;"))

    bind.execute(text("DROP POLICY IF EXISTS customers_two_level_isolation ON customers;"))
    bind.execute(text("DROP TABLE IF EXISTS customers;"))
