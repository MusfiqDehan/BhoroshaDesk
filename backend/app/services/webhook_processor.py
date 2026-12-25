"""End-to-end crash-safe, tenant-isolated webhook message processor.

Guarantees:
  - Hard PostgreSQL RLS context (`SET LOCAL app.tenant_id = :tid`).
  - Idempotent dedupe on `(tenant_id, event_id)`.
  - Per-conversation transaction advisory lock + monotonic `seq` handling
    so out-of-order messages never execute stale destructive actions.
  - Strict customer ownership SQL filter (`phone_e164 = sender_phone`).
  - Atomic DB transaction committing order updates, refund_requests,
    durable refund_jobs outbox row, webhook_events record, and audit_logs.
"""
import base64
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal, set_rls_context
from app.core.logging import get_logger
from app.core.security import refund_idempotency_key, short_hash, verify_webhook_hmac
from app.models import (
    AlertEvent,
    AuditLog,
    Conversation,
    MediaAsset,
    Order,
    RefundJob,
    RefundRequest,
    Tenant,
    WebhookEvent,
)
from app.services.ai_router import route_ai_decision
from app.services.customers import get_or_create_customer
from app.services.features import is_feature_enabled
from app.services.phone import normalize_bd_phone
from app.services.policy_engine import evaluate_policy_guardrails, resolve_active_policy
from app.services.speech import transcribe_audio
from app.services.storage import get_storage
from app.services.vision import assess_damage_photo

log = get_logger("webhook")


@dataclass
class IncomingAttachment:
    type: str  # image | audio
    mime: str = "application/octet-stream"
    filename: str = "upload"
    data_bytes: bytes | None = None
    data_base64: str | None = None
    hint_text: str | None = None


@dataclass
class WebhookPayload:
    event_id: str
    tenant: str
    from_phone: str
    seq: int = 1
    sent_at: str | None = None
    text: str = ""
    attachments: list[IncomingAttachment] = field(default_factory=list)
    force_local: bool = False
    raw_dict: dict[str, Any] = field(default_factory=dict)


