from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi.responses import JSONResponse


def ok(
    data: Any = None,
    *,
    request_id: str | None = None,
    pagination: dict[str, Any] | None = None,
    status_code: int = 200,
) -> JSONResponse:
    meta: dict[str, Any] = {
        "request_id": request_id or str(uuid4()),
        "timestamp": datetime.now(UTC).isoformat(),
    }
    if pagination is not None:
        meta["pagination"] = pagination
    return JSONResponse(
        status_code=status_code,
        content={"success": True, "data": data, "meta": meta, "error": None},
    )


def err(
    code: str,
    message: str,
    *,
    status_code: int = 400,
    details: Any = None,
    request_id: str | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "data": None,
            "meta": {
                "request_id": request_id or str(uuid4()),
                "timestamp": datetime.now(UTC).isoformat(),
            },
            "error": {"code": code, "message": message, "details": details},
        },
    )
