from __future__ import annotations

import logging
from typing import Any
from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.exceptions import BriefReadyError
from app.llm.gemini_client import GeminiClient, LLMClientProtocol
from app.llm.groq_client import GroqClient
from app.models.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    BriefRequest,
    BriefResponse,
    DiffRequest,
    DiffResponse,
    HealthResponse,
    ReadingsRequest,
    ReadingsResponse,
    ReconcileRequest,
    ReconcileResponse,
    RequirementNode,
    ValidateRequest,
    ValidateResponse,
)
from app.services.brief_generator import generate_approved_brief
from app.services.m1_classification import run_m1_classification
from app.services.m3_decision import run_readings_and_decision
from app.services.m4_reconcile import run_m4_reconcile
from app.services.m5_diff_gate import run_m5_diff_gate
from app.services.validation import validate_project_context

router = APIRouter(prefix="/api/v1", tags=["briefready-v1"])
logger = logging.getLogger("briefready.llm_router")


class FallbackLLMClient:
    """Try primary LLM provider and fail over to secondary provider on upstream errors."""

    def __init__(self, primary: LLMClientProtocol, secondary: LLMClientProtocol) -> None:
        self.primary = primary
        self.secondary = secondary
        self.provider_name = primary.provider_name

    async def _call_with_fallback(self, method_name: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            self.provider_name = self.primary.provider_name
            return await getattr(self.primary, method_name)(*args, **kwargs)
        except BriefReadyError as exc:
            if exc.status_code not in (502, 503, 504):
                raise
            logger.warning(
                "Primary LLM provider %s failed (%s); falling back to %s.",
                self.primary.provider_name,
                exc.code,
                self.secondary.provider_name,
            )
            self.provider_name = self.secondary.provider_name
            return await getattr(self.secondary, method_name)(*args, **kwargs)

    async def extract_requirements(self, raw_text: str) -> dict[str, Any]:
        return await self._call_with_fallback("extract_requirements", raw_text)

    async def generate_two_readings(
        self, requirement: RequirementNode, all_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return await self._call_with_fallback("generate_two_readings", requirement, all_requirements)

    async def reconcile_reply(
        self,
        reply_text: str,
        existing_requirements: list[RequirementNode],
        **kwargs: Any,
    ) -> dict[str, Any]:
        return await self._call_with_fallback("reconcile_reply", reply_text, existing_requirements, **kwargs)


def get_llm_client(settings: Settings = Depends(get_settings)) -> LLMClientProtocol:
    mode = settings.llm_provider.strip().lower()
    if mode == "auto" and settings.groq_configured and settings.gemini_configured:
        return FallbackLLMClient(
            primary=GroqClient(settings=settings),
            secondary=GeminiClient(settings=settings),
        )
    if settings.active_llm_provider == "groq":
        return GroqClient(settings=settings)
    return GeminiClient(settings=settings)


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="briefready-backend",
        version=settings.app_version,
        llm_provider=settings.active_llm_provider,
        llm_configured=settings.active_llm_configured,
        llm_model=settings.active_llm_model,
        groq_configured=settings.groq_configured,
        groq_model=settings.groq_model,
        gemini_configured=settings.gemini_configured,
        gemini_model=settings.gemini_model,
    )


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_requirements(
    payload: AnalyzeRequest,
    settings: Settings = Depends(get_settings),
    llm: LLMClientProtocol = Depends(get_llm_client),
) -> AnalyzeResponse:
    if len(payload.raw_text) > settings.max_input_chars:
        raise BriefReadyError(
            code="INPUT_TOO_LARGE",
            message=f"Input exceeds max length of {settings.max_input_chars} characters.",
            status_code=413,
        )
    return await run_m1_classification(payload, llm)


@router.post("/validate", response_model=ValidateResponse)
async def validate_context(payload: ValidateRequest) -> ValidateResponse:
    return validate_project_context(payload.project_context)


@router.post("/readings", response_model=ReadingsResponse)
async def readings_and_decisions(
    payload: ReadingsRequest,
    llm: LLMClientProtocol = Depends(get_llm_client),
) -> ReadingsResponse:
    return await run_readings_and_decision(payload, llm)


@router.post("/reconcile", response_model=ReconcileResponse)
async def reconcile_client_reply(
    payload: ReconcileRequest,
    settings: Settings = Depends(get_settings),
    llm: LLMClientProtocol = Depends(get_llm_client),
) -> ReconcileResponse:
    if len(payload.reply_text) > settings.max_input_chars:
        raise BriefReadyError(
            code="INPUT_TOO_LARGE",
            message=f"Reply text exceeds max length of {settings.max_input_chars} characters.",
            status_code=413,
        )
    return await run_m4_reconcile(payload, llm)


@router.post("/diff", response_model=DiffResponse)
async def scope_diff_gate(payload: DiffRequest) -> DiffResponse:
    return run_m5_diff_gate(payload)


@router.post("/brief", response_model=BriefResponse)
async def approved_brief(payload: BriefRequest) -> BriefResponse:
    return generate_approved_brief(payload)
