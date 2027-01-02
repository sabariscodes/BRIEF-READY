# BriefReady

**From Ambiguous Client Requests to Informed Project Decisions**

[![BriefReady CI](https://github.com/sabariscodes/BRIEF-READY/actions/workflows/ci.yml/badge.svg)](https://github.com/sabariscodes/BRIEF-READY/actions/workflows/ci.yml)
[![Live Demo](https://img.shields.io/badge/Live-Vercel-0f172a?logo=vercel)](https://briefready-six-sigma.vercel.app)
![Python](https://img.shields.io/badge/Python-3.12-3776ab?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Pydantic%20v2-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript%20%2B%20Vite-2563eb?logo=react&logoColor=white)

> **Core Invariant:** `AI Proposes → Deterministic Python Validates → Humans Approve`

BriefReady is an AI-powered requirement intelligence and decision-support platform for pre-contract and pre-development alignment. Rather than summarizing vague requests into one confident guess, BriefReady surfaces **Confirmed**, **Unclear**, **Missing**, and **Conflict** items linked to verbatim source quotes, generates side-by-side **Two Readings** with graph-computed scope consequences, prioritizes questions deterministically (`P = 0.6B + 0.4D`), locks prior approvals inside **Conflict Cards**, and governs scope changes through **Scope-as-a-Pull-Request** diffs and **Decision Replay**.

**Live App:** https://briefready-six-sigma.vercel.app

---

## Why BriefReady

One casual sentence hides two completely different software systems:

> *"Build a modern e-commerce website with a simple checkout process, secure payments, and fast delivery."*

- **Confirmed:** e-commerce storefront (`"e-commerce website"`)
- **Unclear:** `"simple checkout process"`, `"secure payments"`, `"fast delivery"`, `"modern"`
- **Missing:** payment gateway provider, guest vs. account rules, admin inventory/refund workflow
- **Two Readings (M2):** **Guest Checkout** (no auth, lightweight storefront) vs. **Account-Based Checkout** (login, profiles, saved addresses, order history, admin portal) — with screen, table, and dependency counts computed from the requirement graph, never guessed by the LLM.

---

## Architecture & Five-Module Workflow

```mermaid
flowchart LR
    Intake["Client Request Text"] --> M1["M1: Classification & Quote Check"]
    M1 --> M2["M2: Two Readings & Graph Scope"]
    M2 --> M3["M3: Decision Support (Advisory)"]
    M3 --> Human["Human Approval & Snapshot"]
    Reply["Follow-Up Client Reply"] --> M4["M4: Update & Conflict Guard"]
    M4 --> Conflict["Conflict Card Hold"]
    Conflict --> M5["M5: Scope Diff & Approval Gate"]
    Human --> Brief["Approved Brief, BQS & Replay"]
    M5 --> Brief
```

| Layer | Responsibility |
| --- | --- |
| **AI Layer** (Backend-only Groq `openai/gpt-oss-120b`, optional Gemini `gemini-2.5-flash` fallback) | Requirement extraction, Reading A/B proposals, trade-off narratives, and follow-up reply parsing. |
| **Deterministic Python** (FastAPI + Pydantic v2) | Verbatim `source_quote` verification, vagueness & SLA drift guards, dependency-graph Scope Strips, `P = 0.6B + 0.4D`, BQS (`25/25/20/15/15`), conflict locking, state transitions, and Scope Diff generation. |
| **Human Layer** (React + TypeScript UI) | Non-binary choices (`Reading A`, `Reading B`, `Select Both`, `Other / Explain`, `Unsure / Request Clarification`), Conflict Card resolution, and Scope Diff approval merges. |

---

## Core Algorithms & Governance

- **Priority Formula:** `P = 0.6B + 0.4D` (normalized `0–1`, never LLM-scored)
  - `B` = **Blocking Impact** — downstream requirements transitively blocked in `depends_on`
  - `D` = **Scope Divergence** — normalized delta in features, screens, tables, and dependency edges between Reading A and Reading B
- **Brief Quality Score (BQS):** Deterministic weighted completeness score (`0–100`) — **Requirement Coverage (25%)**, **Evidence Traceability (25%)**, **Decision Completeness (20%)**, **Ambiguity Resolution (15%)**, **Contradiction Detection (15%)**.
  - *Guardrail:* A high BQS measures brief completeness and quote verification — **not** client approval or guaranteed project success.
- **Assumption Meter:** Blocking-impact-weighted percentage of scope still marked *To Be Confirmed*.
- **Conflict Card Hold:** Contradictory follow-up replies (plus deterministic Reading A/B exclusion and SLA/deadline drift guards) lock the affected requirement in `Conflict` state and return HTTP `409` on un-resolved merges so approved versions are never silently overwritten.
- **Decision Replay:** Append-only version snapshots stored in browser `IndexedDB` allow inspecting the project brief as it stood at any historical decision point.

---

## API Endpoints

All endpoints live under `/api/v1` with Pydantic v2 validation, centralized error handling, request size guards, structured logging, and rate limiting.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service readiness and configured AI provider status (keys never exposed) |
| `POST` | `/api/v1/analyze` | **M1** — Extract requirements, verify quotes, flag ambiguous & missing items |
| `POST` | `/api/v1/validate` | Deterministic schema, quote, duplicate, and circular-dependency checks |
| `POST` | `/api/v1/readings` | **M2 / M3** — Generate Two Readings, graph Scope Strips, trade-offs, and record human decisions |
| `POST` | `/api/v1/reconcile` | **M4** — Process follow-up client replies and hold contradictions in Conflict Cards |
| `POST` | `/api/v1/diff` | **M5** — Generate Scope Diffs and execute Pull-Request-style approval gates |
| `POST` | `/api/v1/brief` | Generate Approved Project Brief, BQS, Assumption Meter, and historical Replay views |

---

## Repository Structure

```text
BRIEF-READY/
├── .github/
│   └── workflows/ci.yml              # Pytest, tsc, Vitest & Vite build CI
├── api/
│   └── index.py                      # Vercel serverless FastAPI entrypoint
├── backend/
│   ├── app/
│   │   ├── api/v1/routes.py          # REST endpoints
│   │   ├── core/                     # Config, errors, logging, rate limiter
│   │   ├── llm/                      # Backend-only Groq & Gemini clients
│   │   ├── models/schemas.py         # Pydantic v2 Shared Project Context schemas
│   │   └── services/                 # M1–M5 engines, evidence, graph, BQS, brief
│   ├── tests/                        # Automated pytest suite & eval_dataset.json
│   ├── .env.example                  # Backend env template (never commit .env)
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── api/client.ts             # Axios client
│   │   ├── components/               # AppShell, MetricPanels, StatusBadges
│   │   ├── context/ProjectContext.tsx# Shared client state & storage sync
│   │   ├── data/seedDemoProject.ts   # Built-in demo project (explicitly badged)
│   │   ├── pages/                    # Dashboard, Intake, Requirements, Readings,
│   │   │                             # Decisions, Updates, Conflicts, Diff, Replay,
│   │   │                             # Brief, Settings & Tutorial
│   │   ├── storage/projectStorage.ts # localStorage + IndexedDB persistence
│   │   ├── test/                     # Vitest unit & integration tests
│   │   └── utils/                    # Labels, health, timeline & context helpers
│   ├── package.json
│   └── vite.config.ts
├── docs/                             # Architecture, API, roadmap & eval docs
├── reports/                          # Historical audit & deployment reports
├── requirements.txt                  # Python deps for Vercel & CI
├── vercel.json                       # Same-origin SPA + FastAPI config
└── README.md
```

---

## Running Locally

### Prerequisites
- Python **3.11+** (tested on **3.12**)
- Node.js **20+** and `npm`
- A backend-only **Groq API key** (or optional **Google Gemini API key**)

### 1. Backend (FastAPI)

```powershell
# Copy the env template and add GROQ_API_KEY (and/or optional GEMINI_API_KEY)
Copy-Item backend\.env.example backend\.env

# Create/activate venv if needed, install deps, and start server
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

`LLM_PROVIDER=auto` uses **Groq** (`openai/gpt-oss-120b`) when `GROQ_API_KEY` is configured and falls back to **Google Gemini** (`gemini-2.5-flash`) when `GEMINI_API_KEY` is set.

Run backend tests (no live API keys required):

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

### 2. Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Vite runs at `http://127.0.0.1:5173` and proxies `/api` to `http://127.0.0.1:8000`.

Run frontend tests, type-check, and production build:

```powershell
cd frontend
npm test
npm run build
```

---

## Verification & Evaluation Status

| Check | Result | Notes |
| --- | --- | --- |
| Backend `pytest` | **124 passed** | Deterministic unit, integration, adversarial & multi-domain tests |
| Frontend `vitest` + build | **33 passed** (11 files) | TypeScript (`tsc -b`) + Vite production build green |
| Live Experiment 3 (`n = 20` replies) | **Run 1: 90.0% / Run 2: 100.0%** | **0/10 (`0.0%`) seeded conflicts merged** — see [docs/EVALUATION_EXPERIMENT_3.md](docs/EVALUATION_EXPERIMENT_3.md) |
| Live Multi-Domain Audit (4 domains) | **M1 27/28 · Val 4/4 · M2 27/28 · M3 16/16 · M4 7/8 · M5 8/8 · Brief 12/12** | E-Commerce, Healthcare, Fintech, EdTech; prompt fixes for `modern` extraction, Healthcare scope ordering & Confirmed-req exclusion re-verified live |
| Experiments 1, 2 & 4 | **Pending human study** | Require blind human/expert ratings; no synthetic scores fabricated |

> **LLM Variability Note:** While Python validation, graph scoring, BQS, and conflict gates are 100% deterministic, live LLM outputs can vary slightly between runs, and free-tier Groq enforces rate limits (`429`/`503` backoff retries).

---

## MVP Scope & Privacy

- **Single-User MVP Storage:** Projects live in browser `localStorage` (`briefready.projects.v1`) and `IndexedDB` (`briefready_snapshots_db`) — no server database is used. Clear saved projects anytime via **Settings → Delete Project** or browser site storage.
- **API Key & Data Handling:** API keys exist strictly in server environment variables and are never sent to the browser or committed to Git. Client text is forwarded to the configured LLM provider during extraction/reconciliation; the UI instructs users to omit passwords or sensitive PII.
- **Intentionally Out of Scope (Phase 2):** Multi-user collaboration, client login/shareable links, server database, PDF/audio intake, automated cost/hour estimates, and Jira sync.

---

## Production Deployment (Vercel)

BriefReady deploys the React/Vite SPA (`frontend/dist`) and FastAPI backend (`api/index.py` → `backend/app/main.py`) in one same-origin Vercel project configured via `vercel.json`:

1. Import `sabariscodes/BRIEF-READY` in Vercel (Root Directory: `.`).
2. Add backend-only environment variables (**Production & Preview**):
   - `LLM_PROVIDER=auto`
   - `GROQ_API_KEY` (required when using Groq)
   - `GEMINI_API_KEY` (optional for Gemini 2.5 Flash or Groq-to-Gemini failover)
3. Deploy — Vercel builds `frontend/dist`, routes `/api/*` to `api/index.py` (`maxDuration: 60s`), and excludes `docs/`, `reports/`, `frontend/src/`, `frontend/node_modules/`, and `backend/tests/` from the serverless function bundle.
4. Verify `GET https://briefready-six-sigma.vercel.app/api/v1/health` returns `200 OK`.

---

## Documentation Index

### Core Docs ([docs/](docs/))
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — System architecture & shared context design
- [API_CONTRACTS.md](docs/API_CONTRACTS.md) — Request/response schemas & endpoint contracts
- [IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) — Phased implementation plan
- [DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md) — Implementation status & milestones
- [PROJECT_AUDIT.md](docs/PROJECT_AUDIT.md) — Initial repository audit
- [SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) — Security hardening review
- [TEST_AND_EVALUATION_REPORT.md](docs/TEST_AND_EVALUATION_REPORT.md) — Test & multi-domain evaluation summary
- [EVALUATION_EXPERIMENT_3.md](docs/EVALUATION_EXPERIMENT_3.md) — Live 20-reply contradiction detection evaluation

### Audit & Deployment Reports ([reports/](reports/))
- [ARCHITECTURE_AUDIT.md](reports/ARCHITECTURE_AUDIT.md) · [BUG_AUDIT_REPORT.md](reports/BUG_AUDIT_REPORT.md) · [FINAL_ENGINEERING_ASSESSMENT.md](reports/FINAL_ENGINEERING_ASSESSMENT.md) · [FINAL_PRODUCTION_AUDIT.md](reports/FINAL_PRODUCTION_AUDIT.md) · [MISSING_COMPONENTS_REPORT.md](reports/MISSING_COMPONENTS_REPORT.md) · [SECURITY_VULNERABILITY_REPORT.md](reports/SECURITY_VULNERABILITY_REPORT.md) · [TEST_AND_VERIFICATION_REPORT.md](reports/TEST_AND_VERIFICATION_REPORT.md) · [VERCEL_DEPLOYMENT_REPORT.md](reports/VERCEL_DEPLOYMENT_REPORT.md) · [DEPLOYMENT_VERIFICATION.md](reports/DEPLOYMENT_VERIFICATION.md) · [POST_DEPLOYMENT_VERIFICATION.md](reports/POST_DEPLOYMENT_VERIFICATION.md)

---

## Team — Starkforge (MeetAndHack / BuildX)

| Member | Role |
| --- | --- |
| **Rajeswaran D** | Team Lead & Backend Architect — FastAPI, Pydantic v2 schemas, `quote_verified`, `P = 0.6B + 0.4D`, BQS & state invariants |
| **Sachin Kanna M** | AI & NLP Pipeline Engineer — M1 extraction, M2 Two Readings, trade-off narratives & M4 reply contradiction parsing |
| **Sabaris B** | Frontend & Interactive UI Lead — React/TypeScript/Tailwind UI, Reading Cards, Scope Strips, Conflict Cards, Scope Diff & Replay |
| **Tharani N** | Product UX & Evaluation Lead — Non-binary decision UX, Scope-as-a-PR flow, privacy guardrails & 4-experiment evaluation |

---

*BriefReady — Because a clear project begins with clear decisions.*
