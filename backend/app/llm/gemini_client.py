from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Protocol
import httpx

from app.core.config import Settings
from app.core.exceptions import GeminiNotConfiguredError, GeminiUpstreamError
from app.models.schemas import RequirementNode

logger = logging.getLogger("briefready.gemini")


class LLMClientProtocol(Protocol):
    async def extract_requirements(self, raw_text: str) -> dict[str, Any]: ...
    async def generate_two_readings(
        self, requirement: RequirementNode, all_requirements: list[RequirementNode]
    ) -> dict[str, Any]: ...
    async def reconcile_reply(
        self, reply_text: str, existing_requirements: list[RequirementNode]
    ) -> dict[str, Any]: ...


class GeminiClient:
    """Backend-only structured JSON client for the Google Gemini REST API."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport

    def _ensure_configured(self) -> str:
        if not self.settings.gemini_configured:
            raise GeminiNotConfiguredError()
        return self.settings.gemini_api_key.strip()

    @staticmethod
    def _strip_markdown_fences(raw: str) -> str:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return text

    async def _generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        api_key = self._ensure_configured()
        url = f"{self.BASE_URL}/{self.settings.gemini_model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.15,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }

        last_exc: Exception | None = None
        attempts = self.settings.gemini_max_retries + 1

        for attempt in range(1, attempts + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self.settings.gemini_timeout_seconds,
                    transport=self.transport,
                ) as client:
                    resp = await client.post(url, json=payload, headers=headers)

                if resp.status_code in (429, 500, 502, 503, 504):
                    raise GeminiUpstreamError(
                        f"Gemini API returned transient HTTP {resp.status_code}.",
                        code="GEMINI_TRANSIENT_ERROR",
                        status_code=502 if resp.status_code >= 500 else 503,
                    )
                if resp.status_code >= 400:
                    raise GeminiUpstreamError(
                        f"Gemini API rejected request with HTTP {resp.status_code}.",
                        code="GEMINI_REQUEST_REJECTED",
                        status_code=502,
                        details={"upstream_status": resp.status_code},
                    )

                body = resp.json()
                candidates = body.get("candidates") or []
                if not candidates:
                    raise GeminiUpstreamError(
                        "Gemini API returned no candidates.",
                        code="GEMINI_EMPTY_RESPONSE",
                        status_code=502,
                    )
                parts = (candidates[0].get("content") or {}).get("parts") or []
                raw_text = "".join(p.get("text", "") for p in parts)
                if not raw_text.strip():
                    raise GeminiUpstreamError(
                        "Gemini API returned an empty text payload.",
                        code="GEMINI_EMPTY_RESPONSE",
                        status_code=502,
                    )
                cleaned = self._strip_markdown_fences(raw_text)
                try:
                    parsed = json.loads(cleaned)
                except json.JSONDecodeError as exc:
                    raise GeminiUpstreamError(
                        f"Gemini returned invalid JSON: {exc}",
                        code="GEMINI_INVALID_JSON",
                        status_code=502,
                    ) from exc
                if not isinstance(parsed, dict):
                    raise GeminiUpstreamError(
                        "Gemini JSON root must be an object.",
                        code="GEMINI_INVALID_JSON",
                        status_code=502,
                    )
                return parsed

            except httpx.TimeoutException as exc:
                last_exc = GeminiUpstreamError(
                    "Gemini API request timed out.",
                    code="GEMINI_TIMEOUT",
                    status_code=504,
                )
                logger.warning("Gemini timeout on attempt %s/%s", attempt, attempts)
                if attempt < attempts:
                    await asyncio.sleep(0.4 * attempt)
                    continue
                raise last_exc from exc
            except httpx.RequestError as exc:
                last_exc = GeminiUpstreamError(
                    f"Network error contacting Gemini API: {exc}",
                    code="GEMINI_NETWORK_ERROR",
                    status_code=502,
                )
                if attempt < attempts:
                    await asyncio.sleep(0.4 * attempt)
                    continue
                raise last_exc from exc
            except GeminiUpstreamError as exc:
                last_exc = exc
                if exc.code == "GEMINI_TRANSIENT_ERROR" and attempt < attempts:
                    await asyncio.sleep(0.4 * attempt)
                    continue
                raise

        assert last_exc is not None
        raise last_exc

    async def extract_requirements(self, raw_text: str) -> dict[str, Any]:
        system_prompt = (
            "You are BriefReady's Requirement Intelligence Extraction Engine (Module 1). "
            "Convert raw unstructured client text into structured JSON. "
            "NEVER smooth over ambiguity or invent unstated facts. "
            "For every extracted item, include an exact verbatim substring from the input as `source_quote` "
            "(empty string ONLY for Missing requirements omitted by the client). "
            "Return JSON with shape:\n"
            "{\n"
            '  "requirements": [\n'
            "    {\n"
            '      "requirement_id": "REQ-01",\n'
            '      "title": "short title",\n'
            '      "description": "clear requirement statement",\n'
            '      "category": "functional|non_functional|role|constraint|deadline|deliverable",\n'
            '      "source_quote": "verbatim substring from client text or empty for Missing",\n'
            '      "state": "Confirmed|Unclear|Missing|Conflict",\n'
            '      "depends_on": ["REQ-xx"],\n'
            '      "ambiguous_terms": ["simple", "modern"]\n'
            "    }\n"
            "  ]\n"
            "}"
        )
        user_prompt = f"Raw Client Text:\n\"\"\"\n{raw_text}\n\"\"\""
        return await self._generate_json(system_prompt, user_prompt)

    async def generate_two_readings(
        self,
        requirement: RequirementNode,
        all_requirements: list[RequirementNode],
    ) -> dict[str, Any]:
        system_prompt = (
            "You are BriefReady's Context-Aware Two Readings & Trade-Off Engine (Modules 2 & 3). "
            "Given an ambiguous or unclear requirement and project context, produce TWO distinct, "
            "contextually plausible interpretations (Reading A = minimal/lean, Reading B = comprehensive/full-featured). "
            "Do NOT guess screen counts, table counts, or priority numbers—Python computes those from the graph. "
            "Provide qualitative criteria scores (0 to 10) for alignment, feasibility, ux, dependency_impact, scalability "
            "plus trade-off explanations, risks, and benefits. "
            "Return JSON with shape:\n"
            "{\n"
            '  "reading_a": {\n'
            '    "interpretation_title": "...",\n'
            '    "summary": "...",\n'
            '    "implied_functionality": ["..."],\n'
            '    "scope_inclusions": ["..."],\n'
            '    "scope_exclusions": ["..."],\n'
            '    "dependencies": ["REQ-xx or module"],\n'
            '    "assumptions": ["..."],\n'
            '    "scores": {"requirement_alignment": 7.5, "technical_feasibility": 9.0, "user_experience": 7.0, "dependency_impact": 8.5, "scalability": 6.0},\n'
            '    "trade_off_explanation": "...",\n'
            '    "risks": ["..."],\n'
            '    "benefits": ["..."]\n'
            "  },\n"
            '  "reading_b": { "...same fields..." },\n'
            '  "advisory_recommendation": "Reading A|Reading B|Clarify First",\n'
            '  "advisory_rationale": "..."\n'
            "}"
        )
        ctx = "\n".join(
            f"- {r.requirement_id} [{r.state}/{r.approval_status}]: {r.title} — {r.description}"
            for r in all_requirements
        )
        user_prompt = (
            f"Target Requirement:\n"
            f"ID: {requirement.requirement_id}\n"
            f"Title: {requirement.title}\n"
            f"Description: {requirement.description}\n"
            f"Verbatim Source Quote: {requirement.source_quote}\n"
            f"Ambiguous Terms: {', '.join(requirement.ambiguous_terms)}\n\n"
            f"Full Project Context:\n{ctx}"
        )
        return await self._generate_json(system_prompt, user_prompt)

    async def reconcile_reply(
        self,
        reply_text: str,
        existing_requirements: list[RequirementNode],
    ) -> dict[str, Any]:
        system_prompt = (
            "You are BriefReady's Interactive Update & Contradiction Engine (Module 4). "
            "Analyze the new client reply against existing requirements. "
            "Identify additions, modifications, removals, and contradictions. "
            "Every change MUST include an exact verbatim `source_quote` from the reply text. "
            "Return JSON with shape:\n"
            "{\n"
            '  "changes": [\n'
            "    {\n"
            '      "change_kind": "addition|modification|removal|contradiction",\n'
            '      "target_requirement_id": "REQ-xx or null for additions",\n'
            '      "title": "...",\n'
            '      "proposed_description": "...",\n'
            '      "category": "functional|non_functional|role|constraint|deadline|deliverable",\n'
            '      "source_quote": "verbatim quote from reply_text",\n'
            '      "depends_on": ["REQ-xx"],\n'
            '      "conflict_explanation": "why it contradicts or expands approved scope",\n'
            '      "proposed_resolution": "actionable merge suggestion"\n'
            "    }\n"
            "  ]\n"
            "}"
        )
        existing_txt = "\n".join(
            f"- {r.requirement_id} [state={r.state}, approval={r.approval_status}, v{r.version}]: "
            f"{r.title} -> {r.description} (quote: {r.source_quote!r})"
            for r in existing_requirements
        )
        user_prompt = (
            f"Existing Requirements:\n{existing_txt}\n\n"
            f"New Client Reply:\n\"\"\"\n{reply_text}\n\"\"\""
        )
        return await self._generate_json(system_prompt, user_prompt)
