# BriefReady — Architecture Audit (`ARCHITECTURE_AUDIT.md`)

**Repository:** `https://github.com/sabariscodes/BRIEF-READY`  
**Audit Branch:** `audit/hardening-and-fixes`  
**Core Invariant:** `AI Proposes → Deterministic Python Validates → Humans Approve`

---

## 1. Existing Architecture

BriefReady is a decoupled **React 18 + TypeScript + Vite** SPA communicating over REST (`/api/v1/*`) with a stateless **Python + FastAPI + Pydantic v2** backend. All project state (`SharedProjectContext`) is persisted client-side in `localStorage` (`briefready.projects.v1`) with `VersionSnapshot` mirroring in IndexedDB (`briefready_snapshots_db`).

```mermaid
flowchart TB
    subgraph FE["Frontend (React 18 + TypeScript + Vite + Tailwind)"]
        UI["11 Pages (Dashboard, Intake, Analysis, Readings, Decisions, Updates, Conflicts, Diff, Replay, Brief, Settings)"]
        CTX["ProjectContext + localStorage + IndexedDB"]
        API_C["Axios Client (src/api/client.ts)"]
        UI --> CTX
        UI --> API_C
    end

    subgraph BE["Backend (FastAPI + Pydantic v2)"]
        MW["Middleware: RequestBodyLimit (1MB) -> CORS -> RequestID + RateLimiter + Security Headers"]
        RT["API Router (/api/v1/*)"]
        M1["M1: Classification + Evidence Verifier"]
        M2["M2: Two Readings + Graph Scope Calculator"]
        M3["M3: Decision Support (P = 0.6B + 0.4D)"]
        M4["M4: Interactive Update + Conflict Hold"]
        M5["M5: Scope Diff + Approval Gate"]
        MET["Metrics (BQS, Assumption Meter, Snapshots) + Brief Generator"]
        FB["FallbackLLMClient (Auto Failover)"]
        MW --> RT
        RT --> M1 & M2 & M3 & M4 & M5 & MET
        M1 & M2 & M4 --> FB
    end

    subgraph AI["External AI Providers (Backend-Only Keys)"]
        GROQ["Groq API (openai/gpt-oss-120b)"]
        GEM["Gemini API (gemini-2.5-flash)"]
    end

    API_C -- "HTTPS JSON" --> MW
    FB -- "Primary" --> GROQ
    FB -- "Secondary Fallback" --> GEM
```

---

## 2. Module Dependency Map

| Layer | Module / File | Depends On | Responsibility |
| :--- | :--- | :--- | :--- |
| **API / Middleware** | `backend/app/main.py` | `routes.py`, `config.py`, `rate_limiter.py`, `request_size.py` | App factory, middleware, security headers, global error envelopes |
| **Router** | `backend/app/api/v1/routes.py` | `schemas.py`, `gemini_client.py`, `groq_client.py`, `m1`–`m5`, `validation.py`, `brief_generator.py` | Endpoint routing + `FallbackLLMClient` provider selection |
| **AI Clients** | `backend/app/llm/gemini_client.py`, `groq_client.py` | `config.py`, `exceptions.py`, `schemas.py`, `httpx` | Structured JSON extraction, untrusted data wrapping, retries |
| **Core Deterministic** | `evidence.py`, `graph_engine.py`, `requirement_integrity.py`, `metrics.py`, `validation.py` | `schemas.py` | Quote substring verification, cycle/overlap detection, $P = 0.6B + 0.4D$, BQS, Assumption Meter |
| **Workflow Engines** | `m1_classification.py`, `m2_readings.py`, `m3_decision.py`, `m4_reconcile.py`, `m5_diff_gate.py`, `brief_generator.py` | `evidence.py`, `graph_engine.py`, `metrics.py`, `requirement_integrity.py` | End-to-end 5-module orchestration and approved-only brief generation |
| **Frontend State** | `frontend/src/context/ProjectContext.tsx`, `storage/projectStorage.ts` | `api/client.ts`, `types/briefready.ts`, `seedDemoProject.ts` | `localStorage` + IndexedDB persistence, active project & metrics sync |

---

## 3. Architectural Strengths

1. **Strict Trust Boundary:** `AI Proposes → Deterministic Python Validates → Humans Approve` is genuinely enforced in code (`m1_classification.py`, `evidence.py`, `graph_engine.py`, `m4_reconcile.py`, `m5_diff_gate.py`).
2. **Evidence-First Verification:** `verify_quote_against_text()` normalizes whitespace/punctuation and flags unverified AI claims rather than letting hallucinations enter approved scope.
3. **Immutable Conflict Hold:** `m4_reconcile.py` never silently overwrites `Approved` requirements; open conflicts block `ApproveMerge` (`409`) unless explicitly resolved.
4. **Prompt Injection Wrapping:** Both `GeminiClient` and `GroqClient` wrap client input in `<untrusted_data>` with JSON escaping (`<`, `>`, `\u2028`, `\u2029`) and highest-priority system rules.
5. **Clean Pydantic v2 Schemas:** Strict request/response validation and uniform `{error: {code, message, details}}` error envelopes.

---

## 4. Architectural Weaknesses & Tight Coupling

1. **LLM Client Duplication:** `GroqClient` duplicates retry loops, schema checks, and directly calls `GeminiClient._strip_markdown_fences` (`groq_client.py:116`), creating tight coupling between sibling providers.
2. **Stateless Client-Side Persistence:** Passing the entire `SharedProjectContext` on every API call limits multi-user collaboration, auditability, and scales poorly as `snapshots` and `activity_log` grow.
3. **In-Memory Single-Instance Rate Limiter:** `SlidingWindowRateLimiter` only protects a single worker process; multi-worker deployments do not share rate-limit state.
4. **Monolithic UI Pages:** Pages like `BriefPage.tsx` (1,032 lines) and `m5_diff_gate.py` (1,152 lines) bundle presentation, state derivation, and business formatting together.
5. **Missing Automated CI/CD:** No `.github/workflows` exist to run `pytest`, `vitest`, `tsc -b`, or dependency audits on PRs.

---

## 5. Improvements Implemented (on `audit/hardening-and-fixes`)

- **LLM Failover (`routes.py`):** Added `FallbackLLMClient` when `LLM_PROVIDER=auto` and both Groq and Gemini keys are configured, failing over on `502`/`503`/`504` upstream errors.
- **Output Token Bounding (`gemini_client.py`, `groq_client.py`):** Added `maxOutputTokens: 4096` / `max_tokens: 4096` to bound runaway LLM generation cost.
- **Bounded Rate Limiter & Proxy-Aware IP (`rate_limiter.py`, `main.py`):** Added `max_keys` eviction to prevent unbounded memory growth and `X-Forwarded-For` first-hop extraction.
- **HTTP Security Headers (`main.py`):** Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Cache-Control: no-store`.
- **Frontend Context & Storage Hygiene (`ProjectContext.tsx`, `projectStorage.ts`):** Memoized `ProjectProvider` value with `useMemo`, eliminated duplicate IndexedDB writes in `upsertProject`, and added `deleteProjectSnapshotsFromIndexedDB` on project deletion.

---

## 6. Remaining Architectural Risks

- **No Server-Side Database or Auth:** `SharedProjectContext` lives in browser `localStorage`; clearing browser data loses work unless backed by a server DB in Phase 2.
- **Multi-Worker Rate Limiting:** Replace in-memory `SlidingWindowRateLimiter` with Redis if scaling beyond 1 uvicorn worker.
- **Provider Client Refactor:** Extract a shared `BaseHTTPJSONLLMClient` so `GroqClient` does not import private helpers from `GeminiClient`.
