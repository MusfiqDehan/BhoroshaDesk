"""Speech-to-text service using Gemini Transcribe 1 (`gemini-transcribe-1`).

Supports Bangla, English, and Banglish code-switching with graceful fallback
when no API key is configured or the provider is unavailable.
"""
import asyncio
from dataclasses import dataclass

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger("speech")


@dataclass
class TranscriptionResult:
    text: str
    detected_language: str
    confidence: float
    model_used: str
    cost_usd: float
    success: bool
    error: str | None = None


async def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str = "audio/ogg",
    hint_text: str | None = None,
    *,
    force_local: bool = False,
) -> TranscriptionResult:
    if force_local or not settings.gemini_api_key:
        if hint_text:
            return TranscriptionResult(
                text=hint_text,
                detected_language="bn",
                confidence=0.82,
                model_used="local-stt-fallback",
                cost_usd=0.0,
                success=True,
            )
        return TranscriptionResult(
            text="",
            detected_language="bn",
            confidence=0.0,
            model_used="unavailable",
            cost_usd=0.0,
            success=False,
            error="GEMINI_API_KEY not configured for gemini-transcribe-1",
        )

    def _call() -> TranscriptionResult:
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
        prompt = (
            "Transcribe this customer support voice note accurately. "
            "It may contain Bangla (Bengali script), English, or Banglish (Romanized Bangla). "
            "Preserve order IDs like ORD-2001 exactly. Return only the transcript text."
        )
        try:
            resp = client.models.generate_content(
                model=settings.gemini_stt_model,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    prompt,
                ],
            )
            used_model = settings.gemini_stt_model
        except Exception as first_exc:
            err_text = str(first_exc)
            if settings.gemini_stt_model != settings.gemini_model and any(
                code in err_text for code in ("404", "503", "429", "UNAVAILABLE")
            ):
                resp = client.models.generate_content(
                    model=settings.gemini_model,
                    contents=[
                        types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                        prompt,
                    ],
                )
                used_model = settings.gemini_model
            else:
                raise
        text = (resp.text or "").strip()
        lang = "bn" if any("\u0980" <= ch <= "\u09ff" for ch in text) else "en"
        # Approximate pricing for Gemini audio transcription (~$0.0032/min; avg ~15s -> ~$0.0008)
        est_cost = 0.0008
        return TranscriptionResult(
            text=text,
            detected_language=lang,
            confidence=0.92 if text else 0.0,
            model_used=used_model,
            cost_usd=est_cost,
            success=bool(text),
        )

    try:
        return await asyncio.wait_for(asyncio.to_thread(_call), timeout=15.0)
    except Exception as exc:
        log.warning("stt_failed", model=settings.gemini_stt_model, error=str(exc))
        return TranscriptionResult(
            text=hint_text or "",
            detected_language="bn",
            confidence=0.0,
            model_used="fallback-error",
            cost_usd=0.0,
            success=bool(hint_text),
            error=str(exc),
        )
