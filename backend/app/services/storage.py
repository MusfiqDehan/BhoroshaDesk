import hashlib
from pathlib import Path
from typing import Protocol
from uuid import uuid4

import boto3
from botocore.config import Config

from app.core.config import settings
from app.core.security import sign_storage_key


class StorageBackend(Protocol):
    backend_name: str

    def put_bytes(self, *, tenant_slug: str, media_type: str, filename: str, data: bytes, mime_type: str) -> tuple[str, str]:
        ...

    def get_bytes(self, storage_key: str) -> bytes:
        ...

    def presign_download(self, storage_key: str, ttl_sec: int = 900) -> str:
        ...


class LocalStorageBackend:
    backend_name = "local"

    def __init__(self, root_path: str | None = None) -> None:
        self.root = Path(root_path or settings.local_storage_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, storage_key: str) -> Path:
        candidate = (self.root / storage_key).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise ValueError("Invalid storage key path traversal attempt")
        return candidate

    def put_bytes(
        self, *, tenant_slug: str, media_type: str, filename: str, data: bytes, mime_type: str
    ) -> tuple[str, str]:
        safe_ext = Path(filename).suffix.lower() or (".ogg" if media_type == "audio" else ".jpg")
        key = f"tenants/{tenant_slug}/{media_type}/{uuid4().hex}{safe_ext}"
        dest = self._safe_path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        return key, digest

    def get_bytes(self, storage_key: str) -> bytes:
        return self._safe_path(storage_key).read_bytes()

    def presign_download(self, storage_key: str, ttl_sec: int = 900) -> str:
        token = sign_storage_key(storage_key, ttl_sec=ttl_sec)
        return f"{settings.public_base_url}/api/v1/media/file?key={storage_key}&token={token}"


class R2StorageBackend:
    """Cloudflare R2 S3-compatible private bucket storage."""

    backend_name = "r2"

    def __init__(self) -> None:
        self.bucket = settings.r2_bucket_name
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.r2_endpoint_url,
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name=settings.r2_region or "auto",
            config=Config(signature_version="s3v4"),
        )

    def put_bytes(
        self, *, tenant_slug: str, media_type: str, filename: str, data: bytes, mime_type: str
    ) -> tuple[str, str]:
        safe_ext = Path(filename).suffix.lower() or (".ogg" if media_type == "audio" else ".jpg")
        key = f"tenants/{tenant_slug}/{media_type}/{uuid4().hex}{safe_ext}"
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=mime_type,
        )
        digest = hashlib.sha256(data).hexdigest()
        return key, digest

    def get_bytes(self, storage_key: str) -> bytes:
        obj = self.client.get_object(Bucket=self.bucket, Key=storage_key)
        return obj["Body"].read()

    def presign_download(self, storage_key: str, ttl_sec: int = 900) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": storage_key},
            ExpiresIn=ttl_sec,
        )


def get_storage() -> StorageBackend:
    if (
        settings.storage_backend == "r2"
        and settings.r2_account_id
        and settings.r2_access_key_id
        and settings.r2_secret_access_key
    ):
        return R2StorageBackend()
    return LocalStorageBackend()
