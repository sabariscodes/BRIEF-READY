from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.v1.routes import FallbackLLMClient, get_llm_client
from app.core.config import Settings
from app.core.exceptions import GroqUpstreamError
from app.core.rate_limiter import SlidingWindowRateLimiter
from app.main import create_app


def test_rate_limiter_evicts_stale_keys_within_cap() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60, max_keys=3)
    limiter.check("ip-1")
    limiter.check("ip-2")
    limiter.check("ip-3")
    limiter.check("ip-4")
    assert len(limiter._hits) <= 3
    assert "ip-4" in limiter._hits


def test_security_headers_present_on_api_responses() -> None:
    app = create_app(Settings(gemini_api_key="", groq_api_key=""))
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("Cache-Control") == "no-store"


@pytest.mark.asyncio
async def test_fallback_llm_client_switches_provider_on_upstream_error() -> None:
    class FailingPrimary:
        provider_name = "Groq"

        async def extract_requirements(self, raw_text: str):
            raise GroqUpstreamError("transient 503", code="GROQ_TRANSIENT_ERROR", status_code=503)

        async def generate_two_readings(self, requirement, all_requirements):
            raise GroqUpstreamError("transient 503", code="GROQ_TRANSIENT_ERROR", status_code=503)

        async def reconcile_reply(self, reply_text: str, existing_requirements, **kwargs):
            raise GroqUpstreamError("transient 503", code="GROQ_TRANSIENT_ERROR", status_code=503)

    class HealthySecondary:
        provider_name = "Gemini"

        async def extract_requirements(self, raw_text: str):
            return {"requirements": [{"title": "Storefront", "state": "Confirmed", "source_quote": raw_text}]}

        async def generate_two_readings(self, requirement, all_requirements):
            return {"reading_a": {}, "reading_b": {}}

        async def reconcile_reply(self, reply_text: str, existing_requirements, **kwargs):
            return {"changes": []}

    client = FallbackLLMClient(primary=FailingPrimary(), secondary=HealthySecondary())
    res = await client.extract_requirements("Build a storefront")
    assert res["requirements"][0]["title"] == "Storefront"
    assert client.provider_name == "Gemini"


def test_get_llm_client_uses_fallback_when_auto_and_both_configured() -> None:
    settings = Settings(llm_provider="auto", groq_api_key="gsk-test", gemini_api_key="AIza-test")
    client = get_llm_client(settings)
    assert isinstance(client, FallbackLLMClient)
