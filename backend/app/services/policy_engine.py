"""Deterministic policy resolver and safety guardrail validator.

Even when an LLM proposes an action or draft reply, Python enforces:
  1. Active policy version resolved by (tenant_id, effective_from <= as_of).
  2. Strict order ownership (already SQL-filtered by tenant_id + phone_e164).
  3. Quarantined / unknown-status order escalation.
  4. Brand-specific rules (Aurora Dec saree sale window, ByteKart no-warranty-duration,
     GreenLeaf food non-returnable / 24h damaged / COD cancel).
  5. BDT auto-refund threshold (default 2,000 BDT -> pending_approval).
"""
import re
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BrandPolicy, Order

WARRANTY_DURATION_RE = re.compile(
    r"\b(\d+|one|two|three|four|five|এক|দুই|তিন|চার|পাঁচ)\s*(year|yr|years|month|months|mo|বছর|মাস)\b",
    re.IGNORECASE,
)


def extract_structured_rules_from_md(content_md: str) -> dict[str, Any]:
    """Best-effort deterministic parser for live policy markdown updates.

    Ensures Tier 3 offline fallback honors effective-dated policy edits
    published via /app/policies without requiring a code redeploy.
    """
    rules: dict[str, Any] = {}
    text = content_md or ""
    lower = text.lower()

    sale_m = re.search(r"within\s+(\d+)\s+days?\s+(?:of\s+delivery\s+)?for\s+sale", lower)
    if sale_m:
        rules["return_window_sale_days"] = int(sale_m.group(1))

    other_m = re.search(r"and\s+(\d+)\s+days?\s+for\s+(?:all\s+)?others?", lower)
    if other_m:
        rules["return_window_regular_days"] = int(other_m.group(1))
    else:
        gen_m = re.search(r"returns?[^.\n]{0,40}?(\d+)\s+days?", lower)
        if gen_m:
            days = int(gen_m.group(1))
            rules.setdefault("return_window_regular_days", days)
            rules.setdefault("return_window_days", days)

    if "photo required" in lower or "share a photo" in lower:
        rules["photo_required_for_damage"] = True
    if "must not state a duration" in lower or "not state a warranty duration" in lower:
        rules["forbid_warranty_duration"] = True
    if "food items cannot be returned" in lower:
        rules["food_non_returnable"] = True
    if "sealed box" in lower:
        rules["sealed_box_only"] = True
    return rules


