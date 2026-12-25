from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("tenant_id", "phone_e164", name="uq_conversations_tenant_phone"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    phone_e164: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    highest_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_intent: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    last_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    assigned_to_human: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    handover_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    __table_args__ = (UniqueConstraint("tenant_id", "event_id", name="uq_webhook_events_tenant_event"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    from_phone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    raw_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    attachments_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    status: Mapped[str] = mapped_column(String(48), nullable=False, default="processed")  # processed | out_of_order_superseded | failed_safe
    intent: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    action_taken: Mapped[str] = mapped_column(String(64), nullable=False, default="none")
    reply_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    response_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    policy_version_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("brand_policies.id", ondelete="SET NULL"), nullable=True)
    model_used: Mapped[str] = mapped_column(String(80), nullable=False, default="local-rules")
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
