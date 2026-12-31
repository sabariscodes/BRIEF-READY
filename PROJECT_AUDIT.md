# BriefReady — Repository Audit (`PROJECT_AUDIT.md`)

**Audit Date:** 2026-12-31  
**Workspace:** `c:\Users\gmh08\OneDrive\Pictures\Desktop\MEDHACK`  
**Phase:** Round 1 Proposal → Round 2 MVP Implementation

---

## 1. Existing Workspace Inventory

Inspected workspace root (`Get-ChildItem -Force`):

| Artifact | Size | Status | Purpose |
|---|---:|---|---|
| `2.pptx` | 92,758 bytes | Present | Earlier 15-slide Round 1 proposal deck |
| `BriefReady_15Slides.pptx` | 1,116,475 bytes | Present | Final 15-slide Round 1 proposal deck with visuals and team roles |

### Findings
- **Frontend:** None implemented yet (greenfield React + TypeScript + Vite + Tailwind CSS build required).
- **Backend:** None implemented yet (greenfield Python 3.11+ / FastAPI / Pydantic v2 service required).
- **Schemas / APIs / Tests:** None present yet.
- **Preservation Policy:** Keep `2.pptx` and `BriefReady_15Slides.pptx` completely untouched in the repository root.

---

## 2. Host Toolchain Verification

| Tool | Version / Binary | Location | Notes |
|---|---|---|---|
| Node.js | `v22.19.0` | `C:\Program Files\nodejs\node.exe` | Ready for Vite + React + TypeScript |
| npm | `10.9.3` | `C:\Program Files\nodejs\npm.cmd` | Package management for frontend |
| uv | `0.10.10` | `C:\Users\gmh08\.local\bin\uv.exe` | Fast Python env & dependency manager |
| Python | `3.12.13` | `C:\Users\gmh08\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe` | Meets `Python 3.11+` requirement |
| Git | Installed | `C:\Program Files\Git\cmd\git.exe` | Version control available |
| `GEMINI_API_KEY` | Not set in shell | Environment | Must be configured via `backend/.env` (backend-only) |

---

## 3. Architectural Gaps Identified vs. Round 1 Proposal

Because no application code exists yet, the entire Round 1 design must be engineered coherently across a strict three-layer boundary:

1. **AI Proposal Layer (Gemini API — Backend Only):** Extracts raw requirements, generates Two Readings (`A` vs. `B`) qualitative implications, evaluates trade-off rationale, and parses subsequent client replies.
2. **Deterministic Validation & Graph Engine (Python + FastAPI + Pydantic v2):**
   - Verifies every `source_quote` verbatim (whitespace/case-normalized) against original raw text (`quote_verified: bool`).
   - Enforces separation of classification `state` (`Confirmed | Unclear | Missing | Conflict`) from `approval_status` (`Pending | Approved | Rejected | NeedsClarification`).
   - Computes dependency-graph scope consequences (`screens`, `tables`, `dependencies`), priority formula `P = 0.6B + 0.4D`, weighted trade-off scores, `Assumption Meter`, and `BQS` deterministically.
   - Prevents silent overwrites of approved decisions via `ConflictCard` locks and pull-request-style `ScopeDiff` merges + append-only `VersionSnapshot`s for `Decision Replay`.
3. **Human Decision Layer (React + TypeScript SPA):**
   - Single-user browser persistence (`localStorage` + IndexedDB snapshots) as the Shared Project Context.
   - All 11 proposal screens wired to live FastAPI REST endpoints (`/api/v1/analyze`, `/validate`, `/readings`, `/reconcile`, `/diff`, `/brief`).
   - Explicit demo-data labeling (`is_demo: true`) so seeded walkthroughs never masquerade as live Gemini analysis.

---

## 4. Audit Conclusions

- **Clean Greenfield Start:** Zero conflicting legacy code or broken partial routes to untangle.
- **Immediate Priority:** Establish `backend/` and `frontend/` skeletons, strict Pydantic v2 shared-context contracts, deterministic engines first, and automated tests at every phase.
