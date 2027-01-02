# BriefReady — Deployment Verification (`DEPLOYMENT_VERIFICATION.md`)

**Date:** 2027-01-01  
**Vercel Project:** `briefready` (`prj_I8vKxl7rAPgd5pP4wARML7XeJZ7F`)  
**Primary Production URL:** `https://briefready-six-sigma.vercel.app`  
**Aliased URL:** `https://briefready-six-lime.vercel.app` *(SSO-gated for unauthenticated requests because `ssoProtection` is enabled for non-primary `.vercel.app` aliases)*

## 1. Architecture Verified on Vercel
- **Single-Project Deployment (`vercel.json`):**
  - Build command: `cd frontend && npm install && npm run build` → `frontend/dist`
  - Backend function: `api/index.py` → `backend/app/main.py:app` (`maxDuration: 60s`)
  - Rewrites: `/api/(.*)` → `/api/index.py`, `/(.*)` → `/index.html`

## 2. Live Production Verification Results (`https://briefready-six-sigma.vercel.app`)
- **SPA Routes (`200 OK` on direct load & reload):** `/`, `/intake`, `/analysis`, `/readings`, `/decisions`, `/updates`, `/conflicts`, `/diff`, `/replay`, `/brief`, `/settings` (0 browser console errors).
- **API Endpoints:**
  - `GET /api/v1/health` → `200 OK` (`llm_provider: "groq"`, `groq_configured: true`, `gemini_configured: false`)
  - `POST /api/v1/analyze` (invalid) → `422 REQUEST_VALIDATION_ERROR`
  - `POST /api/v1/analyze` (valid) → `200 OK` (live Groq `openai/gpt-oss-120b` extraction)
  - `POST /api/v1/validate` → `200 OK`
  - `POST /api/v1/readings` → `200 OK`
  - `POST /api/v1/reconcile` → `200 OK`
  - `POST /api/v1/diff` → `200 OK`
  - `POST /api/v1/brief` → `200 OK`
- **Rollback Procedure:** In Vercel Dashboard → `briefready` → Deployments, select any previous `READY` deployment marked `isRollbackCandidate: true` (e.g., `dpl_CjrSb8PskeD7x8LXs6VnL7LVBKvo`) and click **Promote to Production**.
