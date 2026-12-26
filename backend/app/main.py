from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.platform import router as platform_router
from app.api.tenants import router as tenants_router
from app.api.webhook import router as webhook_router
from app.core.config import settings
from app.core.logging import configure_logging


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    yield


app = FastAPI(
    title="BhoroshaDesk API",
    version="1.1.0",
    description="Multi-tenant, multi-branch AI support & crash-safe refund operations platform.",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https?://([a-z0-9-]+\.)?(localhost|bhoroshadesk\.musfiqdehan\.com)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    req_id = request.headers.get("X-Request-Id") or str(uuid4())
    response = await call_next(request)
    response.headers["X-Request-Id"] = req_id
    return response


app.include_router(health_router)
app.include_router(webhook_router)
app.include_router(auth_router)
app.include_router(platform_router)
app.include_router(tenants_router)
