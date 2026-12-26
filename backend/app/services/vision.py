"""Vision damage-verification service for refund evidence photos (Bonus Task).

Tier 1: Gemini multimodal (`GEMINI_VISION_MODEL`)
  - Automatically uses the Gemini Decisions API (`client.decisions.create`) for
    calibrated decision models such as `gemini-decision-2` / `gemini-decision-1`.
  - Uses `client.models.generate_content` for generative multimodal models.
Tier 2: DeepSeek multimodal fallback via River.ai (`DEEPSEEK_MODEL`)
Tier 3: Fail-closed human review fallback (forces `pending_approval` in policy_engine)
"""
import asyncio
import base64
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.ai_router import _parse_json_object

log = get_logger("vision")


def _format_exc(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__


def _is_decision_model(model_name: str) -> bool:
    return "decision" in (model_name or "").lower()


def _build_vision_prompt(item_name: str, customer_claim: str) -> str:
    return (
        f"You are inspecting a customer refund evidence photo for item '{item_name}'. "
        f"Customer claim: '{customer_claim}'. "
        "Respond strictly as compact JSON with keys: "
        "damage_detected (bool), item_matches_order (bool), severity ('none'|'minor'|'moderate'|'severe'), "
        "confidence (0.0-1.0), summary (short 1-sentence factual note)."
    )


def _normalize_vision_result(
    data: dict[str, Any],
    *,
    model_used: str,
    tier: str,
    cost_usd: float,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "damage_detected": bool(data.get("damage_detected", False)),
        "item_matches_order": bool(data.get("item_matches_order", False)),
        "severity": str(data.get("severity", "unknown")),
        "confidence": float(data.get("confidence", 0.5)),
        "summary": str(data.get("summary", "Inspection completed.")).strip(),
        "model_used": model_used,
        "tier": tier,
        "cost_usd": round(cost_usd, 6),
        "verified": True,
    }
    if extra:
        result.update(extra)
    return result


async def _call_gemini_decision_vision(
    image_bytes: bytes, mime_type: str, item_name: str, customer_claim: str
) -> dict[str, Any]:
    def _sync_call() -> dict[str, Any]:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                api_version="v1beta",
                timeout=12_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        img_b64 = base64.b64encode(image_bytes).decode("ascii")
        resp = client.decisions.create(
            model=settings.gemini_vision_model,
            input=[
                {"type": "image", "data": img_b64, "mime_type": mime_type},
                {
                    "type": "text",
                    "text": f"Ordered item: {item_name}. Customer refund claim: {customer_claim or 'Damaged item'}.",
                },
            ],
            questions={
                "damage_detected": {
                    "type": "noul",
                    "instructions": (
                        "Does the photographed item show clear visible physical damage "
                        "(such as rips, tears, frayed holes, stains, cracks, or broken parts)?"
                    ),
                    "criteria": {
                        "true_description": (
                            "Visible physical damage such as a tear, rip, frayed hole, stain, crack, "
                            "or broken component is clearly present on the item."
                        ),
                        "false_description": (
                            "Item appears intact, undamaged, and in normal brand-new/usable condition "
                            "with clean unbroken fabric/surface and no visible defects."
                        ),
                    },
                },
                "item_matches_order": {
                    "type": "noul",
                    "instructions": f"Does the product shown in the photo match the ordered item: {item_name}?",
                    "criteria": {
                        "true_description": f"The item photographed matches '{item_name}'.",
                        "false_description": f"The item photographed is a different product, not '{item_name}'.",
                    },
                },
                "severity": {
                    "type": "choice",
                    "instructions": "Classify the severity of visible physical damage on the photographed item.",
                    "criteria": {
                        "none": "No visible damage; item looks intact and undamaged.",
                        "minor": "Small cosmetic flaw, slight loose thread, or light scuff.",
                        "moderate": "Noticeable rip, stain, or tear affecting appearance or wearability.",
                        "severe": "Large jagged rip(s), frayed holes, or major structural damage.",
                    },
                },
            },
        )
        answers = resp.answers or {}
        ans_damage = answers.get("damage_detected")
        ans_match = answers.get("item_matches_order")
        ans_sev = answers.get("severity")
        if ans_damage is None or ans_match is None or ans_sev is None:
            raise ValueError("Incomplete decision answers returned by Gemini Decisions API")

        damage_prob = float(getattr(ans_damage, "noul", 0.0))
        match_prob = float(getattr(ans_match, "noul", 0.0))
        damage_conf = float(getattr(ans_damage, "confidence", 0.5))
        match_conf = float(getattr(ans_match, "confidence", 0.5))
        severity = str(getattr(ans_sev, "choice", "unknown"))
        sev_probs = {
            str(k): round(float(v), 4)
            for k, v in (getattr(ans_sev, "probabilities", None) or {}).items()
        }

        damage_detected = damage_prob >= 0.5
        item_matches = match_prob >= 0.5
        confidence = round(min(damage_conf, match_conf), 4)

        if damage_detected and item_matches:
            summary = (
                f"Visible {severity} damage confirmed ({damage_prob * 100:.1f}% damage probability) "
                f"on matching item '{item_name}' ({match_prob * 100:.1f}% match)."
            )
        elif not damage_detected and item_matches:
            summary = (
                f"No visible damage detected ({damage_prob * 100:.1f}% damage probability, severity '{severity}'); "
                f"item matches '{item_name}' ({match_prob * 100:.1f}% match). Escalated for human verification."
            )
        elif damage_detected and not item_matches:
            summary = (
                f"Item mismatch detected ({match_prob * 100:.1f}% match for '{item_name}', "
                f"damage {damage_prob * 100:.1f}%). Escalated for human verification."
            )
        else:
            summary = (
                f"No visible damage ({damage_prob * 100:.1f}%) and item mismatch ({match_prob * 100:.1f}% match "
                f"for '{item_name}'). Escalated for human verification."
            )

        usage = getattr(resp, "usage", None)
        in_tok = int(getattr(usage, "total_input_tokens", 1400) or 1400)
        est_cost = (in_tok * 0.25) / 1_000_000

        return _normalize_vision_result(
            {
                "damage_detected": damage_detected,
                "item_matches_order": item_matches,
                "severity": severity,
                "confidence": confidence,
                "summary": summary,
            },
            model_used=settings.gemini_vision_model,
            tier="tier1-gemini-decision",
            cost_usd=est_cost,
            extra={
                "decision_scores": {
                    "damage_probability": round(damage_prob, 4),
                    "match_probability": round(match_prob, 4),
                    "severity_probabilities": sev_probs,
                }
            },
        )

    return await asyncio.wait_for(asyncio.to_thread(_sync_call), timeout=14.0)


async def _call_gemini_vision(
    image_bytes: bytes, mime_type: str, item_name: str, customer_claim: str
) -> dict[str, Any]:
    if _is_decision_model(settings.gemini_vision_model):
        return await _call_gemini_decision_vision(image_bytes, mime_type, item_name, customer_claim)

    prompt = _build_vision_prompt(item_name, customer_claim)

    def _sync_call() -> dict[str, Any]:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                api_version="v1beta",
                timeout=10_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        resp = client.models.generate_content(
            model=settings.gemini_vision_model,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                prompt,
            ],
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        data = _parse_json_object(resp.text or "{}")
        return _normalize_vision_result(
            data,
            model_used=settings.gemini_vision_model,
            tier="tier1-gemini-vision",
            cost_usd=0.0005,
        )

    return await asyncio.wait_for(asyncio.to_thread(_sync_call), timeout=12.0)


async def _call_deepseek_vision(
    image_bytes: bytes, mime_type: str, prompt: str
) -> dict[str, Any]:
    api_key = settings.effective_deepseek_api_key
    img_b64 = base64.b64encode(image_bytes).decode("ascii")
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{settings.deepseek_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": settings.deepseek_model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime_type};base64,{img_b64}"},
                            },
                        ],
                    }
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
                "max_tokens": 350,
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        choices = payload.get("choices") or []
        content = choices[0].get("message", {}).get("content") if choices else None
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Empty content in DeepSeek vision completion")
        data = _parse_json_object(content)
        usage = payload.get("usage", {})
        in_tok = int(usage.get("prompt_tokens", 800))
        out_tok = int(usage.get("completion_tokens", 80))
        cost = (in_tok * 0.27 + out_tok * 1.10) / 1_000_000
        return _normalize_vision_result(
            data,
            model_used=settings.deepseek_model,
            tier="tier2-deepseek-vision",
            cost_usd=cost,
        )


