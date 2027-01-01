from typing import Any


class BriefReadyError(Exception):
    """Base application error carrying machine-readable code and HTTP status."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class GeminiNotConfiguredError(BriefReadyError):
    def __init__(self) -> None:
        super().__init__(
            code="GEMINI_API_KEY_MISSING",
            message=(
                "GEMINI_API_KEY is not configured in the backend environment. "
                "Set GEMINI_API_KEY in backend/.env to run live AI analysis."
            ),
            status_code=503,
        )


class GeminiUpstreamError(BriefReadyError):
    def __init__(
        self,
        message: str,
        code: str = "GEMINI_UPSTREAM_ERROR",
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=status_code, details=details)


class GroqNotConfiguredError(BriefReadyError):
    def __init__(self) -> None:
        super().__init__(
            code="GROQ_API_KEY_MISSING",
            message=(
                "GROQ_API_KEY is not configured in the backend environment. "
                "Set GROQ_API_KEY in backend/.env to run live AI analysis."
            ),
            status_code=503,
        )


class GroqUpstreamError(BriefReadyError):
    def __init__(
        self,
        message: str,
        code: str = "GROQ_UPSTREAM_ERROR",
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=status_code, details=details)


class ValidationConflictError(BriefReadyError):
    def __init__(
        self,
        message: str,
        code: str = "STATE_TRANSITION_CONFLICT",
        status_code: int = 409,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=status_code, details=details)
