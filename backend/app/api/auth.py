from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    extract_request_subdomain_slug,
    get_current_auth,
    get_tenant_by_slug_exact,
    invalidate_auth_cache,
    serialize_auth_me,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.responses import err, ok
from app.core.security import create_token, decode_token, hash_token, verify_password
from app.models import RefreshToken, Tenant, User

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

ACCESS_COOKIE = "bd_access_token"
REFRESH_COOKIE = "bd_refresh_token"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str | None = None


class LogoutIn(BaseModel):
    refresh_token: str | None = None
    all_sessions: bool = False


def _set_auth_cookies(res, access_token: str, refresh_token: str) -> None:
    secure = settings.app_env == "production"
    res.set_cookie(
        key=ACCESS_COOKIE,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=settings.access_token_ttl_min * 60,
        path="/",
    )
    res.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=settings.refresh_token_ttl_days * 86400,
        path="/api/v1/auth",
    )


def _clear_auth_cookies(res) -> None:
    res.delete_cookie(ACCESS_COOKIE, path="/")
    res.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")


async def _issue_token_pair(
    session: AsyncSession,
    user: User,
    *,
    family_id: UUID,
    user_agent: str,
    ip_address: str,
) -> tuple[str, str, RefreshToken]:
    now = datetime.now(UTC)
    access_ttl = timedelta(minutes=settings.access_token_ttl_min)
    refresh_ttl = timedelta(days=settings.refresh_token_ttl_days)
    refresh_row_id = uuid4()

    access_token = create_token(
        str(user.id),
        token_type="access",
        jti=str(uuid4()),
        expires_delta=access_ttl,
    )
    refresh_token = create_token(
        str(user.id),
        token_type="refresh",
        jti=str(refresh_row_id),
        expires_delta=refresh_ttl,
    )
    row = RefreshToken(
        id=refresh_row_id,
        user_id=user.id,
        family_id=family_id,
        token_hash=hash_token(refresh_token),
        user_agent=user_agent[:255],
        ip_address=ip_address[:64],
        expires_at=now + refresh_ttl,
    )
    session.add(row)
    await session.flush()
    return access_token, refresh_token, row


def _client_meta(request: Request) -> tuple[str, str]:
    ua = request.headers.get("user-agent", "")
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",", 1)[0].strip() if forwarded else (request.client.host if request.client else "")
    return ua, ip


@router.get("/tenant-context")
async def tenant_context(request: Request):
    """Return public brand metadata when accessed via a brand sub-subdomain."""
    sub = extract_request_subdomain_slug(request)
    if not sub:
        return ok(
            {
                "is_brand_subdomain": False,
                "requested_slug": None,
                "exists": False,
                "tenant": None,
            }
        )
    tenant = await get_tenant_by_slug_exact(sub)
    if not tenant:
        return ok(
            {
                "is_brand_subdomain": True,
                "requested_slug": sub,
                "exists": False,
                "tenant": None,
            }
        )
    return ok(
        {
            "is_brand_subdomain": True,
            "requested_slug": sub,
            "exists": True,
            "tenant": {
                "slug": tenant.slug,
                "name": tenant.name,
                "subdomain": tenant.subdomain,
                "status": tenant.status,
            },
        }
    )


@router.post("/login")
async def login(body: LoginIn, request: Request):
    ua, ip = _client_meta(request)
    subdomain_slug = extract_request_subdomain_slug(request)

    async with AsyncSessionLocal() as session:
        async with session.begin():
            sub_tenant: Tenant | None = None
            if subdomain_slug:
                sub_tenant = (
                    await session.execute(select(Tenant).where(Tenant.slug == subdomain_slug))
                ).scalar_one_or_none()
                if not sub_tenant:
                    return err(
                        "BRAND_NOT_FOUND",
                        f"Unknown brand workspace '{subdomain_slug}'",
                        status_code=404,
                    )

            user = (
                await session.execute(select(User).where(User.email == body.email.lower().strip()))
            ).scalar_one_or_none()
            if not user or not user.is_active or not verify_password(body.password, user.password_hash):
                return err("INVALID_CREDENTIALS", "Incorrect email or password", status_code=401)

            if sub_tenant is not None and (user.is_platform_user or user.tenant_id != sub_tenant.id):
                return err(
                    "BRAND_SUBDOMAIN_MISMATCH",
                    f"This portal is restricted to {sub_tenant.name} users. Please sign in on your own workspace domain.",
                    status_code=403,
                )

            user.last_login_at = datetime.now(UTC)
            access_token, refresh_token, _row = await _issue_token_pair(
                session, user, family_id=uuid4(), user_agent=ua, ip_address=ip
            )

            from app.api.deps import _load_user_permissions

            role_codes, perms = await _load_user_permissions(session, user)
            is_plat = user.is_platform_user and ("platform_admin" in role_codes or "platform_ops" in role_codes)
            ctx = AuthContext(
                user=user,
                role_codes=role_codes,
                permissions=perms,
                is_platform_admin=is_plat,
                tenant_id=user.tenant_id,
            )
            me = await serialize_auth_me(session, ctx)

    res = ok(
        {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": settings.access_token_ttl_min * 60,
            "refresh_expires_in": settings.refresh_token_ttl_days * 86400,
            **me,
        }
    )
    _set_auth_cookies(res, access_token, refresh_token)
    return res


