# BriefReady — Missing Components & Architectural Gaps (`MISSING_COMPONENTS_REPORT.md`)

**Repository:** `https://github.com/sabariscodes/BRIEF-READY`

---

## 1. Essential Before Hackathon Submission

1. **Automated CI Workflow (`.github/workflows/ci.yml`):** Run `pytest -v`, `npm test -- --run`, `npx tsc -b && npm run build`, and `npm audit` on every push/PR so regressions (like Node 26 `localStorage` test failures) are caught automatically.
2. **Production Deployment Config (`Dockerfile` / `render.yaml` / `vercel.json`):** No deployment manifests or SPA rewrite rules (`vercel.json` for React Router `/readings`, `/brief`, etc.) exist in the repo yet. Refreshing a non-root route on Vercel will 404 without a rewrite rule.
3. **Python Dependency Audit (`pip-audit`):** `pip-audit` is not installed/configured in `backend/pyproject.toml` dev dependencies.
4. **Live Evaluation Harness (`eval/`):** Experiments 1–4 from the Round 1 proposal (Two Readings vs plain question, $P = 0.6B + 0.4D$ vs expert ranking, 20-reply contradiction benchmark) are not yet scripted in the repo.

---

## 2. Important for Production Readiness

5. **Persistent Server-Side Database + Migrations:** Replace browser-only `localStorage` + `IndexedDB` with PostgreSQL + Alembic migrations so projects survive browser resets and support multi-device access.
6. **Authentication, Authorization & Project Isolation:** Add user accounts (OAuth/JWT) and per-project tenant isolation before exposing `/api/v1/*` publicly.
7. **Distributed Rate Limiting:** Replace in-memory `SlidingWindowRateLimiter` with Redis-backed rate limiting for multi-worker uvicorn deployments.
8. **LLM Provider Refactor (`BaseHTTPJSONLLMClient`):** Extract shared retry/JSON-parsing logic out of `GeminiClient` and `GroqClient`.
9. **Observability & Error Tracking:** Add OpenTelemetry tracing / Sentry integration and Prometheus metrics for LLM latency, token usage, and fallback frequency.
10. **End-to-End (E2E) Browser Tests:** Add Playwright tests covering the full 7-stage "Demo Moment" against a live FastAPI server.

---

## 3. Future Enhancements

11. **No-Login Shareable Client Links:** Tokenized read/respond links so clients can directly answer Two Readings cards without developer copy-paste relay.
12. **Multi-Modal Intake (PDF / Audio / Image):** Document parsing for RFPs and meeting transcripts.
13. **External PM Integrations:** Export approved briefs and diff tasks to Jira, Linear, or GitHub Issues.
14. **Data Retention & GDPR Export/Delete Endpoints:** Server-side project export and hard-delete APIs.
