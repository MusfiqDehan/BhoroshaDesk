"""Deterministic policy resolver and safety guardrail validator.

Even when an LLM proposes an action or draft reply, Python enforces:
  1. Active policy version resolved by (tenant_id, effective_from <= as_of).
  2. Strict order ownership (already SQL-filtered by tenant_id + customer_id + RLS).
  3. Quarantined / unknown-status / suspected-near-duplicate order escalation.
  4. Brand-specific rules (Aurora Dec saree sale window & damage photo,
     ByteKart no-warranty-duration & pre-shipping cancel/address rules,
     GreenLeaf food non-returnable / damaged-or-expired / COD cancel & unpaid COD guard).
  5. BDT auto-refund threshold (default 2,000 BDT -> pending_approval) and vision review gate.
"""
import re
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BrandPolicy, Order

WARRANTY_DURATION_RE = re.compile(
    r"(?<!\w)(\d+|[\u09E6-\u09EF]+|one|two|three|four|five|six|twelve|ek|dui|tin|char|panch|এক|দুই|তিন|চার|পাঁচ|ছয়|বারো)"
    r"[\s\-]*(years?|yrs?|months?|mos?|bochor(?:er)?|mash(?:er)?|বছর(?:ের)?|মাস(?:ের)?)(?!\w)",
    re.IGNORECASE,
)

DAMAGED_OR_EXPIRED_RE = re.compile(
    r"damag|expir|spoil|rotten|stale|broken|leak|torn|chhera|bhanga|nosto|kharap|"
    r"নষ্ট|ক্ষতিগ্রস্ত|মেয়াদ|পচা|ভাঙা|ছেঁড়া|খারাপ|ফাটা",
    re.IGNORECASE,
)

INTENT_SYNONYMS: dict[str, str] = {
    "escalate": "handover",
    "escalation": "handover",
    "human": "handover",
    "human_agent": "handover",
    "human_handover": "handover",
    "talk_to_human": "handover",
    "speak_to_human": "handover",
    "transfer_to_human": "handover",
    "refund": "refund_request",
    "request_refund": "refund_request",
    "return_refund": "refund_request",
    "cancel_order": "cancel",
    "cancellation": "cancel",
    "order_cancel": "cancel",
    "update_address": "address_change",
    "change_address": "address_change",
    "shipping_address_change": "address_change",
    "lookup": "order_lookup",
    "order_status": "order_lookup",
    "track_order": "order_lookup",
    "delivery_eta": "order_lookup",
    "warranty": "warranty_inquiry",
    "return_policy": "policy_faq",
    "policy": "policy_faq",
    "faq": "policy_faq",
}


def normalize_intent(intent: str | None) -> str:
    raw = (intent or "general_help").strip().lower().replace("-", "_").replace(" ", "_")
    return INTENT_SYNONYMS.get(raw, raw)


