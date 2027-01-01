# BriefReady — Vercel Single-Project Deployment Report (`VERCEL_DEPLOYMENT_REPORT.md`)

**Repository:** `https://github.com/sabariscodes/BRIEF-READY`  
**Branch:** `audit/hardening-and-fixes`  
**Vercel Project:** `briefready` (`prj_QtH5WARIloycAGRCd5byAW1SzrUm`)  
**Public Production URL:** `https://briefready-six-lime.vercel.app`  
**Latest Deployment ID:** `dpl_C31q4xhJJCiHidjTiXCm8PfE1rFx` (`READY`)

---

## 1. Architecture Implemented (Single Origin, One Vercel Project)

BriefReady is deployed as a **single Vercel project** serving both the React + Vite SPA and the Python FastAPI backend on the same origin (`https://briefready-six-lime.vercel.app`):

- **`vercel.json` (root):**
  - `buildCommand`: `cd frontend && npm install && npm run build`
  - `outputDirectory`: `frontend/dist`
  - `functions["api/index.py"]`: `maxDuration: 60`, `excludeFiles: "{frontend/node_modules/**,frontend/src/**,backend/tests/**,reports/**}"`
  - `rewrites`:
    1. `/api/(.*)` → `/api/index.py` (FastAPI ASGI serverless function)
    2. `/(.*)` → `/index.html` (Vite React Router SPA fallback)
- **`api/index.py`:** Adds `backend/` to `sys.path` and exports `app` from `app.main`.
- **`requirements.txt`:** Declares the production FastAPI/Pydantic/HTTPX dependencies for Vercel's Python runtime.
- **`backend/app/core/config.py`:** Automatically includes `VERCEL_URL` and `VERCEL_PROJECT_PRODUCTION_URL` in `cors_origins_list`.
- **`frontend/src/api/client.ts`:** Uses `import.meta.env.VITE_API_BASE_URL || '/api/v1'` (same-origin `/api/v1` in production; zero localhost URLs, zero secrets in `VITE_*`).

---

## 2. Environment Variables

| Variable | Target | Status | Notes |
| :--- | :--- | :--- | :--- |
| `LLM_PROVIDER` | `production`, `preview` | **Configured (`auto`)** | Prefers Groq when `GROQ_API_KEY` is set, else Gemini, with automatic `FallbackLLMClient` failover |
| `GROQ_API_KEY` | `production`, `preview` | **Pending User Entry in Vercel Dashboard** | Add in Vercel Project → Settings → Environment Variables |
| `GEMINI_API_KEY` | `production`, `preview` | **Pending User Entry in Vercel Dashboard** | Add in Vercel Project → Settings → Environment Variables |

---

## 3. Serverless Limitations Documented

1. **In-Memory Rate Limiter:** `SlidingWindowRateLimiter` operates per warm serverless function instance rather than globally across concurrent cold-started instances; replace with Upstash Redis for strict global rate limiting.
2. **Function Timeout:** `maxDuration` is configured to `60` seconds for `api/index.py`; Groq/Gemini client timeouts are `30s`/`25s`.
