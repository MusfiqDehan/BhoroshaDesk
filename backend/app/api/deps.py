import os
import time
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urlparse
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import decode_token
from app.models import Permission, Role, RolePermission, Tenant, User, UserRole
from app.services.features import resolve_tenant_features


@dataclass
class AuthContext:
    user: User
    role_codes: list[str]
    permissions: set[str]
    is_platform_admin: bool
    tenant_id: UUID | None


# Lightweight short-TTL in-process caches (disabled in test env) to avoid opening
# 2 extra DB sessions on every authenticated API request.
_AUTH_CACHE_TTL = 10.0
_TENANT_CACHE_TTL = 15.0
_auth_cache: dict[UUID, tuple[float, AuthContext]] = {}
_tenant_by_slug_cache: dict[str, tuple[float, Tenant]] = {}
_tenant_by_id_cache: dict[UUID, tuple[float, Tenant]] = {}


def invalidate_auth_cache(user_id: UUID | None = None) -> None:
    if user_id is None:
        _auth_cache.clear()
    else:
        _auth_cache.pop(user_id, None)


def invalidate_tenant_cache(tenant_id: UUID | None = None, slug: str | None = None) -> None:
    if tenant_id is None and slug is None:
        _tenant_by_slug_cache.clear()
        _tenant_by_id_cache.clear()
        return
    if tenant_id is not None:
        cached = _tenant_by_id_cache.pop(tenant_id, None)
        if cached:
            _tenant_by_slug_cache.pop(cached[1].slug, None)
    if slug is not None:
        cached = _tenant_by_slug_cache.pop(slug.lower().strip(), None)
        if cached:
            _tenant_by_id_cache.pop(cached[1].id, None)


def _use_cache() -> bool:
    return settings.app_env != "test" and not os.environ.get("PYTEST_CURRENT_TEST")


async def _load_user_permissions(session: AsyncSession, user: User) -> tuple[list[str], set[str]]:
    rows = (
        await session.execute(
            select(Role.code, Permission.code)
            .join(UserRole, UserRole.role_id == Role.id)
            .outerjoin(RolePermission, RolePermission.role_id == Role.id)
            .outerjoin(Permission, Permission.id == RolePermission.permission_id)
            .where(UserRole.user_id == user.id)
        )
    ).all()
    role_codes = sorted({r[0] for r in rows})
    perms = {r[1] for r in rows if r[1] is not None}
    return role_codes, perms


async def get_current_auth(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> AuthContext:
    token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    elif request.cookies.get("bd_access_token"):
        token = request.cookies.get("bd_access_token")

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise ValueError("Invalid token type")
        user_id = UUID(payload["sub"])
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc

    now = time.monotonic()
    ctx: AuthContext | None = None
    if _use_cache():
        hit = _auth_cache.get(user_id)
        if hit and (now - hit[0]) < _AUTH_CACHE_TTL:
            ctx = hit[1]

    if ctx is None:
        async with AsyncSessionLocal() as session:
            user = await session.get(User, user_id)
            if not user or not user.is_active:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")
            role_codes, perms = await _load_user_permissions(session, user)
            is_plat = user.is_platform_user and ("platform_admin" in role_codes or "platform_ops" in role_codes)
            ctx = AuthContext(
                user=user,
                role_codes=role_codes,
                permissions=perms,
                is_platform_admin=is_plat,
                tenant_id=user.tenant_id,
            )
            if _use_cache():
                _auth_cache[user_id] = (now, ctx)

    # Enforce strict brand sub-subdomain isolation: only that brand's users may authenticate on its subdomain.
    subdomain_slug = extract_request_subdomain_slug(request)
    if subdomain_slug:
        sub_tenant = await get_tenant_by_slug_exact(subdomain_slug)
        if not sub_tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown brand workspace '{subdomain_slug}'",
            )
        if ctx.user.is_platform_user or ctx.is_platform_admin or ctx.tenant_id != sub_tenant.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This portal is restricted to {sub_tenant.name} users.",
            )

    return ctx


def require_permission(perm_code: str):
    async def _checker(auth: Annotated[AuthContext, Depends(get_current_auth)]) -> AuthContext:
        if "platform_admin" in auth.role_codes or perm_code in auth.permissions:
            return auth
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing required permission: {perm_code}",
        )

    return _checker


def require_platform_user():
    async def _checker(auth: Annotated[AuthContext, Depends(get_current_auth)]) -> AuthContext:
        if auth.is_platform_admin:
            return auth
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access required",
        )

    return _checker


def extract_subdomain_slug(host: str | None) -> str | None:
    if not host:
        return None
    hostname = host.split(":", 1)[0].lower().strip().rstrip(".")
    root_domains = {d for d in ("localhost", "bhoroshadesk.musfiqdehan.com", settings.root_domain.lower().strip()) if d}
    if hostname in ("127.0.0.1", *root_domains):
        return None
    for root in sorted(root_domains, key=len, reverse=True):
        suffix = f".{root}"
        if hostname.endswith(suffix):
            sub = hostname[: -len(suffix)]
            if sub and "." not in sub and sub not in ("www", "api"):
                return sub
    return None


