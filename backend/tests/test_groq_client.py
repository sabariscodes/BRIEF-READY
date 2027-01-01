from __future__ import annotations

import json
import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import GroqNotConfiguredError, GroqUpstreamError
from app.llm.groq_client import GroqClient


@pytest.mark.asyncio
async def test_groq_client_missing_key_and_invalid_json() -> None:
    client_no_key = GroqClient(Settings(groq_api_key=""))
    with pytest.raises(GroqNotConfiguredError):
        await client_no_key.extract_requirements("Build an app")

    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{not-valid-json"}}]},
        )

    client_bad = GroqClient(
        Settings(groq_api_key="gsk_test", groq_max_retries=0),
        transport=httpx.MockTransport(bad_json_handler),
    )
    with pytest.raises(GroqUpstreamError) as exc_info:
        await client_bad.extract_requirements("Build an app")
    assert exc_info.value.code == "GROQ_INVALID_JSON"


@pytest.mark.asyncio
async def test_groq_client_extract_requirements_structured_json() -> None:
    captured: dict[str, object] = {}

    def ok_handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "requirements": [
                                        {
                                            "requirement_id": "REQ-01",
                                            "title": "Todo list",
                                            "description": "Users can create tasks.",
                                            "category": "functional",
                                            "source_quote": "todo app",
                                            "state": "Confirmed",
                                            "depends_on": [],
                                            "ambiguous_terms": [],
                                        }
                                    ]
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = Settings(groq_api_key="gsk_test", groq_model="openai/gpt-oss-120b", groq_max_retries=0)
    assert settings.active_llm_provider == "groq"
    assert settings.active_llm_configured is True

    client = GroqClient(settings, transport=httpx.MockTransport(ok_handler))
    result = await client.extract_requirements("Build a todo app")
    assert captured["url"] == GroqClient.ENDPOINT_URL
    assert captured["auth"] == "Bearer gsk_test"
    assert result["requirements"][0]["requirement_id"] == "REQ-01"
    assert client.provider_name == "Groq"


def test_m1_deterministic_classification_guardrail() -> None:
    from app.models.schemas import RequirementNode
    from app.services.m1_classification import _enforce_classification_rules

    vague = RequirementNode(
        requirement_id="REQ-01",
        title="Checkout process",
        description="Implement a simple checkout process using Stripe.",
        category="functional",
        source_quote="simple checkout process",
        state="Confirmed",
        quote_verified=True,
        ambiguous_terms=[],
    )
    checked_vague, _ = _enforce_classification_rules(vague)
    assert checked_vague.state == "Unclear"
    assert "simple" in [t.casefold() for t in checked_vague.ambiguous_terms]

    clear = RequirementNode(
        requirement_id="REQ-02",
        title="Product cart",
        description="Add items to a shopping cart.",
        category="functional",
        source_quote="add items to a cart",
        state="Confirmed",
        quote_verified=True,
        ambiguous_terms=[],
    )
    checked_clear, _ = _enforce_classification_rules(clear)
    assert checked_clear.state == "Confirmed"

    quantified = RequirementNode(
        requirement_id="REQ-03",
        title="Fast page loads",
        description="Pages load within 200 ms.",
        category="non_functional",
        source_quote="fast page loads under 200 ms",
        state="Confirmed",
        quote_verified=True,
        ambiguous_terms=["fast"],
    )
    checked_quant, _ = _enforce_classification_rules(quantified)
    assert checked_quant.state == "Confirmed"

    unverified = RequirementNode(
        requirement_id="REQ-04",
        title="Crypto checkout",
        description="Pay with crypto.",
        category="functional",
        source_quote="crypto wallet",
        state="Confirmed",
        quote_verified=False,
        ambiguous_terms=[],
    )
    checked_unv, _ = _enforce_classification_rules(unverified)
    assert checked_unv.state == "Unclear"

    missing = RequirementNode(
        requirement_id="REQ-05",
        title="Payment gateway",
        description="Gateway omitted.",
        category="constraint",
        source_quote="",
        state="Missing",
        quote_verified=False,
    )
    checked_missing, _ = _enforce_classification_rules(missing)
    assert checked_missing.state == "Missing"
