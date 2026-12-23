from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import select

from app.api.deps import AuthContext, get_current_auth, serialize_auth_me
from app.core.database import AsyncSessionLocal
from app.core.responses import err, ok
from app.core.security import create_token, decode_token, verify_password
from app.models import User

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


@router.post("/login")
async def login(body: LoginIn, response: Response):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            user = (
                await session.execute(select(User).where(User.email == body.email.lower().strip()))
            ).scalar_one_or_none()
            if not user or not user.is_active or not verify_password(body.password, user.password_hash):
                return err("INVALID_CREDENTIALS", "Incorrect email or password", status_code=401)

            user.last_login_at = datetime.now(UTC)
            access_token = create_token(str(user.id), token_type="access")
            refresh_token = create_token(str(user.id), token_type="refresh")

            from app.api.deps import _load_user_permissions

            role_codes, perms = await _load_user_permissions(session, user)
            is_plat = user.is_platform_user and ("platform_admin" in role_codes or "platform_ops" in role_codes)
            ctx = AuthContext(user=user, role_codes=role_codes, permissions=perms, is_platform_admin=is_plat, tenant_id=user.tenant_id)
            me = await serialize_auth_me(session, ctx)

    res = ok(
        {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            **me,
        }
    )
    res.set_cookie(
        key="bd_access_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        max_age=1800,
    )
    return res


@router.post("/refresh")
async def refresh(body: RefreshIn):
    try:
        payload = decode_token(body.refresh_token)
        if payload.get("type") != "refresh":
            raise ValueError("Not a refresh token")
        user_id = UUID(payload["sub"])
    except Exception:
        return err("INVALID_REFRESH", "Invalid or expired refresh token", status_code=401)

    async with AsyncSessionLocal() as session:
        user = await session.get(User, user_id)
        if not user or not user.is_active:
            return err("USER_INACTIVE", "User inactive or not found", status_code=401)
        access_token = create_token(str(user.id), token_type="access")
    res = ok({"access_token": access_token, "token_type": "bearer"})
    res.set_cookie(key="bd_access_token", value=access_token, httponly=True, samesite="lax", max_age=1800)
    return res


@router.post("/logout")
async def logout():
    res = ok({"logged_out": True})
    res.delete_cookie("bd_access_token")
    return res


@router.get("/me")
async def me(auth: Annotated[AuthContext, Depends(get_current_auth)]):
    async with AsyncSessionLocal() as session:
        data = await serialize_auth_me(session, auth)
    return ok(data)