def extract_request_subdomain_slug(request: Request) -> str | None:
    """Resolve brand sub-subdomain from Host, X-Forwarded-Host, Origin, or Referer."""
    for raw_host in (
        request.headers.get("host"),
        request.headers.get("x-forwarded-host"),
    ):
        slug = extract_subdomain_slug(raw_host)
        if slug:
            return slug
    for url_header in (
        request.headers.get("origin"),
        request.headers.get("referer"),
    ):
        if url_header:
            parsed = urlparse(url_header)
            slug = extract_subdomain_slug(parsed.hostname)
            if slug:
                return slug
    return None


async def get_tenant_by_slug_exact(slug: str) -> Tenant | None:
    key = slug.lower().strip()
    now = time.monotonic()
    if _use_cache():
        hit = _tenant_by_slug_cache.get(key)
        if hit and (now - hit[0]) < _TENANT_CACHE_TTL:
            return hit[1]
    async with AsyncSessionLocal() as session:
        tenant = (
            await session.execute(select(Tenant).where(Tenant.slug == key))
        ).scalar_one_or_none()
        if tenant and _use_cache():
            _tenant_by_id_cache[tenant.id] = (now, tenant)
            _tenant_by_slug_cache[tenant.slug] = (now, tenant)
        return tenant


async def _get_tenant_by_id(tenant_id: UUID) -> Tenant | None:
    now = time.monotonic()
    if _use_cache():
        hit = _tenant_by_id_cache.get(tenant_id)
        if hit and (now - hit[0]) < _TENANT_CACHE_TTL:
            return hit[1]
    async with AsyncSessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if tenant and _use_cache():
            _tenant_by_id_cache[tenant.id] = (now, tenant)
            _tenant_by_slug_cache[tenant.slug] = (now, tenant)
        return tenant


async def _get_tenant_by_slug(slug: str) -> Tenant | None:
    key = slug.lower().strip()
    now = time.monotonic()
    if _use_cache():
        hit = _tenant_by_slug_cache.get(key)
        if hit and (now - hit[0]) < _TENANT_CACHE_TTL:
            return hit[1]
    async with AsyncSessionLocal() as session:
        tenant = (
            await session.execute(select(Tenant).where(Tenant.slug == key))
        ).scalar_one_or_none()
        if not tenant:
            tenant = (await session.execute(select(Tenant).order_by(Tenant.slug.asc()).limit(1))).scalar_one_or_none()
        if tenant and _use_cache():
            _tenant_by_id_cache[tenant.id] = (now, tenant)
            _tenant_by_slug_cache[tenant.slug] = (now, tenant)
        return tenant


async def resolve_current_tenant(
    request: Request,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    x_tenant_slug: Annotated[str | None, Header(alias="X-Tenant-Slug")] = None,
) -> Tenant:
    # Tenant-scoped users are strictly locked to their own brand!
    if not auth.is_platform_admin:
        if not auth.tenant_id:
            raise HTTPException(status_code=403, detail="No brand assigned to this user")
        tenant = await _get_tenant_by_id(auth.tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="Assigned tenant not found")
        if x_tenant_slug and x_tenant_slug.lower() != tenant.slug:
            raise HTTPException(status_code=403, detail="Cross-tenant access denied")
        return tenant

    # Platform admins can target any tenant via header, subdomain, or default to aurora
    slug = x_tenant_slug or extract_subdomain_slug(request.headers.get("host")) or "aurora"
    tenant = await _get_tenant_by_slug(slug)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant


async def serialize_auth_me(session: AsyncSession, auth: AuthContext) -> dict:
    tenant_info = None
    features = {}
    if auth.tenant_id:
        t = await session.get(Tenant, auth.tenant_id)
        if t:
            tenant_info = {
                "id": str(t.id),
                "slug": t.slug,
                "name": t.name,
                "subdomain": t.subdomain,
                "auto_refund_limit_bdt": t.auto_refund_limit_bdt,
            }
            features = await resolve_tenant_features(session, t, auth.permissions)

    accessible_tenants = []
    if auth.is_platform_admin:
        rows = (await session.execute(select(Tenant).order_by(Tenant.slug.asc()))).scalars().all()
        accessible_tenants = [
            {"id": str(t.id), "slug": t.slug, "name": t.name, "status": t.status, "subdomain": t.subdomain}
            for t in rows
        ]
    elif tenant_info:
        accessible_tenants = [tenant_info]

    return {
        "user": {
            "id": str(auth.user.id),
            "email": auth.user.email,
            "full_name": auth.user.full_name,
            "is_platform_user": auth.user.is_platform_user,
            "is_platform_admin": auth.is_platform_admin,
            "tenant_id": str(auth.tenant_id) if auth.tenant_id else None,
            "branch_ids": auth.user.branch_ids or [],
        },
        "roles": auth.role_codes,
        "permissions": sorted(auth.permissions),
        "tenant": tenant_info,
        "accessible_tenants": accessible_tenants,
        "features": features,
    }
