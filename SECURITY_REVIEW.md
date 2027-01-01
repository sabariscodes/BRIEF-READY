# BriefReady — Security Review (`SECURITY_REVIEW.md`)

**Date:** 2027-01-01  
**Branch:** `audit/hardening-and-fixes`  
**Scope:** Backend FastAPI (`backend/`), Frontend React/Vite (`frontend/`), LLM Integration (`groq_client.py`, `gemini_client.py`), and Vercel Deployment (`vercel.json`, `api/index.py`).

## 1. Implemented Security Controls
- **Backend-Only LLM Secrets:** `GROQ_API_KEY` and `GEMINI_API_KEY` are loaded exclusively via `pydantic-settings` in `backend/app/core/config.py`. Zero keys exist in `frontend/src`, `frontend/dist`, or Git history.
- **Prompt Injection Defenses:** `UNTRUSTED_DATA_SECURITY_RULES` prepended to LLM system prompts; client text is JSON-encoded inside `<untrusted_data>` tags; model outputs are strictly validated against expected JSON root types and Pydantic v2 schemas.
- **Trust Boundary Enforcement:** LLM outputs never directly approve requirements or overwrite `Confirmed + Approved` items; `quote_verified` is computed deterministically in Python; `M5` gates all scope changes behind explicit human actions.
- **Request Size Limits:** `RequestBodyLimitMiddleware` rejects payloads exceeding `MAX_REQUEST_BODY_BYTES` (default `1,000,000` bytes) with `HTTP 413 REQUEST_TOO_LARGE`, and route checks enforce `max_input_chars` (`30,000`) before LLM calls.
- **Security Headers:** All API responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cache-Control: no-store`, and `X-Request-ID` (plus `Strict-Transport-Security` from Vercel).
- **CORS Restrictions:** `CORSMiddleware` allows only configured `CORS_ORIGINS` plus Vercel's `VERCEL_URL` / `VERCEL_PROJECT_PRODUCTION_URL`; disallowed origins receive no `Access-Control-Allow-Origin` header.

## 2. Known Security & Persistence Limitations (Honest Assessment)
- **No Authentication / Multi-User Isolation:** Single-user MVP without login or server-side authorization.
- **Browser-Local Storage Only:** `localStorage` (`briefready.projects.v1`) and IndexedDB (`briefready_snapshots_db`) are unencrypted and local to the user's browser; clearing browser data deletes local projects.
- **Instance-Local Rate Limiter:** `SlidingWindowRateLimiter` (`60` req / `60s` per IP) is in-memory per Python process; on Vercel serverless, rate-limit counters reset across cold-started or parallel lambda instances.
- **Locked Frontend Dependencies:** `npm audit` reports `10` pre-existing advisories (`4` moderate, `3` high, `3` critical) in locked transitive dependencies (`package-lock.json` left intact to avoid breaking Vite/Vitest compatibility).
- **Single Live Provider:** `GEMINI_API_KEY` is currently unset in Vercel (`gemini_configured: false`), leaving Groq as the sole live provider in production until configured.
