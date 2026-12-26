"""Unit tests for 3-tier AI Router and River.ai DeepSeek fallback."""
import json
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.services import ai_router


def test_default_deepseek_settings_point_to_river_ai(monkeypatch: pytest.MonkeyPatch):
    for var in ("DEEPSEEK_API_KEY", "RIVER_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL"):
        monkeypatch.delenv(var, raising=False)
    cfg = Settings(_env_file=None)
    assert cfg.deepseek_base_url == "https://api.river.ai/v1"
    assert cfg.deepseek_model == "deepseek-ai/DeepSeek-V4.1-Flash-1214"
    assert cfg.effective_deepseek_api_key == ""


def test_river_api_key_alias_fallback(monkeypatch: pytest.MonkeyPatch):
    for var in ("DEEPSEEK_API_KEY", "RIVER_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    cfg_river_only = Settings(_env_file=None, river_api_key="rv_test_only")
    assert cfg_river_only.effective_deepseek_api_key == "rv_test_only"

    cfg_both = Settings(_env_file=None, deepseek_api_key="ds_primary", river_api_key="rv_secondary")
    assert cfg_both.effective_deepseek_api_key == "ds_primary"


def test_parse_json_object_handles_fences_and_noise():
    fenced = '```json\n{"intent": "order_lookup", "reply": "ok"}\n```'
    assert ai_router._parse_json_object(fenced) == {"intent": "order_lookup", "reply": "ok"}

    noisy = 'Sure, here is the JSON: {"intent": "policy_faq", "order_id": null, "reply": "10 days"}'
    assert ai_router._parse_json_object(noisy)["intent"] == "policy_faq"


@pytest.mark.asyncio
async def test_gemini_failure_falls_back_to_river_deepseek(monkeypatch: pytest.MonkeyPatch):
    ai_router.reset_breakers()
    captured: dict[str, Any] = {}

    async def _fake_gemini(system_prompt: str, user_text: str):
        return None

    class _FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "choices": [
                    {
                        "message": {
                            "content": '```json\n'
                            + json.dumps(
                                {
                                    "intent": "refund_request",
                                    "order_id": "ORD-1001",
                                    "language": "Banglish",
                                    "new_address": "null",
                                    "reply": "Apnar ORD-1001 er refund request submit kora hoyeche.",
                                }
                            )
                            + "\n```"
                        }
                    }
                ],
                "usage": {"prompt_tokens": 360, "completion_tokens": 80},
            }

    class _FakeAsyncClient:
        def __init__(self, timeout: float):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers: dict[str, str], json: dict[str, Any]):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return _FakeResponse()

    monkeypatch.setattr(ai_router, "_call_gemini", _fake_gemini)
    monkeypatch.setattr(ai_router.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(ai_router.settings, "deepseek_api_key", "")
    monkeypatch.setattr(ai_router.settings, "river_api_key", "rv_unit_test_key")
    monkeypatch.setattr(ai_router.settings, "deepseek_base_url", "https://api.river.ai/v1")
    monkeypatch.setattr(
        ai_router.settings, "deepseek_model", "deepseek-ai/DeepSeek-V4.1-Flash-1214"
    )

    decision = await ai_router.route_ai_decision(
        tenant_slug="aurora",
        text="Amar saree ta chhera ashche, taka ferot chai",
        sender_phone="+8801711000001",
        customer_orders=[{"order_id": "ORD-1001", "item": "Silk Saree", "total_bdt": 3500, "status": "delivered"}],
        policy_md="Regular items 10 days, sale items 3 days.",
        policy_rules={"return_window_regular_days": 10, "return_window_sale_days": 3},
        auto_refund_limit_bdt=2000,
    )

    assert captured["url"] == "https://api.river.ai/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer rv_unit_test_key"
    assert captured["json"]["model"] == "deepseek-ai/DeepSeek-V4.1-Flash-1214"
    assert captured["json"]["response_format"] == {"type": "json_object"}
    assert decision.tier == "tier2-deepseek"
    assert decision.model_used == "deepseek-ai/DeepSeek-V4.1-Flash-1214"
    assert decision.intent == "refund_request"
    assert decision.order_id == "ORD-1001"
    assert decision.language == "banglish"
    assert decision.new_address is None
    assert "ORD-1001" in decision.reply


@pytest.mark.asyncio
async def test_river_deepseek_failure_falls_back_to_local_and_trips_breaker(monkeypatch: pytest.MonkeyPatch):
    ai_router.reset_breakers()

    async def _fake_gemini(system_prompt: str, user_text: str):
        return None

    class _FailingAsyncClient:
        def __init__(self, timeout: float):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers: dict[str, str], json: dict[str, Any]):
            raise httpx.ConnectTimeout("river.ai timeout")

    monkeypatch.setattr(ai_router, "_call_gemini", _fake_gemini)
    monkeypatch.setattr(ai_router.httpx, "AsyncClient", _FailingAsyncClient)
    monkeypatch.setattr(ai_router.settings, "deepseek_api_key", "rv_unit_test_key")

    for _ in range(3):
        decision = await ai_router.route_ai_decision(
            tenant_slug="aurora",
            text="What is the return policy?",
            sender_phone="+8801711000001",
            customer_orders=[],
            policy_md="Regular items 10 days, sale items 3 days.",
            policy_rules={"return_window_regular_days": 10, "return_window_sale_days": 3},
            auto_refund_limit_bdt=2000,
        )
        assert decision.tier == "tier3-local"
        assert decision.cost_usd == 0.0

    assert ai_router._breakers["deepseek"].is_open()
    ai_router.reset_breakers()
