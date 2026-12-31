# BriefReady

**From Ambiguous Client Requests to Informed Project Decisions**

> **Core Invariant:** `AI Proposes → Deterministic Code Validates → Humans Approve`

BriefReady is an AI-powered requirement intelligence and decision-support platform designed for pre-contract and pre-development alignment. It identifies confirmed, unclear, missing, and conflicting statements in client requests, generates side-by-side **Two Readings** with graph-computed scope consequences, ranks ambiguities with deterministic priority `P = 0.6B + 0.4D`, guards approved decisions behind **Conflict Cards**, and governs changes through **Scope-as-a-Pull-Request** diffs and **Decision Replay**.

---

## Architecture & Docs
- [PROJECT_AUDIT.md](PROJECT_AUDIT.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [API_CONTRACTS.md](API_CONTRACTS.md)
- [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md)
- [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md)

---

## Running Locally

### 1. Backend (Python 3.12 + FastAPI + Pydantic v2)
1. Copy `backend/.env.example` to `backend/.env` and set your backend-only `GEMINI_API_KEY`:
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
2. Start the FastAPI server:
   ```powershell
   cd backend
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```
3. Run backend automated tests:
   ```powershell
   cd backend
   .\.venv\Scripts\pytest.exe -v
   ```

### 2. Frontend (React + TypeScript + Vite + Tailwind)
1. Start the Vite dev server (proxies `/api` to `http://127.0.0.1:8000`):
   ```powershell
   cd frontend
   npm run dev
   ```
2. Run frontend automated tests and production build:
   ```powershell
   cd frontend
   npm test
   npm run build
   ```