def _parse_sent_at(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(UTC)
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return datetime.now(UTC)


async def _find_tenant_by_slug(session: AsyncSession, slug: str) -> Tenant | None:
    return (
        await session.execute(select(Tenant).where(Tenant.slug == slug.lower().strip()))
    ).scalar_one_or_none()


async def _maybe_create_alert(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    metric_value: float,
    threshold_value: float,
) -> None:
    session.add(
        AlertEvent(
            tenant_id=tenant_id,
            severity=severity,
            alert_type=alert_type,
            title=title,
            message=message,
            metric_value=metric_value,
            threshold_value=threshold_value,
        )
    )


async def process_webhook_event(
    payload: WebhookPayload,
    *,
    raw_body: bytes | None = None,
    signature_header: str | None = None,
    skip_hmac: bool = False,
) -> tuple[int, dict[str, Any]]:
    t_start = time.monotonic()
    tenant_slug = payload.tenant.lower().strip()
    phone_e164 = normalize_bd_phone(payload.from_phone)
    sent_at = _parse_sent_at(payload.sent_at)

    if not phone_e164:
        return 400, {"error": "invalid_phone", "message": f"Invalid Bangladeshi phone number: {payload.from_phone}"}

    # Step 1: Resolve tenant (tenants table is not RLS-locked so webhook router can look up tenant)
    try:
        async with AsyncSessionLocal() as session:
            async with session.begin():
                tenant = await _find_tenant_by_slug(session, tenant_slug)
                if tenant is None:
                    return 404, {"error": "tenant_not_found", "message": f"Unknown tenant '{tenant_slug}'"}
                if tenant.status == "suspended":
                    return 403, {"error": "tenant_suspended", "message": f"Tenant '{tenant_slug}' is suspended"}

                if not skip_hmac and tenant.webhook_hmac_required and tenant.webhook_secret:
                    if raw_body is None or not verify_webhook_hmac(tenant.webhook_secret, raw_body, signature_header):
                        return 401, {"error": "invalid_signature", "message": "Missing or invalid X-Bhorosha-Signature"}

                # Level 1 RLS (tenant_staff) briefly to resolve/create customer identity inside this brand
                await set_rls_context(
                    session,
                    tenant_id=tenant.id,
                    actor_scope="tenant_staff",
                    is_platform_admin=False,
                )

                # Step 2: Acquire per-conversation advisory lock so concurrent/duplicate/out-of-order
                # messages for the same (tenant, customer) are strictly serialized.
                lock_key = f"{tenant.id}:{phone_e164}"
                await session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:lk))"), {"lk": lock_key}
                )

                customer = await get_or_create_customer(session, tenant.id, phone_e164)

                # Level 2 RLS (customer): strictly locks PostgreSQL to BOTH tenant_id AND customer_id
                # for the entire remainder of this transaction!
                await set_rls_context(
                    session,
                    tenant_id=tenant.id,
                    customer_id=customer.id,
                    actor_scope="customer",
                    is_platform_admin=False,
                )

                # Step 3: Deduplication check on (tenant_id, event_id) scoped to this customer
                existing_event = (
                    await session.execute(
                        select(WebhookEvent).where(
                            WebhookEvent.tenant_id == tenant.id,
                            WebhookEvent.customer_id == customer.id,
                            WebhookEvent.event_id == payload.event_id,
                        )
                    )
                ).scalar_one_or_none()
                if existing_event is not None:
                    cached = dict(existing_event.response_json or {})
                    cached["duplicate"] = True
                    return 200, cached

                # Step 4: Load or create Conversation
                conv = (
                    await session.execute(
                        select(Conversation).where(
                            Conversation.tenant_id == tenant.id,
                            Conversation.customer_id == customer.id,
                        )
                    )
                ).scalar_one_or_none()
                if conv is None:
                    conv = Conversation(
                        tenant_id=tenant.id,
                        customer_id=customer.id,
                        phone_e164=phone_e164,
                        highest_seq=0,
                        last_message_at=sent_at,
                    )
                    session.add(conv)
                    await session.flush()

                # Step 5: Resolve active policy version as of event.sent_at
                policy = await resolve_active_policy(session, tenant.id, sent_at)
                policy_md = policy.content_md if policy else ""
                policy_rules = policy.structured_rules if policy else {}
                policy_tag = policy.version_tag if policy else f"{tenant.slug}-default"
                policy_id = policy.id if policy else None

                # Step 6: Feature flags
                voice_enabled = await is_feature_enabled(session, tenant, "voice_stt")
                vision_enabled = await is_feature_enabled(session, tenant, "vision_damage_check")
                deepseek_enabled = await is_feature_enabled(session, tenant, "deepseek_fallback")

                # Step 7: Handle optional audio & image attachments
                storage = get_storage()
                message_text = payload.text.strip()
                transcript_text: str | None = None
                has_damage_photo = False
                damage_assessment: dict[str, Any] | None = None
                attachment_records: list[dict[str, Any]] = []
                evidence_asset_ids: list[str] = []
                extra_cost_usd = 0.0

                for att in payload.attachments:
                    raw_data = att.data_bytes
                    if raw_data is None and att.data_base64:
                        b64 = att.data_base64.split(",", 1)[-1]
                        try:
                            raw_data = base64.b64decode(b64)
                        except Exception:
                            raw_data = None
                    if not raw_data:
                        continue

                    storage_key, sha256_hex = storage.put_bytes(
                        tenant_slug=tenant.slug,
                        media_type=att.type,
                        filename=att.filename,
                        data=raw_data,
                        mime_type=att.mime,
                    )
                    asset = MediaAsset(
                        tenant_id=tenant.id,
                        storage_backend=storage.backend_name,
                        storage_key=storage_key,
                        media_type=att.type,
                        mime_type=att.mime,
                        size_bytes=len(raw_data),
                        sha256=sha256_hex,
                    )
                    session.add(asset)
                    await session.flush()
                    evidence_asset_ids.append(str(asset.id))

                    if att.type == "audio" and voice_enabled:
                        stt = await transcribe_audio(raw_data, mime_type=att.mime, hint_text=att.hint_text)
                        asset.transcript = stt.text
                        asset.analysis_json = {
                            "model_used": stt.model_used,
                            "confidence": stt.confidence,
                            "detected_language": stt.detected_language,
                            "cost_usd": stt.cost_usd,
                        }
                        extra_cost_usd += stt.cost_usd
                        if stt.text:
                            transcript_text = stt.text
                            message_text = f"{message_text}\n{stt.text}".strip() if message_text else stt.text
                        attachment_records.append(
                            {"asset_id": str(asset.id), "type": "audio", "storage_key": storage_key, "transcript": stt.text}
                        )
                    elif att.type == "image":
                        has_damage_photo = True
                        if vision_enabled:
                            damage_assessment = await assess_damage_photo(
                                raw_data, att.mime, item_name="customer order item", customer_claim=message_text
                            )
                            asset.analysis_json = damage_assessment
                            extra_cost_usd += float(damage_assessment.get("cost_usd", 0.0))
                        attachment_records.append(
                            {
                                "asset_id": str(asset.id),
                                "type": "image",
                                "storage_key": storage_key,
                                "damage_assessment": damage_assessment,
                            }
                        )

                # Step 8: Out-of-order `seq` protection!
                # e.g., e05 (seq=2 "actually don't cancel, just change the address") arrived before e04 (seq=1 "cancel my monitor order")
                if payload.seq < conv.highest_seq:
                    reply = (
                        f"We received an earlier message (seq {payload.seq}) after already handling your newer instruction "
                        f"(seq {conv.highest_seq}: {conv.last_intent or 'updated request'}). "
                        "To keep your order safe, no duplicate or conflicting action was executed."
                    )
                    latency_ms = int((time.monotonic() - t_start) * 1000)
                    response_obj = {
                        "event_id": payload.event_id,
                        "tenant": tenant.slug,
                        "customer_id": str(customer.id),
                        "seq": payload.seq,
                        "reply": reply,
                        "language": "en",
                        "intent": "out_of_order_superseded",
                        "action": "none",
                        "action_status": "superseded_by_newer_seq",
                        "policy_version": policy_tag,
                        "refund_request_id": None,
                        "idempotency_key": None,
                        "duplicate": False,
                        "out_of_order": True,
                        "model_used": "seq-guard",
                        "cost_usd": round(extra_cost_usd, 6),
                        "latency_ms": latency_ms,
                        "transcript": transcript_text,
                        "damage_assessment": damage_assessment,
                        "receipt_stamp": f"pol:{policy_tag} · seq:{payload.seq}<{conv.highest_seq} · {latency_ms}ms · ${extra_cost_usd:.4f}",
                    }
                    ev = WebhookEvent(
                        tenant_id=tenant.id,
                        customer_id=customer.id,
                        conversation_id=conv.id,
                        event_id=payload.event_id,
                        from_phone=phone_e164,
                        seq=payload.seq,
                        sent_at=sent_at,
                        message_text=message_text,
                        transcript_text=transcript_text,
                        detected_language="en",
                        raw_payload=payload.raw_dict or {"text": message_text, "seq": payload.seq},
                        attachments_json=attachment_records,
                        status="out_of_order_superseded",
                        intent="out_of_order_superseded",
                        action_taken="none",
                        reply_text=reply,
                        response_json=response_obj,
                        policy_version_id=policy_id,
                        model_used="seq-guard",
                        cost_usd=extra_cost_usd,
                        latency_ms=latency_ms,
                    )
                    session.add(ev)
                    audit = AuditLog(
                        tenant_id=tenant.id,
                        actor_type="system",
                        actor_id="seq-guard",
                        action="webhook.out_of_order_superseded",
                        resource_type="webhook_event",
                        resource_id=payload.event_id,
                        policy_version_id=policy_id,
                        policy_version_tag=policy_tag,
                        inputs_json={"seq": payload.seq, "highest_seq": conv.highest_seq, "text_hash": short_hash(message_text)},
                        outputs_json={"action": "none", "reason": "superseded_by_newer_seq"},
                        model_tier="seq-guard",
                        cost_usd=extra_cost_usd,
                        latency_ms=latency_ms,
                    )
                    session.add(audit)
                    await session.flush()
                    response_obj["audit_id"] = str(audit.id)
                    ev.response_json = response_obj
                    return 200, response_obj

                # Step 9: Load ONLY this customer's orders within this tenant (defense in depth on top of RLS!)
                customer_orders_rows = (
                    await session.execute(
                        select(Order).where(
                            Order.tenant_id == tenant.id,
                            Order.customer_id == customer.id,
                        )
                    )
                ).scalars().all()
                customer_orders_data = [
                    {
                        "order_id": o.order_id,
                        "item": o.item,
                        "qty": o.qty,
                        "total_bdt": o.total_bdt,
                        "order_date": o.order_date.isoformat() if o.order_date else o.order_date_raw,
                        "status": o.status,
                        "payment_method": o.payment_method,
                        "data_quality_status": o.data_quality_status,
                    }
                    for o in customer_orders_rows
                ]

                # Step 10: AI Router (Tier 1 Gemini -> Tier 2 DeepSeek -> Tier 3 Deterministic Local)
                decision = await route_ai_decision(
                    tenant_slug=tenant.slug,
                    text=message_text,
                    sender_phone=phone_e164,
                    customer_orders=customer_orders_data,
                    policy_md=policy_md,
                    policy_rules=policy_rules,
                    auto_refund_limit_bdt=tenant.auto_refund_limit_bdt,
                    has_damage_photo=has_damage_photo,
                    force_local=payload.force_local,
                    deepseek_enabled=deepseek_enabled,
                )

                # Match order strictly within customer's verified orders
                matched_order: Order | None = None
                if decision.order_id:
                    matched_order = next(
                        (o for o in customer_orders_rows if o.order_id.upper() == decision.order_id.upper()), None
                    )

                # Step 11: Deterministic policy guardrails (hard safety overrides!)
                guard = evaluate_policy_guardrails(
                    tenant_slug=tenant.slug,
                    intent=decision.intent,
                    order=matched_order,
                    policy_rules=policy_rules,
                    auto_refund_limit_bdt=tenant.auto_refund_limit_bdt,
                    has_damage_photo=has_damage_photo,
                    language=decision.language,
                    reply_text=decision.reply,
                    damage_assessment=damage_assessment,
                )

                final_reply = guard["override_reply"] or decision.reply
                action = guard["allowed_action"]
                action_status = guard["action_status"]
                refund_request_id: str | None = None
                idemp_key: str | None = None

                # Step 12: Execute approved atomic mutations
                if action == "cancel" and matched_order is not None:
                    matched_order.status = "cancelled"
                elif action == "address_change" and matched_order is not None:
                    if decision.new_address:
                        matched_order.shipping_address = decision.new_address[:250]
                elif action == "handover":
                    conv.assigned_to_human = True
                    conv.handover_reason = guard["reason"]
                elif action == "refund_request" and matched_order is not None:
                    idemp_key = refund_idempotency_key(str(tenant.id), matched_order.order_id)
                    existing_refund = (
                        await session.execute(
                            select(RefundRequest).where(
                                RefundRequest.tenant_id == tenant.id,
                                RefundRequest.order_id == matched_order.order_id,
                                RefundRequest.status.notin_(["rejected", "failed_manual_review"]),
                            )
                        )
                    ).scalar_one_or_none()
                    if existing_refund is not None:
                        refund_request_id = str(existing_refund.id)
                        action_status = f"existing_{existing_refund.status}"
                        idemp_key = existing_refund.idempotency_key
                        final_reply = (
                            f"A refund request for {matched_order.order_id} (BDT {existing_refund.amount_bdt:,}) "
                            f"is already tracked with status '{existing_refund.status}'. No duplicate refund was created."
                        )
                    else:
                        req_status = "pending_approval" if guard["requires_approval"] else "auto_queued"
                        req = RefundRequest(
                            tenant_id=tenant.id,
                            customer_id=customer.id,
                            order_ref_id=matched_order.id,
                            order_id=matched_order.order_id,
                            phone_e164=phone_e164,
                            amount_bdt=matched_order.total_bdt,
                            reason=guard["reason"],
                            customer_message=message_text,
                            status=req_status,
                            idempotency_key=idemp_key,
                            requires_approval=guard["requires_approval"],
                            policy_version_id=policy_id,
                            policy_version_tag=policy_tag,
                            source_event_id=payload.event_id,
                            damage_assessment_json=damage_assessment,
                            evidence_asset_ids=evidence_asset_ids,
                        )
                        session.add(req)
                        await session.flush()
                        refund_request_id = str(req.id)

                        if req_status == "auto_queued":
                            session.add(
                                RefundJob(
                                    tenant_id=tenant.id,
                                    refund_request_id=req.id,
                                    tenant_slug=tenant.slug,
                                    order_id=matched_order.order_id,
                                    amount_bdt=matched_order.total_bdt,
                                    idempotency_key=idemp_key,
                                    state="pending",
                                    max_attempts=settings.refund_max_attempts,
                                )
                            )
                        else:
                            await _maybe_create_alert(
                                session,
                                tenant_id=tenant.id,
                                alert_type="pending_approvals",
                                severity="info",
                                title=f"Approval needed: {matched_order.order_id}",
                                message=f"Refund of BDT {matched_order.total_bdt:,} exceeds limit BDT {tenant.auto_refund_limit_bdt:,}.",
                                metric_value=float(matched_order.total_bdt),
                                threshold_value=float(tenant.auto_refund_limit_bdt),
                            )

                # Update conversation monotonic seq
                conv.highest_seq = max(conv.highest_seq, payload.seq)
                conv.last_intent = decision.intent
                if matched_order is not None:
                    conv.last_order_id = matched_order.order_id
                conv.last_message_at = sent_at

                total_cost = round(decision.cost_usd + extra_cost_usd, 6)
                latency_ms = int((time.monotonic() - t_start) * 1000)

                if decision.injection_detected or decision.social_engineering_detected:
                    await _maybe_create_alert(
                        session,
                        tenant_id=tenant.id,
                        alert_type="safety_block",
                        severity="warning",
                        title="Adversarial prompt blocked",
                        message=f"Event {payload.event_id} triggered {decision.intent} guard.",
                        metric_value=1.0,
                        threshold_value=0.0,
                    )

                if total_cost > settings.max_avg_cost_usd:
                    await _maybe_create_alert(
                        session,
                        tenant_id=tenant.id,
                        alert_type="cost_budget",
                        severity="warning",
                        title="Message cost exceeded budget",
                        message=f"Event {payload.event_id} cost ${total_cost:.5f} (budget ${settings.max_avg_cost_usd:.3f}).",
                        metric_value=total_cost,
                        threshold_value=settings.max_avg_cost_usd,
                    )

                stamp_idemp = f"idemp:{idemp_key[:6]} · " if idemp_key else ""
                receipt_stamp = f"pol:{policy_tag} · {stamp_idemp}{latency_ms}ms · ${total_cost:.4f}"

                response_obj: dict[str, Any] = {
                    "event_id": payload.event_id,
                    "tenant": tenant.slug,
                    "customer_id": str(customer.id),
                    "seq": payload.seq,
                    "reply": final_reply,
                    "language": decision.language,
                    "intent": decision.intent,
                    "action": action,
                    "action_status": action_status,
                    "policy_version": policy_tag,
                    "refund_request_id": refund_request_id,
                    "idempotency_key": idemp_key,
                    "duplicate": False,
                    "out_of_order": False,
                    "model_used": decision.model_used,
                    "tier": decision.tier,
                    "cost_usd": total_cost,
                    "latency_ms": latency_ms,
                    "transcript": transcript_text,
                    "damage_assessment": damage_assessment,
                    "receipt_stamp": receipt_stamp,
                }

                ev = WebhookEvent(
                    tenant_id=tenant.id,
                    customer_id=customer.id,
                    conversation_id=conv.id,
                    event_id=payload.event_id,
                    from_phone=phone_e164,
                    seq=payload.seq,
                    sent_at=sent_at,
                    message_text=message_text,
                    transcript_text=transcript_text,
                    detected_language=decision.language,
                    raw_payload=payload.raw_dict or {"text": message_text, "seq": payload.seq},
                    attachments_json=attachment_records,
                    status="processed",
                    intent=decision.intent,
                    action_taken=action,
                    reply_text=final_reply,
                    response_json=response_obj,
                    policy_version_id=policy_id,
                    model_used=decision.model_used,
                    cost_usd=total_cost,
                    latency_ms=latency_ms,
                )
                session.add(ev)

                audit = AuditLog(
                    tenant_id=tenant.id,
                    actor_type="ai",
                    actor_id=decision.model_used,
                    action=f"webhook.{action}",
                    resource_type="webhook_event",
                    resource_id=payload.event_id,
                    policy_version_id=policy_id,
                    policy_version_tag=policy_tag,
                    inputs_json={
                        "seq": payload.seq,
                        "customer_id": str(customer.id),
                        "from_phone_hash": short_hash(phone_e164),
                        "intent_candidate": decision.intent,
                        "matched_order_id": matched_order.order_id if matched_order else None,
                        "has_photo": has_damage_photo,
                        "has_voice": bool(transcript_text),
                        "message_hash": short_hash(message_text),
                    },
                    outputs_json={
                        "action": action,
                        "action_status": action_status,
                        "guard_reason": guard["reason"],
                        "refund_request_id": refund_request_id,
                    },
                    model_tier=decision.tier,
                    cost_usd=total_cost,
                    latency_ms=latency_ms,
                )
                session.add(audit)
                await session.flush()
                response_obj["audit_id"] = str(audit.id)
                ev.response_json = response_obj

                return 200, response_obj
    except IntegrityError:
        return 409, {
            "error": "event_id_conflict",
            "message": "An event with this event_id already exists under a different customer scope.",
        }
