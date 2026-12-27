import json
from typing import Any

from fastapi import APIRouter, File, Form, Header, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import (
    _get_tenant_by_id,
    extract_request_subdomain_slug,
    get_current_auth,
)
from app.services.webhook_processor import IncomingAttachment, WebhookPayload, process_webhook_event

router = APIRouter(tags=["webhook"])


class AttachmentIn(BaseModel):
    type: str  # image | audio
    mime: str = "application/octet-stream"
    filename: str = "upload"
    base64: str | None = None
    hint_text: str | None = None


class WebhookEventIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    event_id: str
    tenant: str
    from_phone: str = Field(alias="from")
    seq: int = 1
    sent_at: str | None = None
    text: str = ""
    attachments: list[AttachmentIn] = Field(default_factory=list)
    force_local: bool = False


async def _handle_json_webhook(
    body: WebhookEventIn,
    request: Request,
    x_signature: str | None,
) -> JSONResponse:
    raw_bytes = await request.body()
    attachments = [
        IncomingAttachment(
            type=a.type,
            mime=a.mime,
            filename=a.filename,
            data_base64=a.base64,
            hint_text=a.hint_text,
        )
        for a in body.attachments
    ]
    payload = WebhookPayload(
        event_id=body.event_id,
        tenant=body.tenant,
        from_phone=body.from_phone,
        seq=body.seq,
        sent_at=body.sent_at,
        text=body.text,
        attachments=attachments,
        force_local=body.force_local,
        raw_dict=body.model_dump(by_alias=True),
    )
    code, resp = await process_webhook_event(
        payload, raw_body=raw_bytes, signature_header=x_signature
    )
    return JSONResponse(status_code=code, content=resp)


@router.post("/webhook")
async def root_webhook(
    body: WebhookEventIn,
    request: Request,
    x_bhorosha_signature: str | None = Header(default=None, alias="X-Bhorosha-Signature"),
):
    """Assignment-compatible webhook accepting one line of events.jsonl (plus optional attachments)."""
    return await _handle_json_webhook(body, request, x_bhorosha_signature)


@router.post("/api/v1/webhooks/messages")
async def v1_webhook(
    body: WebhookEventIn,
    request: Request,
    x_bhorosha_signature: str | None = Header(default=None, alias="X-Bhorosha-Signature"),
):
    return await _handle_json_webhook(body, request, x_bhorosha_signature)


@router.post("/api/v1/webhooks/multipart")
async def v1_webhook_multipart(
    request: Request,
    authorization: str | None = Header(default=None),
    event_id: str = Form(...),
    tenant: str = Form(...),
    from_phone: str = Form(..., alias="from"),
    seq: int = Form(1),
    sent_at: str | None = Form(None),
    text: str = Form(""),
    voice_hint: str | None = Form(None),
    force_local: bool = Form(False),
    image: UploadFile | None = File(None),
    audio: UploadFile | None = File(None),
):
    """Accept text + optional damage photo and/or Bangla voice note via multipart/form-data."""
    normalized_tenant = tenant.lower().strip()
    subdomain_slug = extract_request_subdomain_slug(request)
    if subdomain_slug and normalized_tenant != subdomain_slug:
        return JSONResponse(
            status_code=403,
            content={
                "success": False,
                "error": {
                    "code": "CROSS_BRAND_FORBIDDEN",
                    "message": "Simulator requests on a brand subdomain are restricted to that brand.",
                },
            },
        )

    if authorization or request.cookies.get("bd_access_token"):
        auth = await get_current_auth(request, authorization)
        if not auth.is_platform_admin:
            assigned = await _get_tenant_by_id(auth.tenant_id) if auth.tenant_id else None
            if not assigned or normalized_tenant != assigned.slug:
                return JSONResponse(
                    status_code=403,
                    content={
                        "success": False,
                        "error": {
                            "code": "CROSS_BRAND_FORBIDDEN",
                            "message": "You can only simulate messages for your own brand.",
                        },
                    },
                )
    attachments: list[IncomingAttachment] = []
    if image is not None:
        img_bytes = await image.read()
        if img_bytes:
            attachments.append(
                IncomingAttachment(
                    type="image",
                    mime=image.content_type or "image/jpeg",
                    filename=image.filename or "damage.jpg",
                    data_bytes=img_bytes,
                )
            )
    if audio is not None:
        aud_bytes = await audio.read()
        if aud_bytes:
            attachments.append(
                IncomingAttachment(
                    type="audio",
                    mime=audio.content_type or "audio/ogg",
                    filename=audio.filename or "voice.ogg",
                    data_bytes=aud_bytes,
                    hint_text=voice_hint,
                )
            )

    payload = WebhookPayload(
        event_id=event_id,
        tenant=tenant,
        from_phone=from_phone,
        seq=seq,
        sent_at=sent_at,
        text=text,
        attachments=attachments,
        force_local=force_local,
        raw_dict=json.loads(
            json.dumps({"event_id": event_id, "tenant": tenant, "from": from_phone, "seq": seq, "text": text})
        ),
    )
    code, resp = await process_webhook_event(payload, skip_hmac=True)
    return JSONResponse(status_code=code, content=resp)


@router.get("/api/v1/public/plans")
async def public_plans(response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=600"
    return {
        "success": True,
        "data": [
            {
                "code": "starter",
                "name": "Starter Brand",
                "description": "Single brand launching safe Bangla, English & Banglish support.",
                "monthly_price_bdt": 4900,
                "monthly_price_usd": 45,
                "features": [
                    "1 Brand with RLS isolation",
                    "Up to 2 branches & 10,000 msgs/mo",
                    "Crash-safe idempotent refunds",
                    "Versioned policies without redeploy",
                    "3-tier AI fallback (Gemini → DeepSeek → Local)",
                ],
            },
            {
                "code": "group",
                "name": "Retail Group",
                "description": "Multi-brand retail operations with human approval & media checks.",
                "monthly_price_bdt": 19900,
                "monthly_price_usd": 179,
                "highlighted": True,
                "features": [
                    "Up to 10 Brands & 25 branches",
                    "100,000 msgs/mo included",
                    "Bangla/Banglish Voice STT (gemini-transcribe-1)",
                    "Vision damage check before refund approval",
                    "Full RBAC, feature matrix & alert dashboard",
                ],
            },
            {
                "code": "enterprise",
                "name": "Enterprise",
                "description": "200+ brands, 1M+ messages/day architecture with custom SLAs.",
                "monthly_price_bdt": 49900,
                "monthly_price_usd": 449,
                "features": [
                    "Unlimited brands & branches",
                    "Dedicated queue partitioning & read replicas",
                    "Automated red-team CI release gate",
                    "Cloudflare R2 dedicated bucket & SSO",
                    "HMAC webhook signing & compliance audit export",
                ],
            },
        ],
    }
