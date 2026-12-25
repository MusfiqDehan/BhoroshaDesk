"""Reusable bidirectional keyset cursor pagination for SQLAlchemy 2.0 async queries."""
import base64
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

Direction = Literal["next", "prev"]
SortDir = Literal["asc", "desc"]
SortSpec = tuple[Any, SortDir, Callable[[Any], Any]]


class InvalidCursorError(ValueError):
    """Raised when a client supplies a malformed or incompatible pagination cursor."""


def _encode_value(val: Any) -> dict[str, Any]:
    if val is None:
        return {"t": "none", "v": None}
    if isinstance(val, bool):
        return {"t": "bool", "v": val}
    if isinstance(val, datetime):
        return {"t": "dt", "v": val.isoformat()}
    if isinstance(val, UUID):
        return {"t": "uuid", "v": str(val)}
    if isinstance(val, int):
        return {"t": "int", "v": val}
    return {"t": "str", "v": str(val)}


def _decode_value(entry: Any) -> Any:
    if not isinstance(entry, dict) or "t" not in entry or "v" not in entry:
        raise InvalidCursorError("Malformed cursor entry")
    kind = entry["t"]
    raw = entry["v"]
    try:
        if kind == "none":
            return None
        if kind == "bool":
            if not isinstance(raw, bool):
                raise ValueError("Expected bool")
            return raw
        if kind == "dt":
            return datetime.fromisoformat(str(raw))
        if kind == "uuid":
            return UUID(str(raw))
        if kind == "int":
            if isinstance(raw, bool) or not isinstance(raw, int):
                raise ValueError("Expected int")
            return raw
        if kind == "str":
            return str(raw)
    except Exception as exc:
        raise InvalidCursorError(f"Invalid cursor value for type '{kind}'") from exc
    raise InvalidCursorError(f"Unsupported cursor value type '{kind}'")


def encode_cursor(values: list[Any]) -> str:
    payload = [_encode_value(v) for v in values]
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(token: str, expected_len: int) -> list[Any]:
    if not token or not isinstance(token, str):
        raise InvalidCursorError("Empty cursor")
    padded = token + "=" * (-len(token) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise InvalidCursorError("Cursor is not valid base64url JSON") from exc
    if not isinstance(data, list) or len(data) != expected_len:
        raise InvalidCursorError("Cursor shape does not match endpoint sort order")
    return [_decode_value(item) for item in data]


def build_keyset_condition(
    sort_specs: list[SortSpec],
    cursor_values: list[Any],
    *,
    reverse: bool = False,
):
    """Construct lexicographical keyset predicate supporting mixed ASC/DESC columns."""
    clauses = []
    for i, (col, direction, _getter) in enumerate(sort_specs):
        val = cursor_values[i]
        eff_dir = ("desc" if direction == "asc" else "asc") if reverse else direction
        cmp_expr = col > val if eff_dir == "asc" else col < val
        if i == 0:
            clauses.append(cmp_expr)
        else:
            eq_prefix = [sort_specs[j][0] == cursor_values[j] for j in range(i)]
            clauses.append(and_(*eq_prefix, cmp_expr))
    return or_(*clauses)


async def paginate_scalars(
    session: AsyncSession,
    base_stmt: Select,
    sort_specs: list[SortSpec],
    *,
    limit: int = 10,
    cursor: str | None = None,
    direction: Direction = "next",
    extra_meta: dict[str, Any] | None = None,
) -> tuple[list[Any], dict[str, Any]]:
    """Run bidirectional keyset pagination and return (page_items, pagination_meta)."""
    clamped_limit = max(1, min(limit, 100))
    total = int((await session.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0)

    is_prev = direction == "prev"
    stmt = base_stmt
    if cursor:
        cursor_vals = decode_cursor(cursor, len(sort_specs))
        stmt = stmt.where(build_keyset_condition(sort_specs, cursor_vals, reverse=is_prev))

    order_clauses = []
    for col, sort_dir, _getter in sort_specs:
        eff_dir = ("desc" if sort_dir == "asc" else "asc") if is_prev else sort_dir
        order_clauses.append(col.asc() if eff_dir == "asc" else col.desc())

    rows = list((await session.execute(stmt.order_by(*order_clauses).limit(clamped_limit + 1))).scalars().all())
    has_extra = len(rows) > clamped_limit
    page_rows = rows[:clamped_limit]
    if is_prev:
        page_rows.reverse()

    if not cursor:
        has_prev = False
        has_next = has_extra
    elif is_prev:
        has_prev = has_extra
        has_next = bool(page_rows)
    else:
        has_prev = bool(page_rows)
        has_next = has_extra

    next_cursor = (
        encode_cursor([getter(page_rows[-1]) for _col, _dir, getter in sort_specs])
        if (has_next and page_rows)
        else None
    )
    prev_cursor = (
        encode_cursor([getter(page_rows[0]) for _col, _dir, getter in sort_specs])
        if (has_prev and page_rows)
        else None
    )

    meta: dict[str, Any] = {
        "limit": clamped_limit,
        "count": len(page_rows),
        "total": total,
        "has_next": has_next,
        "has_prev": has_prev,
        "next_cursor": next_cursor,
        "prev_cursor": prev_cursor,
    }
    if extra_meta:
        meta.update(extra_meta)
    return page_rows, meta
