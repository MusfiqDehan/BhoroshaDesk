from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class RefundRequest(Base):
    __tablename__ = "refund_requests"
    __table_args__ = (
        Index(
            "uq_active_refund_per_tenant_order",
            "tenant_id",
            "order_id",
            unique=True,
            postgresql_where=text("status NOT IN ('rejected', 'failed_manual_review')"),
        ),
        Index(
            "uq_active_refund_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("status NOT IN ('rejected', 'failed_manual_review')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    order_ref_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    order_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    phone_e164: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_bdt: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    customer_message: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # pending_approval | approved_queued | auto_queued | dispatching | completed | rejected | failed_manual_review
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="pending_approval", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    policy_version_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("brand_policies.id", ondelete="SET NULL"), nullable=True)
    policy_version_tag: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    source_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    damage_assessment_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    evidence_asset_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    approved_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    approved_by_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    provider_refund_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class RefundJob(Base):
    """Durable transactional outbox row for crash-safe payment execution."""

    __tablename__ = "refund_jobs"
    __table_args__ = (
        Index(
            "uq_active_refund_job_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("state <> 'failed_manual_review'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    refund_request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("refund_requests.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    tenant_slug: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_bdt: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    # pending | dispatching | completed | failed_manual_review
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    worker_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    reconciled_from_provider: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
