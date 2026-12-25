"""Tests for rotating refresh token lifecycle and bidirectional cursor pagination across all 13 endpoints."""
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import create_token, hash_token
from app.main import app
from app.models import RefreshToken


@pytest.mark.asyncio
async def test_refresh_token_rotation_reuse_detection_and_logout():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Login issues access + refresh tokens and stores hashed token in DB
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@bhoroshadesk.com", "password": "Bhorosha@2026!"},
        )
        assert login_res.status_code == 200
        data = login_res.json()["data"]
        access_1 = data["access_token"]
        refresh_1 = data["refresh_token"]
        assert access_1 and refresh_1
        assert data["expires_in"] > 0
        assert data["refresh_expires_in"] > 0

        async with AsyncSessionLocal() as session:
            row = (
                await session.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_1)))
            ).scalar_one_or_none()
            assert row is not None
            assert row.token_hash != refresh_1
            assert row.revoked_at is None
            family_id = row.family_id

        # 2. Expired access token fails with 401
        expired_access = create_token(
            data["user"]["id"],
            token_type="access",
            expires_delta=timedelta(seconds=-10),
        )
        exp_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_access}"})
        assert exp_res.status_code == 401

        # 3. Refresh rotates refresh_1 -> (access_2, refresh_2)
        ref_res = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
        assert ref_res.status_code == 200
        r_data = ref_res.json()["data"]
        access_2 = r_data["access_token"]
        refresh_2 = r_data["refresh_token"]
        assert refresh_2 != refresh_1

        me_ok = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_2}"})
        assert me_ok.status_code == 200

        # 4. Cookie-only refresh works without body using rotated cookie
        ref_cookie = await client.post("/api/v1/auth/refresh")
        assert ref_cookie.status_code == 200
        refresh_3 = ref_cookie.json()["data"]["refresh_token"]
        assert refresh_3 != refresh_2

        # 5. Replay attack: reusing revoked refresh_1 returns 401 REFRESH_REUSED and revokes entire family
        reuse_res = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
        assert reuse_res.status_code == 401
        assert reuse_res.json()["error"]["code"] == "REFRESH_REUSED"

        # Newest token refresh_3 in the same family is now revoked too
        revoked_res = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_3})
        assert revoked_res.status_code == 401

        async with AsyncSessionLocal() as session:
            fam_rows = (
                await session.execute(select(RefreshToken).where(RefreshToken.family_id == family_id))
            ).scalars().all()
            assert fam_rows and all(r.revoked_at is not None for r in fam_rows)

        # 6. Fresh login -> logout revokes refresh token so subsequent refresh fails
        login_2 = await client.post(
            "/api/v1/auth/login",
            json={"email": "aurora@bhoroshadesk.com", "password": "Aurora@2026!"},
        )
        assert login_2.status_code == 200
        rt_logout = login_2.json()["data"]["refresh_token"]

        out_res = await client.post("/api/v1/auth/logout", json={"refresh_token": rt_logout})
        assert out_res.status_code == 200

        after_out = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt_logout})
        assert after_out.status_code == 401


