import httpx
import redis.asyncio as aioredis
from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import settings
from app.core.database import AsyncSessionLocal

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "bhoroshadesk-backend"}


@router.get("/readyz")
async def readyz():
    checks: dict[str, str] = {}
    healthy = True

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as exc:
        checks["postgres"] = f"error:{exc}"
        healthy = False

    try:
        r = aioredis.from_url(settings.redis_url, decode_responses=True)
        await r.ping()
        hb = await r.get("bhoroshadesk:worker:heartbeat")
        checks["redis"] = "ok"
        checks["worker"] = "ok" if hb else "starting"
        await r.aclose()
    except Exception as exc:
        checks["redis"] = f"error:{exc}"
        checks["worker"] = "unknown"
        healthy = False

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.mock_payments_url.rstrip('/')}/refunds")
            checks["mock_payments"] = "ok" if resp.status_code == 200 else f"http_{resp.status_code}"
    except Exception as exc:
        checks["mock_payments"] = f"degraded:{type(exc).__name__}"

    return {"status": "ready" if healthy else "degraded", "checks": checks}