@router.post("/refresh")
async def refresh(request: Request, body: RefreshIn | None = Body(default=None)):
    raw_token = (body.refresh_token if body and body.refresh_token else None) or request.cookies.get(REFRESH_COOKIE)
    if not raw_token:
        res = err("INVALID_REFRESH", "Refresh token missing", status_code=401)
        _clear_auth_cookies(res)
        return res

    try:
        payload = decode_token(raw_token)
        if payload.get("type") != "refresh":
            raise ValueError("Not a refresh token")
        user_id = UUID(payload["sub"])
    except Exception:
        res = err("INVALID_REFRESH", "Invalid or expired refresh token", status_code=401)
        _clear_auth_cookies(res)
        return res

    ua, ip = _client_meta(request)
    subdomain_slug = extract_request_subdomain_slug(request)
    token_digest = hash_token(raw_token)
    now = datetime.now(UTC)

    error_resp = None
    access_token = ""
    new_refresh_token = ""

    async with AsyncSessionLocal() as session:
        async with session.begin():
            sub_tenant: Tenant | None = None
            if subdomain_slug:
                sub_tenant = (
                    await session.execute(select(Tenant).where(Tenant.slug == subdomain_slug))
                ).scalar_one_or_none()
                if not sub_tenant:
                    error_resp = err(
                        "BRAND_NOT_FOUND",
                        f"Unknown brand workspace '{subdomain_slug}'",
                        status_code=404,
                    )

            if error_resp is None:
                row = (
                    await session.execute(
                        select(RefreshToken).where(RefreshToken.token_hash == token_digest).with_for_update()
                    )
                ).scalar_one_or_none()

                if not row or row.user_id != user_id:
                    error_resp = err("INVALID_REFRESH", "Invalid refresh token", status_code=401)
                elif row.revoked_at is not None:
                    # Replay/reuse detection: revoke entire token family immediately
                    await session.execute(
                        update(RefreshToken)
                        .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
                        .values(revoked_at=now)
                    )
                    error_resp = err(
                        "REFRESH_REUSED",
                        "Refresh token reuse detected. Session revoked.",
                        status_code=401,
                    )
                elif row.expires_at <= now:
                    row.revoked_at = now
                    error_resp = err("INVALID_REFRESH", "Refresh token expired", status_code=401)
                else:
                    user = await session.get(User, user_id)
                    if not user or not user.is_active:
                        row.revoked_at = now
                        error_resp = err("USER_INACTIVE", "User inactive or not found", status_code=401)
                    elif sub_tenant is not None and (user.is_platform_user or user.tenant_id != sub_tenant.id):
                        error_resp = err(
                            "BRAND_SUBDOMAIN_MISMATCH",
                            f"This portal is restricted to {sub_tenant.name} users.",
                            status_code=403,
                        )
                    else:
                        access_token, new_refresh_token, new_row = await _issue_token_pair(
                            session,
                            user,
                            family_id=row.family_id,
                            user_agent=ua or row.user_agent,
                            ip_address=ip or row.ip_address,
                        )
                        row.revoked_at = now
                        row.replaced_by_id = new_row.id

    if error_resp is not None:
        _clear_auth_cookies(error_resp)
        return error_resp

    res = ok(
        {
            "access_token": access_token,
            "refresh_token": new_refresh_token,
            "token_type": "bearer",
            "expires_in": settings.access_token_ttl_min * 60,
            "refresh_expires_in": settings.refresh_token_ttl_days * 86400,
        }
    )
    _set_auth_cookies(res, access_token, new_refresh_token)
    return res


@router.post("/logout")
async def logout(request: Request, body: LogoutIn | None = Body(default=None)):
    raw_token = (body.refresh_token if body and body.refresh_token else None) or request.cookies.get(REFRESH_COOKIE)
    all_sessions = bool(body and body.all_sessions)
    now = datetime.now(UTC)

    if raw_token:
        digest = hash_token(raw_token)
        async with AsyncSessionLocal() as session:
            async with session.begin():
                row = (
                    await session.execute(select(RefreshToken).where(RefreshToken.token_hash == digest))
                ).scalar_one_or_none()
                if row:
                    invalidate_auth_cache(row.user_id)
                    if all_sessions:
                        await session.execute(
                            update(RefreshToken)
                            .where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))
                            .values(revoked_at=now)
                        )
                    else:
                        await session.execute(
                            update(RefreshToken)
                            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
                            .values(revoked_at=now)
                        )

    res = ok({"logged_out": True})
    _clear_auth_cookies(res)
    return res


@router.get("/me")
async def me(auth: Annotated[AuthContext, Depends(get_current_auth)]):
    async with AsyncSessionLocal() as session:
        data = await serialize_auth_me(session, auth)
    return ok(data)
