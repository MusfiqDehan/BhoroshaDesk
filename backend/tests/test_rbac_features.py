import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_rbac_tenant_user_cannot_access_platform_or_other_brand():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Login as GreenLeaf support agent (no platform access, no refunds.approve)
        res = await client.post(
            "/api/v1/auth/login",
            json={"email": "greenleaf@bhoroshadesk.com", "password": "GreenLeaf@2026!"},
        )
        assert res.status_code == 200
        token = res.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Platform endpoint blocked
        plat = await client.get("/api/v1/platform/overview", headers=headers)
        assert plat.status_code == 403

        # Cross-tenant header spoofing blocked
        spoof = await client.get(
            "/api/v1/tenants/current/orders",
            headers={**headers, "X-Tenant-Slug": "aurora"},
        )
        assert spoof.status_code == 403

        # Platform admin CAN access platform overview and features matrix
        admin_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@bhoroshadesk.com", "password": "Bhorosha@2026!"},
        )
        assert admin_res.status_code == 200
        admin_tok = admin_res.json()["data"]["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_tok}"}

        ov = await client.get("/api/v1/platform/overview", headers=admin_headers)
        assert ov.status_code == 200
        assert ov.json()["data"]["totals"]["brands"] >= 3

        feats = await client.get("/api/v1/platform/features", headers=admin_headers)
        assert feats.status_code == 200
        assert len(feats.json()["data"]["features"]) >= 6
