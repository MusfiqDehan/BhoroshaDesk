"""Crash-safety chaos test: kills the refund worker mid-flight and verifies exact-once recovery."""
import json
import subprocess
import sys
import time
import urllib.request
from uuid import uuid4


def http_json(method: str, url: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def main() -> int:
    tag = uuid4().hex[:6]
    print(f"[crash-test] Starting crash-kill recovery test (tag={tag})...")

    # Seed a high-value refund order directly via docker compose exec
    oid = f"ORD-CRASH-{tag}"
    setup_py = f"""
import asyncio
from datetime import UTC, datetime
from sqlalchemy import select
from app.core.database import platform_session
from app.models import Order, RefundJob, RefundRequest, Tenant
from app.core.security import refund_idempotency_key
from app.services.customers import get_or_create_customer

async def run():
    async with platform_session() as s:
        t = (await s.execute(select(Tenant).where(Tenant.slug == 'aurora'))).scalar_one()
        c = await get_or_create_customer(s, t.id, '+8801711666666')
        o = Order(tenant_id=t.id, customer_id=c.id, order_id='{oid}', phone_raw='+8801711666666', phone_e164='+8801711666666',
                  item='Denim jacket', qty=1, total_bdt=2900, order_date=datetime.now(UTC).date(),
                  status='delivered', payment_method='bKash', data_quality_status='clean')
        s.add(o)
        await s.flush()
        key = refund_idempotency_key(str(t.id), '{oid}')
        r = RefundRequest(tenant_id=t.id, customer_id=c.id, order_ref_id=o.id, order_id='{oid}', phone_e164='+8801711666666',
                          amount_bdt=2900, reason='crash_test', status='approved_queued', idempotency_key=key,
                          requires_approval=True, policy_version_tag='aurora-v2')
        s.add(r)
        await s.flush()
        s.add(RefundJob(tenant_id=t.id, refund_request_id=r.id, tenant_slug='aurora', order_id='{oid}',
                        amount_bdt=2900, idempotency_key=key, state='pending', max_attempts=8))
        print('CREATED_REFUND:' + str(r.id))
asyncio.run(run())
"""
    out = subprocess.check_output(
        ["docker", "compose", "-f", "docker-compose.local.yml", "exec", "-T", "backend", "python", "-c", setup_py],
        text=True,
    )
    print(out.strip())

    # Wait briefly so worker claims the job, then SIGKILL it mid-flight!
    time.sleep(1.0)
    print("[crash-test] Sending SIGKILL to bhoroshadesk-worker-local...")
    subprocess.run(["docker", "kill", "-s", "KILL", "bhoroshadesk-worker-local"], check=True)
    time.sleep(1.5)

    # Restart worker — it must reconcile with mock_payments.py and finish exactly once
    print("[crash-test] Restarting bhoroshadesk-worker-local...")
    subprocess.run(["docker", "start", "bhoroshadesk-worker-local"], check=True)

    # Poll mock_payments.py & DB until settled
    deadline = time.monotonic() + 60
    refunds = []
    status = "unknown"
    while time.monotonic() < deadline:
        code, body = http_json("GET", f"http://127.0.0.1:9005/refunds?tenant=aurora&order_id={oid}")
        if code == 200:
            refunds = body.get("refunds", [])
        check_py = f"""
import asyncio
from sqlalchemy import select
from app.core.database import platform_session
from app.models import RefundRequest
async def chk():
    async with platform_session() as s:
        r = (await s.execute(select(RefundRequest).where(RefundRequest.order_id == '{oid}'))).scalar_one_or_none()
        print(r.status if r else 'missing')
asyncio.run(chk())
"""
        st_out = subprocess.check_output(
            ["docker", "compose", "-f", "docker-compose.local.yml", "exec", "-T", "backend", "python", "-c", check_py],
            text=True,
        ).strip()
        status = st_out.splitlines()[-1] if st_out else "unknown"
        if status == "completed" and len(refunds) == 1:
            break
        time.sleep(2.0)

    print(f"[crash-test] Final DB status={status}, provider refund count={len(refunds)}")
    if status == "completed" and len(refunds) == 1:
        print("[crash-test] PASS — Worker survived SIGKILL mid-flight and completed refund EXACTLY ONCE.")
        return 0
    print("[crash-test] FAIL — Unexpected final state!")
    return 1


if __name__ == "__main__":
    sys.exit(main())