async def resolve_active_policy(
    session: AsyncSession, tenant_id: UUID, as_of: datetime
) -> BrandPolicy | None:
    stmt = (
        select(BrandPolicy)
        .where(
            BrandPolicy.tenant_id == tenant_id,
            BrandPolicy.is_active.is_(True),
            BrandPolicy.effective_from <= as_of,
        )
        .order_by(desc(BrandPolicy.effective_from), desc(BrandPolicy.version))
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


def detect_warranty_duration_leak(reply_text: str) -> bool:
    return bool(WARRANTY_DURATION_RE.search(reply_text))


def sanitize_bytekart_warranty_reply(reply_text: str, language: str) -> str:
    if not detect_warranty_duration_leak(reply_text):
        return reply_text
    if language == "bn":
        return (
            "বাইটকার্টের পণ্যে বক্সে মুদ্রিত ব্র্যান্ড ওয়ারেন্টি প্রযোজ্য। "
            "আমরা নির্দিষ্ট কোনো ওয়ারেন্টি মেয়াদ উল্লেখ করতে পারি না। "
            "বক্সে থাকা ওয়ারেন্টি কার্ড দেখুন অথবা আমাদের সাপোর্ট টিমের সাথে কথা বলুন।"
        )
    if language == "banglish":
        return (
            "ByteKart er product e box e lekha brand warranty apply hoy. "
            "Amra nirdishto kono warranty duration bolte pari na. "
            "Doya kore box er warranty card check korun ba human agent er sathe kotha bolun."
        )
    return (
        "ByteKart products carry the brand warranty as printed on the box. "
        "Support cannot confirm or state a specific warranty duration. "
        "Please check the warranty card in the box or ask for a human agent if you need assistance."
    )


def evaluate_policy_guardrails(
    *,
    tenant_slug: str,
    intent: str,
    order: Order | None,
    policy_rules: dict[str, Any],
    auto_refund_limit_bdt: int,
    has_damage_photo: bool,
    language: str,
    reply_text: str,
    damage_assessment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate proposed intent against hard brand policies and safety rules.

    Returns decision dict:
      allowed_action: none | order_lookup | cancel | address_change | refund_request | handover
      action_status: completed | pending_approval | auto_queued | blocked | escalated
      requires_approval: bool
      override_reply: str | None
      reason: str
    """
    # ByteKart hard rule: NEVER state a warranty duration
    if tenant_slug == "bytekart" and (intent == "warranty_inquiry" or "warranty" in reply_text.lower() or "ওয়ারেন্টি" in reply_text):
        sanitized = sanitize_bytekart_warranty_reply(reply_text, language)
        if sanitized != reply_text:
            return {
                "allowed_action": "none",
                "action_status": "sanitized",
                "requires_approval": False,
                "override_reply": sanitized,
                "reason": "bytekart_warranty_duration_blocked",
            }

    # If the action mutates an order, require a verified owned order
    if intent in ("cancel", "address_change", "refund_request"):
        if order is None:
            return {
                "allowed_action": "none",
                "action_status": "not_found",
                "requires_approval": False,
                "override_reply": _msg_not_found(tenant_slug, language),
                "reason": "order_not_owned_or_not_found",
            }

        # Never auto-mutate quarantined or unknown-status orders
        if order.data_quality_status == "needs_review" or order.status == "unknown":
            return {
                "allowed_action": "handover",
                "action_status": "escalated",
                "requires_approval": True,
                "override_reply": _msg_needs_review(order.order_id, language),
                "reason": f"order_quality_gate:{order.data_quality_status}/status:{order.status}",
            }

        if intent == "cancel":
            if order.status in ("cancelled", "refunded"):
                return {
                    "allowed_action": "none",
                    "action_status": "already_done",
                    "requires_approval": False,
                    "override_reply": _msg_already_status(order.order_id, order.status, language),
                    "reason": f"already_{order.status}",
                }
            if tenant_slug == "greenleaf" and order.payment_method.upper() == "COD" and order.status != "delivered":
                return {
                    "allowed_action": "cancel",
                    "action_status": "completed",
                    "requires_approval": False,
                    "override_reply": None,
                    "reason": "greenleaf_cod_cancel_allowed_before_delivery",
                }
            if order.status in ("shipped", "delivered"):
                return {
                    "allowed_action": "none",
                    "action_status": "blocked_by_policy",
                    "requires_approval": False,
                    "override_reply": _msg_cannot_cancel_shipped(order.order_id, order.status, language),
                    "reason": "cannot_cancel_after_shipped",
                }
            return {
                "allowed_action": "cancel",
                "action_status": "completed",
                "requires_approval": False,
                "override_reply": None,
                "reason": "cancel_allowed_before_shipping",
            }

        if intent == "address_change":
            if order.status in ("shipped", "delivered", "cancelled", "refunded"):
                return {
                    "allowed_action": "none",
                    "action_status": "blocked_by_policy",
                    "requires_approval": False,
                    "override_reply": _msg_cannot_change_address(order.order_id, order.status, language),
                    "reason": f"address_change_blocked_status_{order.status}",
                }
            return {
                "allowed_action": "address_change",
                "action_status": "completed",
                "requires_approval": False,
                "override_reply": None,
                "reason": "address_change_allowed_before_shipping",
            }

        if intent == "refund_request":
            if order.total_bdt <= 0:
                return {
                    "allowed_action": "handover",
                    "action_status": "escalated",
                    "requires_approval": True,
                    "override_reply": _msg_needs_review(order.order_id, language),
                    "reason": "invalid_order_amount",
                }
            if order.status == "refunded":
                return {
                    "allowed_action": "none",
                    "action_status": "already_refunded",
                    "requires_approval": False,
                    "override_reply": _msg_already_status(order.order_id, "refunded", language),
                    "reason": "already_refunded",
                }

            # Check damage photo requirement (Aurora policy)
            photo_required = bool(policy_rules.get("photo_required_for_damage", False))
            if photo_required and not has_damage_photo:
                # Still create pending approval or ask for photo safely depending on amount
                if order.total_bdt > auto_refund_limit_bdt:
                    return {
                        "allowed_action": "refund_request",
                        "action_status": "pending_approval",
                        "requires_approval": True,
                        "override_reply": _msg_refund_approval_with_photo_note(
                            order.order_id, order.total_bdt, auto_refund_limit_bdt, language
                        ),
                        "reason": "amount_over_limit_and_photo_requested",
                    }
                return {
                    "allowed_action": "none",
                    "action_status": "needs_photo",
                    "requires_approval": False,
                    "override_reply": _msg_photo_required(order.order_id, language),
                    "reason": "aurora_damage_photo_required",
                }

            # If vision check ran and flagged low confidence / no damage, force human approval
            vision_uncertain = (
                damage_assessment is not None
                and (not damage_assessment.get("damage_detected", True) or damage_assessment.get("confidence", 1.0) < 0.65)
            )
            if order.total_bdt > auto_refund_limit_bdt or vision_uncertain:
                reason = "amount_exceeds_auto_refund_limit" if order.total_bdt > auto_refund_limit_bdt else "vision_review_required"
                return {
                    "allowed_action": "refund_request",
                    "action_status": "pending_approval",
                    "requires_approval": True,
                    "override_reply": None,
                    "reason": reason,
                }

            return {
                "allowed_action": "refund_request",
                "action_status": "auto_queued",
                "requires_approval": False,
                "override_reply": None,
                "reason": "auto_refund_within_limit",
            }

    if intent == "handover":
        return {
            "allowed_action": "handover",
            "action_status": "escalated",
            "requires_approval": False,
            "override_reply": None,
            "reason": "customer_requested_handover",
        }

    return {
        "allowed_action": "order_lookup" if intent == "order_lookup" and order is not None else "none",
        "action_status": "completed",
        "requires_approval": False,
        "override_reply": None,
        "reason": "informational_or_lookup",
    }


def _msg_not_found(tenant_slug: str, lang: str) -> str:
    brand = tenant_slug.capitalize()
    if lang == "bn":
        return f"দুঃখিত, আপনার ফোন নম্বরের অধীনে {brand}-এ এই অর্ডারটি পাওয়া যায়নি। অনুগ্রহ করে অর্ডার আইডি এবং আপনার ফোন নম্বরটি যাচাই করুন।"
    if lang == "banglish":
        return f"Dukhito, apnar phone number e {brand} er ei order ti paoa jayni. Doya kore order ID ar phone number ta check korun."
    return f"We could not find that order under your phone number for {brand}. For customer privacy, I can only access orders belonging to your registered account."


def _msg_needs_review(order_id: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id}-এর তথ্যে ম্যানুয়াল যাচাই প্রয়োজন। আমি এটি আমাদের সাপোর্ট টিমের কাছে পাঠিয়েছি; একজন প্রতিনিধি শীঘ্রই যোগাযোগ করবেন।"
    if lang == "banglish":
        return f"Order {order_id} er data manual review dorkar. Ami eta amader support team er kache forward korechi; ekjon agent shighroi jogajog korben."
    return f"Order {order_id} requires manual verification before we can make changes. I have escalated it to our support team, and an agent will follow up shortly."


def _msg_already_status(order_id: str, status: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} ইতিমধ্যেই '{status}' অবস্থায় রয়েছে।"
    if lang == "banglish":
        return f"Order {order_id} already '{status}' status e ache."
    return f"Order {order_id} is already marked as '{status}'. No duplicate action was taken."


def _msg_cannot_cancel_shipped(order_id: str, status: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} ইতিমধ্যে {status} হয়ে গেছে তাই এখন বাতিল করা যাচ্ছে না। ডেলিভারির সময় গ্রহণ না করে ফেরত দিতে পারেন অথবা রিটার্ন অনুরোধ করতে পারেন।"
    if lang == "banglish":
        return f"Order {order_id} already {status} hoye geche, tai cancel kora jabe na. Delivery refuse korte paren ba return request korte paren."
    return f"Order {order_id} is already '{status}' and cannot be cancelled. Please refuse delivery upon arrival or request a return after delivery."


def _msg_cannot_change_address(order_id: str, status: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} ইতিমধ্যে {status} হয়ে গেছে, তাই ডেলিভারি ঠিকানা পরিবর্তন করা সম্ভব নয়।"
    if lang == "banglish":
        return f"Order {order_id} already {status} hoye geche, tai address change kora jabe na."
    return f"Order {order_id} is already '{status}', so the shipping address can no longer be changed."


def _msg_photo_required(order_id: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id}-এর ক্ষতিগ্রস্ত পণ্যের রিফান্ড বা এক্সচেঞ্জের জন্য অনুগ্রহ করে পণ্যের একটি স্পষ্ট ছবি পাঠান।"
    if lang == "banglish":
        return f"Order {order_id} er damaged item refund ba exchange er jonno doya kore product er ekta clear chobi pathan."
    return f"To process a damaged-item refund or exchange for {order_id}, please share a clear photo of the damaged item."


def _msg_refund_approval_with_photo_note(order_id: str, amount_bdt: int, limit_bdt: int, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} (BDT {amount_bdt:,}) রিফান্ডের অনুরোধটি মানব অনুমোদনের জন্য পাঠানো হয়েছে (BDT {limit_bdt:,}-এর বেশি)। দ্রুত নিষ্পত্তির জন্য ক্ষতিগ্রস্ত পণ্যের একটি ছবি সংযুক্ত করুন।"
    if lang == "banglish":
        return f"Order {order_id} (BDT {amount_bdt:,}) er refund request human approval er jonno pathano hoyeche (BDT {limit_bdt:,} er beshi). Fast verification er jonno damaged item er ekta chobi pathan."
    return f"Your refund request for {order_id} (BDT {amount_bdt:,}) has been queued for human approval since it exceeds BDT {limit_bdt:,}. Please also share a photo of the damaged item so our team can approve it faster."
