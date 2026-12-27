"""Tests for brand sub-subdomain authentication scoping and simulator brand isolation."""
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_tenant_context_endpoint_on_apex_and_subdomains():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Apex domain
        apex = await client.get(
            "/api/v1/auth/tenant-context",
            headers={"Host": "bhoroshadesk.musfiqdehan.com"},
        )
        assert apex.status_code == 200
        assert apex.json()["data"]["is_brand_subdomain"] is False
        assert apex.json()["data"]["tenant"] is None

        # Valid brand sub-subdomain via Host header
        by_host = await client.get(
            "/api/v1/auth/tenant-context",
            headers={"Host": "aurora.bhoroshadesk.musfiqdehan.com"},
        )
        assert by_host.status_code == 200
        d_host = by_host.json()["data"]
        assert d_host["is_brand_subdomain"] is True
        assert d_host["exists"] is True
        assert d_host["tenant"]["slug"] == "aurora"

        # Valid brand subdomain via browser Origin header (local dev & cross-origin prod)
        by_origin = await client.get(
            "/api/v1/auth/tenant-context",
            headers={"Origin": "http://bytekart.localhost:3005"},
        )
        assert by_origin.status_code == 200
        d_orig = by_origin.json()["data"]
        assert d_orig["is_brand_subdomain"] is True
        assert d_orig["exists"] is True
        assert d_orig["tenant"]["slug"] == "bytekart"

        # Unknown brand sub-subdomain
        unknown = await client.get(
            "/api/v1/auth/tenant-context",
            headers={"Host": "nonexistent.bhoroshadesk.musfiqdehan.com"},
        )
        assert unknown.status_code == 200
        assert unknown.json()["data"]["is_brand_subdomain"] is True
        assert unknown.json()["data"]["exists"] is False
        assert unknown.json()["data"]["tenant"] is None


@pytest.mark.asyncio
async def test_subdomain_login_refresh_and_session_strictly_scoped_to_brand():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        aurora_host = {"Host": "aurora.bhoroshadesk.musfiqdehan.com"}
        aurora_origin = {"Origin": "http://aurora.localhost:3005"}

        # 1. Aurora user CAN log in on aurora sub-subdomain (Host and Origin)
        ok_host = await client.post(
            "/api/v1/auth/login",
            headers=aurora_host,
            json={"email": "aurora@bhoroshadesk.com", "password": "Aurora@2026!"},
        )
        assert ok_host.status_code == 200
        aurora_token = ok_host.json()["data"]["access_token"]
        aurora_refresh = ok_host.json()["data"]["refresh_token"]

        ok_origin = await client.post(
            "/api/v1/auth/login",
            headers=aurora_origin,
            json={"email": "aurora@bhoroshadesk.com", "password": "Aurora@2026!"},
        )
        assert ok_origin.status_code == 200

        # 2. ByteKart user CANNOT log in on aurora sub-subdomain
        other_brand = await client.post(
            "/api/v1/auth/login",
            headers=aurora_host,
            json={"email": "bytekart@bhoroshadesk.com", "password": "ByteKart@2026!"},
        )
        assert other_brand.status_code == 403
        assert other_brand.json()["error"]["code"] == "BRAND_SUBDOMAIN_MISMATCH"

        # 3. Platform admin CANNOT log in on aurora sub-subdomain
        plat_on_sub = await client.post(
            "/api/v1/auth/login",
            headers=aurora_origin,
            json={"email": "admin@bhoroshadesk.com", "password": "Bhorosha@2026!"},
        )
        assert plat_on_sub.status_code == 403
        assert plat_on_sub.json()["error"]["code"] == "BRAND_SUBDOMAIN_MISMATCH"

        # 4. Unknown brand sub-subdomain rejects login with 404
        unknown_sub = await client.post(
            "/api/v1/auth/login",
            headers={"Host": "ghostbrand.bhoroshadesk.musfiqdehan.com"},
            json={"email": "aurora@bhoroshadesk.com", "password": "Aurora@2026!"},
        )
        assert unknown_sub.status_code == 404
        assert unknown_sub.json()["error"]["code"] == "BRAND_NOT_FOUND"

        # 5. Token minted on apex domain for another brand or platform admin is rejected on aurora subdomain
        bk_apex = await client.post(
            "/api/v1/auth/login",
            json={"email": "bytekart@bhoroshadesk.com", "password": "ByteKart@2026!"},
        )
        assert bk_apex.status_code == 200
        bk_access = bk_apex.json()["data"]["access_token"]
        bk_refresh = bk_apex.json()["data"]["refresh_token"]

        me_blocked = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {bk_access}", **aurora_host},
        )
        assert me_blocked.status_code == 403

        refresh_blocked = await client.post(
            "/api/v1/auth/refresh",
            headers=aurora_host,
            json={"refresh_token": bk_refresh},
        )
        assert refresh_blocked.status_code == 403
        assert refresh_blocked.json()["error"]["code"] == "BRAND_SUBDOMAIN_MISMATCH"

        # 6. Aurora user's own session & refresh work cleanly on aurora sub-subdomain
        me_ok = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {aurora_token}", **aurora_host},
        )
        assert me_ok.status_code == 200
        assert me_ok.json()["data"]["tenant"]["slug"] == "aurora"

        refresh_ok = await client.post(
            "/api/v1/auth/refresh",
            headers=aurora_host,
            json={"refresh_token": aurora_refresh},
        )
        assert refresh_ok.status_code == 200


@pytest.mark.asyncio
async def test_simulator_multipart_blocks_cross_brand_for_brand_users():
    transport = ASGITransport(app=app)
    suffix = uuid4().hex[:6]
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Login as GreenLeaf agent
        gl = await client.post(
            "/api/v1/auth/login",
            json={"email": "greenleaf@bhoroshadesk.com", "password": "GreenLeaf@2026!"},
        )
        assert gl.status_code == 200
        gl_headers = {"Authorization": f"Bearer {gl.json()['data']['access_token']}"}

        # GreenLeaf user CANNOT simulate Aurora
        cross = await client.post(
            "/api/v1/webhooks/multipart",
            headers=gl_headers,
            data={
                "event_id": f"sim-cross-{suffix}",
                "tenant": "aurora",
                "from": "+8801711000001",
                "seq": "9001",
                "text": "ORD-2001 status?",
                "force_local": "true",
            },
        )
        assert cross.status_code == 403
        assert cross.json()["error"]["code"] == "CROSS_BRAND_FORBIDDEN"

        # GreenLeaf user CAN simulate GreenLeaf
        own = await client.post(
            "/api/v1/webhooks/multipart",
            headers=gl_headers,
            data={
                "event_id": f"sim-own-{suffix}",
                "tenant": "greenleaf",
                "from": "+8801711000001",
                "seq": "9002",
                "text": "আমার মধুর অর্ডারটা কবে আসবে?",
                "force_local": "true",
            },
        )
        assert own.status_code == 200
        assert own.json()["tenant"] == "greenleaf"

        # Platform admin on apex CAN simulate any brand
        adm = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@bhoroshadesk.com", "password": "Bhorosha@2026!"},
        )
        adm_headers = {"Authorization": f"Bearer {adm.json()['data']['access_token']}"}
        adm_sim = await client.post(
            "/api/v1/webhooks/multipart",
            headers=adm_headers,
            data={
                "event_id": f"sim-adm-{suffix}",
                "tenant": "aurora",
                "from": "+8801711000002",
                "seq": "9003",
                "text": "kurti return koto din?",
                "force_local": "true",
            },
        )
        assert adm_sim.status_code == 200
        assert adm_sim.json()["tenant"] == "aurora"