@pytest.mark.asyncio
async def test_orders_bidirectional_cursor_pagination_and_filters():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "aurora@bhoroshadesk.com", "password": "Aurora@2026!"},
        )
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

        # Page 1 (limit=10)
        p1 = await client.get("/api/v1/tenants/current/orders?limit=10", headers=headers)
        assert p1.status_code == 200
        p1_json = p1.json()
        p1_orders = p1_json["data"]["orders"]
        p1_meta = p1_json["meta"]["pagination"]
        assert p1_meta["limit"] == 10
        assert p1_meta["count"] == 10
        assert p1_meta["total"] >= 20
        assert p1_meta["has_prev"] is False
        assert p1_meta["has_next"] is True
        assert p1_meta["next_cursor"]

        p1_ids = [o["id"] for o in p1_orders]

        # Page 2 via next_cursor (disjoint from page 1)
        p2 = await client.get(
            f"/api/v1/tenants/current/orders?limit=10&cursor={p1_meta['next_cursor']}&direction=next",
            headers=headers,
        )
        assert p2.status_code == 200
        p2_json = p2.json()
        p2_ids = [o["id"] for o in p2_json["data"]["orders"]]
        p2_meta = p2_json["meta"]["pagination"]
        assert p2_meta["has_prev"] is True
        assert p2_meta["prev_cursor"]
        assert set(p1_ids).isdisjoint(set(p2_ids))

        # Back to Page 1 via prev_cursor (exact same IDs and order)
        back = await client.get(
            f"/api/v1/tenants/current/orders?limit=10&cursor={p2_meta['prev_cursor']}&direction=prev",
            headers=headers,
        )
        assert back.status_code == 200
        back_ids = [o["id"] for o in back.json()["data"]["orders"]]
        assert back_ids == p1_ids
        assert back.json()["meta"]["pagination"]["has_prev"] is False

        # Search narrows results
        first_oid = p1_orders[0]["order_id"]
        srch = await client.get(f"/api/v1/tenants/current/orders?limit=10&q={first_oid}", headers=headers)
        assert srch.status_code == 200
        assert any(o["order_id"] == first_oid for o in srch.json()["data"]["orders"])
        assert srch.json()["meta"]["pagination"]["total"] < p1_meta["total"]

        # Quality filter
        flt = await client.get("/api/v1/tenants/current/orders?limit=10&quality=clean", headers=headers)
        assert flt.status_code == 200
        assert all(o["data_quality_status"] == "clean" for o in flt.json()["data"]["orders"])

        # Invalid cursor returns 400 INVALID_CURSOR
        bad = await client.get("/api/v1/tenants/current/orders?cursor=not-a-valid-cursor", headers=headers)
        assert bad.status_code == 400
        assert bad.json()["error"]["code"] == "INVALID_CURSOR"


@pytest.mark.asyncio
async def test_all_13_endpoints_pagination_contract_and_rls():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        admin_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@bhoroshadesk.com", "password": "Bhorosha@2026!"},
        )
        assert admin_login.status_code == 200
        admin_headers = {
            "Authorization": f"Bearer {admin_login.json()['data']['access_token']}",
            "X-Tenant-Slug": "aurora",
        }

        endpoints = [
            "/api/v1/tenants/current/orders?limit=10",
            "/api/v1/tenants/current/refunds?limit=10",
            "/api/v1/tenants/current/conversations?limit=10&handover=all",
            "/api/v1/tenants/current/policies?limit=10&status=all",
            "/api/v1/tenants/current/branches?limit=10&status=all",
            "/api/v1/tenants/current/team?limit=10&status=all",
            "/api/v1/tenants/current/audit?limit=10",
            "/api/v1/platform/overview?limit=10",
            "/api/v1/platform/tenants?limit=10",
            "/api/v1/platform/features?limit=10",
            "/api/v1/platform/rbac?limit=10&scope=all",
            "/api/v1/platform/red-team?limit=10&outcome=all",
            "/api/v1/platform/audit?limit=10",
        ]
        for path in endpoints:
            res = await client.get(path, headers=admin_headers)
            assert res.status_code == 200, f"{path} returned {res.status_code}: {res.text}"
            pg = res.json()["meta"]["pagination"]
            for key in ("limit", "count", "total", "has_next", "has_prev", "next_cursor", "prev_cursor"):
                assert key in pg, f"Missing '{key}' in pagination meta for {path}"
            assert pg["limit"] == 10
            assert pg["count"] <= 10

        # Ensure tenant-scoped user still cannot paginate into another brand
        tenant_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "greenleaf@bhoroshadesk.com", "password": "GreenLeaf@2026!"},
        )
        t_headers = {
            "Authorization": f"Bearer {tenant_login.json()['data']['access_token']}",
            "X-Tenant-Slug": "aurora",
        }
        blocked = await client.get("/api/v1/tenants/current/orders?limit=10", headers=t_headers)
        assert blocked.status_code == 403