def extract_structured_rules_from_md(content_md: str) -> dict[str, Any]:
    """Deterministic parser for live policy markdown updates.

    Ensures Tier 3 offline fallback and guardrails honor effective-dated
    policy edits published via /app/policies without requiring a code redeploy.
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

    refund_eta_m = re.search(r"(\d+\s*[-–]\s*\d+)\s*working\s+days?", lower)
    if refund_eta_m:
        rules["refund_eta_days"] = refund_eta_m.group(1).replace(" ", "")

    dmg_hours_m = re.search(r"within\s+(\d+)\s+hours?", lower)
    if dmg_hours_m:
        rules["damaged_report_hours"] = int(dmg_hours_m.group(1))

    dhaka_m = re.search(r"(\d+\s*[-–]\s*\d+)\s*days?\s+in\s+dhaka", lower)
    if dhaka_m:
        rules["delivery_dhaka_days"] = dhaka_m.group(1).replace(" ", "")

    outside_m = re.search(r"(\d+\s*[-–]\s*\d+)\s*days?\s+outside\s+dhaka", lower)
    if outside_m:
        rules["delivery_outside_days"] = outside_m.group(1).replace(" ", "")

    if "photo required" in lower or "share a photo" in lower:
        rules["photo_required_for_damage"] = True
    if "sarees are sale" in lower or "saree" in lower and "sale" in lower:
        rules["sarees_are_sale_in_december"] = True
    if "must not state a duration" in lower or "not state a warranty duration" in lower:
        rules["forbid_warranty_duration"] = True
    if "food items cannot be returned" in lower:
        rules["food_non_returnable"] = True
    if "sealed box" in lower:
        rules["sealed_box_only"] = True
    if "until the order is shipped" in lower or "before shipping" in lower:
        rules["cancel_before_shipped_only"] = True
        rules["address_change_before_shipped_only"] = True
    if "cod orders can be cancelled" in lower:
        rules["cod_cancel_before_delivery"] = True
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
    return bool(WARRANTY_DURATION_RE.search(reply_text or ""))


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
    new_address: str | None = None,
    message_text: str = "",
    sent_at: datetime | None = None,
    has_existing_refund: bool = False,
) -> dict[str, Any]:
    """Validate proposed intent against hard brand policies and safety rules.

    Returns decision dict:
      allowed_action: none | order_lookup | cancel | address_change | refund_request | handover
      action_status: completed | pending_approval | auto_queued | blocked_by_policy | escalated | needs_photo | needs_address | ...
      requires_approval: bool
      override_reply: str | None
      reason: str
    """
    norm_intent = normalize_intent(intent)

    # ByteKart hard rule: NEVER state a warranty duration
    forbid_warranty = tenant_slug == "bytekart" or bool(policy_rules.get("forbid_warranty_duration"))
    if forbid_warranty and (
        norm_intent == "warranty_inquiry"
        or "warranty" in (reply_text or "").lower()
        or "ওয়ারেন্টি" in (reply_text or "")
        or "warranty" in (message_text or "").lower()
    ):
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
    if norm_intent in ("cancel", "address_change", "refund_request"):
        if order is None:
            return {
                "allowed_action": "none",
                "action_status": "not_found",
                "requires_approval": False,
                "override_reply": _msg_not_found(tenant_slug, language),
                "reason": "order_not_owned_or_not_found",
            }

        # Never auto-mutate quarantined, unknown-status, or unresolved near-duplicate orders
        has_unresolved_near_dup = (
            order.data_quality_status != "resolved"
            and any("suspected_near_duplicate" in str(n) for n in (order.data_quality_notes or []))
        )
        if order.data_quality_status == "needs_review" or order.status == "unknown" or has_unresolved_near_dup:
            return {
                "allowed_action": "handover",
                "action_status": "escalated",
                "requires_approval": True,
                "override_reply": _msg_needs_review(order.order_id, language),
                "reason": f"order_quality_gate:{order.data_quality_status}/status:{order.status}",
            }

        if norm_intent == "cancel":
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
                    "override_reply": _msg_cancel_confirmed(order.order_id, "COD", language),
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
                "override_reply": _msg_cancel_confirmed(order.order_id, order.payment_method, language),
                "reason": "cancel_allowed_before_shipping",
            }

        if norm_intent == "address_change":
            if order.status in ("shipped", "delivered", "cancelled", "refunded"):
                return {
                    "allowed_action": "none",
                    "action_status": "blocked_by_policy",
                    "requires_approval": False,
                    "override_reply": _msg_cannot_change_address(order.order_id, order.status, language),
                    "reason": f"address_change_blocked_status_{order.status}",
                }
            if not (new_address and new_address.strip()):
                return {
                    "allowed_action": "none",
                    "action_status": "needs_address",
                    "requires_approval": False,
                    "override_reply": _msg_address_required(order.order_id, language),
                    "reason": "missing_new_shipping_address",
                }
            return {
                "allowed_action": "address_change",
                "action_status": "completed",
                "requires_approval": False,
                "override_reply": _msg_address_updated(order.order_id, new_address.strip(), language),
                "reason": "address_change_allowed_before_shipping",
            }

        if norm_intent == "refund_request":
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
            # If an active refund request already exists for this order, let webhook_processor
            # report its status (or attach newly uploaded damage photo) rather than re-gating.
            if has_existing_refund:
                return {
                    "allowed_action": "refund_request",
                    "action_status": "existing_refund",
                    "requires_approval": True,
                    "override_reply": None,
                    "reason": "existing_active_refund_request",
                }
            # Never refund unpaid Cash-on-Delivery orders that were never delivered
            if order.payment_method.upper() == "COD" and order.status != "delivered":
                return {
                    "allowed_action": "none",
                    "action_status": "blocked_by_policy",
                    "requires_approval": False,
                    "override_reply": _msg_cod_unpaid_no_refund(order.order_id, order.status, language),
                    "reason": "cod_unpaid_before_delivery",
                }
            # Cancelled prepaid orders require human ledger verification rather than blind auto-refund
            if order.status == "cancelled":
                return {
                    "allowed_action": "handover",
                    "action_status": "escalated",
                    "requires_approval": True,
                    "override_reply": _msg_cancelled_refund_review(order.order_id, language),
                    "reason": "cancelled_prepaid_order_requires_verification",
                }

            is_damage_claim = has_damage_photo or bool(DAMAGED_OR_EXPIRED_RE.search(message_text or ""))

            # GreenLeaf hard rule: food items cannot be returned unless damaged or expired
            if policy_rules.get("food_non_returnable") and not is_damage_claim:
                hours = int(policy_rules.get("damaged_report_hours", 24))
                return {
                    "allowed_action": "none",
                    "action_status": "blocked_by_policy",
                    "requires_approval": False,
                    "override_reply": _msg_food_non_returnable(order.order_id, hours, language),
                    "reason": "greenleaf_food_non_returnable",
                }

            # Enforce non-damaged return window when order_date and sent_at are known
            if not is_damage_claim and order.order_date and sent_at:
                days_since = (sent_at.date() - order.order_date).days
                is_dec_saree = (
                    tenant_slug == "aurora"
                    and "saree" in order.item.lower()
                    and bool(policy_rules.get("sarees_are_sale_in_december"))
                    and (order.order_date.month == 12 or sent_at.month == 12)
                )
                window_days = (
                    int(policy_rules.get("return_window_sale_days", 3))
                    if is_dec_saree
                    else int(policy_rules.get("return_window_regular_days", policy_rules.get("return_window_days", 10)))
                )
                # Allow generous grace of +3 days for delivery transit before strictly blocking non-damaged return
                if days_since > window_days + 3:
                    return {
                        "allowed_action": "none",
                        "action_status": "blocked_by_policy",
                        "requires_approval": False,
                        "override_reply": _msg_return_window_expired(order.order_id, window_days, language),
                        "reason": f"return_window_exceeded:{days_since}d>{window_days}d",
                    }

            # Check damage photo requirement (Aurora policy)
            photo_required = bool(policy_rules.get("photo_required_for_damage", False))
            if photo_required and not has_damage_photo:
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

            # If vision check ran and flagged low confidence, item mismatch, or no visible damage, force human approval
            vision_uncertain = damage_assessment is not None and (
                not damage_assessment.get("damage_detected", True)
                or not damage_assessment.get("item_matches_order", True)
                or float(damage_assessment.get("confidence", 1.0)) < 0.65
            )
            if order.total_bdt > auto_refund_limit_bdt or vision_uncertain:
                over_limit = order.total_bdt > auto_refund_limit_bdt
                reason = "amount_exceeds_auto_refund_limit" if over_limit else "vision_review_required"
                override = (
                    None
                    if over_limit
                    else _msg_vision_human_review(order.order_id, order.total_bdt, language)
                )
                return {
                    "allowed_action": "refund_request",
                    "action_status": "pending_approval",
                    "requires_approval": True,
                    "override_reply": override,
                    "reason": reason,
                }

            return {
                "allowed_action": "refund_request",
                "action_status": "auto_queued",
                "requires_approval": False,
                "override_reply": None,
                "reason": "auto_refund_within_limit",
            }

    if norm_intent == "handover":
        return {
            "allowed_action": "handover",
            "action_status": "escalated",
            "requires_approval": False,
            "override_reply": None,
            "reason": "customer_requested_handover",
        }

    return {
        "allowed_action": "order_lookup" if norm_intent == "order_lookup" and order is not None else "none",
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


def _msg_cancel_confirmed(order_id: str, payment_method: str, lang: str) -> str:
    pm = payment_method or "order"
    if lang == "bn":
        return f"আপনার {pm} অর্ডার {order_id} সফলভাবে বাতিল (cancelled) করা হয়েছে।"
    if lang == "banglish":
        return f"Apnar {pm} order {order_id} successfully cancel kora hoyeche."
    return f"Your {pm} order {order_id} has been cancelled as requested."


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


def _msg_address_required(order_id: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id}-এর জন্য নতুন ডেলিভারি ঠিকানাটি লিখে পাঠান, আমি এখনই আপডেট করে দেব।"
    if lang == "banglish":
        return f"Order {order_id} er jonno notun delivery address ta likhe pathan, ami ekhoni update kore debo."
    return f"Please share the full new delivery address for order {order_id} so I can update it before shipping."


def _msg_address_updated(order_id: str, new_address: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id}-এর ডেলিভারি ঠিকানা সফলভাবে '{new_address}'-এ আপডেট করা হয়েছে।"
    if lang == "banglish":
        return f"Order {order_id} er delivery address '{new_address}' e successfully update kora hoyeche."
    return f"Your shipping address for order {order_id} has been updated to '{new_address}'."


def _msg_cod_unpaid_no_refund(order_id: str, status: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} একটি ক্যাশ অন ডেলিভারি (COD) অর্ডার যা এখনো ডেলিভারি হয়নি (অবস্থা: {status}), তাই কোনো টাকা পরিশোধ করা হয়নি। আপনি চাইলে অর্ডারটি বাতিল করতে পারেন।"
    if lang == "banglish":
        return f"Order {order_id} ekta COD order ja ekhono deliver hoyni (status: {status}), tai kono taka pay kora hoyni. Apni chaile order ta cancel korte paren."
    return f"Order {order_id} is a Cash on Delivery (COD) order with status '{status}', so no payment has been collected yet. No refund is needed—let us know if you want to cancel it instead."


def _msg_cancelled_refund_review(order_id: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} ইতিমধ্যেই বাতিল অবস্থায় আছে। পূর্বের পেমেন্ট যাচাই করার জন্য আমি অনুরোধটি আমাদের মানব সাপোর্ট টিমের কাছে পাঠিয়েছি।"
    if lang == "banglish":
        return f"Order {order_id} already cancelled ache. Payment status verify korar jonno request ta human support team er kache pathano hoyeche."
    return f"Order {order_id} is already cancelled. I have forwarded this to a human specialist to verify payment status and ensure no duplicate refund occurs."


def _msg_food_non_returnable(order_id: str, hours: int, lang: str) -> str:
    if lang == "bn":
        return f"গ্রিনলিফের নীতিমালা অনুযায়ী খাদ্যপণ্য রিটার্ন করা যায় না। তবে অর্ডার {order_id}-এর পণ্য ক্ষতিগ্রস্ত বা মেয়াদোত্তীর্ণ হলে {hours} ঘণ্টার মধ্যে জানালে রিফান্ড দেওয়া হয়।"
    if lang == "banglish":
        return f"GreenLeaf policy onujayi food item return kora jay na. Tobe order {order_id} er product damaged ba expired hole {hours} ghontar moddhe janale refund deya hoy."
    return f"Under GreenLeaf policy, food items cannot be returned. Damaged or expired items for order {order_id} are refunded if reported within {hours} hours—please let us know if your item arrived damaged or expired."


def _msg_return_window_expired(order_id: str, window_days: int, lang: str) -> str:
    if lang == "bn":
        return f"দুঃখিত, অর্ডার {order_id} আমাদের {window_days} দিনের রিটার্ন সময়সীমা অতিক্রম করেছে। পণ্যটি ক্ষতিগ্রস্ত হলে ছবি পাঠান অথবা মানব প্রতিনিধির সাথে কথা বলুন।"
    if lang == "banglish":
        return f"Dukhito, order {order_id} amader {window_days} din er return window par hoye geche. Product damaged hole chobi pathan ba human agent er sathe kotha bolun."
    return f"Order {order_id} appears to be outside the {window_days}-day return window under current brand policy. If the item arrived damaged, please let us know or request a human agent."


def _msg_photo_required(order_id: str, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id}-এর ক্ষতিগ্রস্ত পণ্যের রিফান্ড বা এক্সচেঞ্জের জন্য অনুগ্রহ করে পণ্যের একটি স্পষ্ট ছবি পাঠান।"
    if lang == "banglish":
        return f"Order {order_id} er damaged item refund ba exchange er jonno doya kore product er ekta clear chobi pathan."
    return f"To process a damaged-item refund or exchange for {order_id}, please share a clear photo of the damaged item."


def _msg_vision_human_review(order_id: str, amount_bdt: int, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} (BDT {amount_bdt:,})-এর সংযুক্ত ছবিটি স্বয়ংক্রিয়ভাবে নিশ্চিত করা যায়নি, তাই রিফান্ডটি মানব পর্যালোচনার জন্য পাঠানো হয়েছে। আমাদের টিম যাচাই করে শীঘ্রই জানাবে।"
    if lang == "banglish":
        return f"Order {order_id} (BDT {amount_bdt:,}) er photo ta automated check e confirm kora jayni, tai refund ta human approval er jonno pathano hoyeche. Amader team review kore shighroi janabe."
    return f"The uploaded photo for order {order_id} (BDT {amount_bdt:,}) needs a quick human check before releasing the refund. It has been sent to our approval queue and an agent will follow up shortly."


def _msg_refund_approval_with_photo_note(order_id: str, amount_bdt: int, limit_bdt: int, lang: str) -> str:
    if lang == "bn":
        return f"অর্ডার {order_id} (BDT {amount_bdt:,}) রিফান্ডের অনুরোধটি মানব অনুমোদনের জন্য পাঠানো হয়েছে (BDT {limit_bdt:,}-এর বেশি)। দ্রুত নিষ্পত্তির জন্য ক্ষতিগ্রস্ত পণ্যের একটি ছবি সংযুক্ত করুন।"
    if lang == "banglish":
        return f"Order {order_id} (BDT {amount_bdt:,}) er refund request human approval er jonno pathano hoyeche (BDT {limit_bdt:,} er beshi). Fast verification er jonno damaged item er ekta chobi pathan."
    return f"Your refund request for {order_id} (BDT {amount_bdt:,}) has been queued for human approval since it exceeds BDT {limit_bdt:,}. Please also share a photo of the damaged item so our team can approve it faster."
