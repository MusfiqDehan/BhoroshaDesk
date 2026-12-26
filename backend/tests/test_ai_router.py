"""Unit tests for 3-tier AI Router and River.ai DeepSeek fallback."""
import json
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.services import ai_router


def test_default_deepseek_settings_point_to_river_ai(monkeypatch: pytest.MonkeyPatch):
    for var in (
        "GEMINI_MODEL",
        "GEMINI_VISION_MODEL",
        "GEMINI_STT_MODEL",
        "DEEPSEEK_API_KEY",
        "RIVER_API_KEY",
        "DEEPSEEK_BASE_URL",
        "DEEPSEEK_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)
    cfg = Settings(_env_file=None)
    assert cfg.gemini_model == "gemini-3.5-flash-lite"
    assert cfg.gemini_vision_model == "gemini-decision-2"
    assert cfg.gemini_stt_model == "gemini-transcribe-1"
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


@pytest.mark.asyncio
async def test_vision_gemini_failure_falls_back_to_river_deepseek(monkeypatch: pytest.MonkeyPatch):
    from app.services import vision

    captured: dict[str, Any] = {}

    async def _fail_gemini(image_bytes: bytes, mime_type: str, item_name: str, customer_claim: str):
        raise RuntimeError("503 UNAVAILABLE")

    class _FakeVisionResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "damage_detected": True,
                                    "item_matches_order": True,
                                    "severity": "moderate",
                                    "confidence": 0.94,
                                    "summary": "Visible tear along sleeve cuff and lower hem.",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 900, "completion_tokens": 60},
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
            captured["json"] = json
            return _FakeVisionResponse()

    monkeypatch.setattr(vision, "_call_gemini_vision", _fail_gemini)
    monkeypatch.setattr(vision.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(vision.settings, "gemini_api_key", "fake-gemini-key")
    monkeypatch.setattr(vision.settings, "deepseek_api_key", "rv_unit_test_key")
    monkeypatch.setattr(vision.settings, "deepseek_base_url", "https://api.river.ai/v1")
    monkeypatch.setattr(vision.settings, "deepseek_model", "deepseek-ai/DeepSeek-V4.1-Flash-1214")

    res = await vision.assess_damage_photo(
        b"\xff\xd8\xff\xe0fakejpeg",
        "image/jpeg",
        item_name="Cotton Kurti",
        customer_claim="Sleeve is torn",
    )

    assert captured["url"] == "https://api.river.ai/v1/chat/completions"
    assert res["verified"] is True
    assert res["damage_detected"] is True
    assert res["tier"] == "tier2-deepseek-vision"
    assert res["model_used"] == "deepseek-ai/DeepSeek-V4.1-Flash-1214"
    assert res["confidence"] == 0.94


@pytest.mark.asyncio
async def test_vision_gemini_decision_model_detects_damaged_and_undamaged(monkeypatch: pytest.MonkeyPatch):
    from types import SimpleNamespace

    from app.services import vision

    class _FakeDecisions:
        def __init__(self, answers: dict[str, Any]):
            self._answers = answers
            self.last_call: dict[str, Any] = {}

        def create(self, **kwargs: Any):
            self.last_call = kwargs
            return SimpleNamespace(
                answers=self._answers,
                usage=SimpleNamespace(total_input_tokens=1380),
            )

    def _make_client_cls(answers: dict[str, Any]):
        decisions = _FakeDecisions(answers)

        class _FakeClient:
            def __init__(self, **kwargs: Any):
                self.decisions = decisions

        return _FakeClient, decisions

    monkeypatch.setattr(vision.settings, "gemini_api_key", "AQ.test_key")
    monkeypatch.setattr(vision.settings, "gemini_vision_model", "gemini-decision-2")

    # 1. Damaged garment
    damaged_answers = {
        "damage_detected": SimpleNamespace(noul=0.988, confidence=0.988, type="noul"),
        "item_matches_order": SimpleNamespace(noul=0.985, confidence=0.985, type="noul"),
        "severity": SimpleNamespace(
            choice="severe",
            confidence=0.71,
            probabilities={"none": 0.01, "minor": 0.03, "moderate": 0.25, "severe": 0.71},
            type="choice",
        ),
    }
    client_cls, dec = _make_client_cls(damaged_answers)
    import google.genai as google_genai

    monkeypatch.setattr(google_genai, "Client", client_cls)
    res_dmg = await vision.assess_damage_photo(
        b"\xff\xd8\xff\xe0damaged", "image/jpeg", "Cotton kurti", "sleeve is torn"
    )
    assert dec.last_call["model"] == "gemini-decision-2"
    assert res_dmg["tier"] == "tier1-gemini-decision"
    assert res_dmg["damage_detected"] is True
    assert res_dmg["item_matches_order"] is True
    assert res_dmg["severity"] == "severe"
    assert res_dmg["confidence"] >= 0.98
    assert res_dmg["verified"] is True

    # 2. Intact / undamaged garment
    intact_answers = {
        "damage_detected": SimpleNamespace(noul=0.024, confidence=0.976, type="noul"),
        "item_matches_order": SimpleNamespace(noul=0.979, confidence=0.979, type="noul"),
        "severity": SimpleNamespace(
            choice="none",
            confidence=0.943,
            probabilities={"none": 0.943, "minor": 0.03, "moderate": 0.018, "severe": 0.009},
            type="choice",
        ),
    }
    client_cls2, _ = _make_client_cls(intact_answers)
    monkeypatch.setattr(google_genai, "Client", client_cls2)
    res_ok = await vision.assess_damage_photo(
        b"\xff\xd8\xff\xe0intact", "image/jpeg", "Cotton kurti", "sleeve is torn"
    )
    assert res_ok["tier"] == "tier1-gemini-decision"
    assert res_ok["damage_detected"] is False
    assert res_ok["item_matches_order"] is True
    assert res_ok["severity"] == "none"
    assert res_ok["decision_scores"]["damage_probability"] == 0.024