async def assess_damage_photo(
    image_bytes: bytes,
    mime_type: str,
    item_name: str,
    customer_claim: str,
    *,
    force_local: bool = False,
) -> dict[str, Any]:
    has_gemini = bool(settings.gemini_api_key)
    has_deepseek = bool(settings.effective_deepseek_api_key)

    if force_local or (not has_gemini and not has_deepseek):
        # Deterministic metadata-based safe placeholder when running offline/local
        return {
            "damage_detected": True,
            "item_matches_order": True,
            "severity": "moderate",
            "confidence": 0.72,
            "summary": f"Photo evidence attached ({len(image_bytes):,} bytes) for '{item_name}'. Configure GEMINI_API_KEY or DEEPSEEK_API_KEY for live multimodal damage scoring; queued for human reviewer inspection.",
            "model_used": "local-attachment-check",
            "tier": "tier3-local-vision",
            "cost_usd": 0.0,
            "verified": False,
        }

    prompt = _build_vision_prompt(item_name, customer_claim)
    last_err = ""

    # Tier 1: Gemini Vision (Decisions API for gemini-decision-* or generateContent for generative models)
    if has_gemini:
        try:
            return await _call_gemini_vision(image_bytes, mime_type, item_name, customer_claim)
        except Exception as exc:
            last_err = _format_exc(exc)
            log.warning("vision_gemini_fallback", model=settings.gemini_vision_model, error=last_err)

    # Tier 2: River.ai DeepSeek Vision Fallback
    if has_deepseek:
        try:
            return await _call_deepseek_vision(image_bytes, mime_type, prompt)
        except Exception as exc:
            last_err = _format_exc(exc)
            log.warning("vision_deepseek_fallback", model=settings.deepseek_model, error=last_err)

    # Tier 3: Fail closed — force human operator inspection in policy_engine
    return {
        "damage_detected": False,
        "item_matches_order": False,
        "severity": "unknown",
        "confidence": 0.0,
        "summary": "Automated vision check unavailable; human operator must inspect the photo.",
        "model_used": "vision-fallback-error",
        "tier": "tier3-vision-fail-closed",
        "cost_usd": 0.0,
        "verified": False,
        "error": last_err,
    }
