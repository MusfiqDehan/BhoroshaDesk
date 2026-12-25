import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

ph = PasswordHasher()


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return ph.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def create_token(
    subject: str,
    *,
    token_type: str = "access",
    jti: str | None = None,
    extra: dict[str, Any] | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    now = datetime.now(UTC)
    if expires_delta is None:
        expires_delta = (
            timedelta(minutes=settings.access_token_ttl_min)
            if token_type == "access"
            else timedelta(days=settings.refresh_token_ttl_days)
        )
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if jti:
        payload["jti"] = jti
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def sign_storage_key(storage_key: str, ttl_sec: int = 900) -> str:
    exp = int((datetime.now(UTC) + timedelta(seconds=ttl_sec)).timestamp())
    msg = f"{storage_key}:{exp}".encode()
    sig = hmac.new(settings.jwt_secret.encode(), msg, hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def verify_storage_signature(storage_key: str, token: str) -> bool:
    try:
        exp_str, sig = token.split(".", 1)
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(datetime.now(UTC).timestamp()):
        return False
    expected = hmac.new(settings.jwt_secret.encode(), f"{storage_key}:{exp}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def verify_webhook_hmac(secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    if not signature_header:
        return False
    cleaned = signature_header.removeprefix("sha256=").strip()
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, cleaned)


def refund_idempotency_key(tenant_id: str, order_id: str, version: str = "v1") -> str:
    return hashlib.sha256(f"{tenant_id}:{order_id}:refund:{version}".encode()).hexdigest()


def short_hash(value: str, length: int = 12) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:length]
