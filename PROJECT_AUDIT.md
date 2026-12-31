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

---

## 5. Post-MVP Bug-Fix Review Update (2026-12-31)

**Note:** Sections 1–4 record the original Round 1 greenfield audit. The application is now implemented per `ARCHITECTURE.md`, `API_CONTRACTS.md`, and `DEVELOPMENT_STATUS.md`.

### Completed Fixes
- **Open conflicts excluded from Approved Brief** (`backend/app/services/brief_generator.py`): requirements with `state == "Conflict"` or referenced by an `Open` Conflict Card are excluded from `confirmed_requirements`, `deliverables_checklist`, and approved interpretations; they remain listed as unresolved. Regression test added.
- **Empty approval selection no longer merges staged changes** (`backend/app/services/m5_diff_gate.py`): `ApproveMerge` applies only staged added/modified/removed lines present in `approved_req_ids`; an empty list approves nothing beyond explicitly resolved conflicts. Regression tests added for empty selection, explicit selection, and conflict-only resolution.
- **KeepPrevious / RequestClarification correctness** (`backend/app/services/m5_diff_gate.py`, `backend/app/services/m4_reconcile.py`, `backend/app/models/schemas.py`): added optional nullable `ConflictCard.previous_state` recorded at M4; `KeepPrevious` restores prior requirement states via card/history/snapshot while preserving descriptions, quotes, and history; `RequestClarification` resolves open Conflict Cards and moves affected items to `state="Unclear"` with `approval_status="NeedsClarification"`; `KeepApproved` no longer promotes unapproved items. Regression tests added for both gate actions and conflict-resolution paths.

### Verification Results (Actual)
- Backend: `pytest` — **13 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `vitest` — **5 passed** across 2 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- API compatibility: response changes are additive/optional (`ConflictCard.previous_state`); existing API contracts remain compatible and the frontend tests/build pass without frontend source changes.
- No new dependencies were introduced and no dependency manifests changed; `backend/.venv` and `frontend/node_modules` were installed from existing project configuration for verification only.

### Remaining Bugs / Gaps Observed
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 6. Workflow Improvements Update (2026-12-31)

### Completed Improvements
- **ConflictsPage RequestClarification action** (`frontend/src/pages/ConflictsPage.tsx`): added an open-conflict action that calls the existing `POST /api/v1/diff` gate action with `gate_decision.action="RequestClarification"` and the existing conflict-resolution payload; resolved cards show `RESOLVED (RequestClarification)` and a notice.
- **ScopeDiffPage safe selection handling** (`frontend/src/pages/ScopeDiffPage.tsx`): pending diff selections are initialized from selectable `added`/`modified`/`removed` lines on mount/reload and reset when the diff ID or workflow stage changes; conflicting/unchanged lines are not selectable; the page displays selected count or an explicit "No changes selected" warning; `Approve Merge` is disabled when nothing is selected and the handler guards with `EMPTY_MERGE_SELECTION`.
- **Preserve unselected staged changes** (`backend/app/services/m5_diff_gate.py`): after `ApproveMerge`, unselected staged lines are rebuilt into a follow-up `ScopeDiffProposal` with updated base/proposed versions, regenerated unchanged lines, and coherent `proposed_requirements`; remaining changes stay reviewable and mergeable in subsequent gate actions.
- **Tests**: backend regression test for partial-merge preservation/follow-up merge; frontend tests for clarification action, reload selection restoration, empty-selection guard, and preserved remaining selection after partial merge.

### Verification Results (Actual)
- Backend: `pytest` — **14 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `vitest` — **8 passed** across 2 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- API compatibility: no request/response schema removals or renames; `ApproveMerge` now returns `pending_diff` in `project_context` when unselected staged work remains (existing schema field reused).

### Remaining Limitations
- `ConflictsPage` non-clarification resolution buttons still send one conflict resolution via `ApproveMerge`; with multiple open conflicts, the backend requires all open conflicts resolved before that merge succeeds (409). `RequestClarification` resolves all open conflicts via the gate action.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 7. BQS Ambiguity Scoring Fix (2026-12-31)

### Root Cause
`compute_bqs()` in `backend/app/services/metrics.py` scored Ambiguity Resolution using `state != "Unclear" or requirement_id in decided_interpretations`. Because `Missing` and `Conflict` satisfy `state != "Unclear"`, those unresolved classifications were incorrectly counted as resolved. Duplicate requirement IDs in the requirements list could also be counted more than once across BQS components.

### Corrected Behaviour
- Deduplicate requirements by `requirement_id` (first occurrence wins) before computing all BQS components.
- Ambiguity Resolution counts only requirements where `state == "Confirmed"`, `approval_status == "Approved"`, and the requirement ID is not referenced by any `Open` Conflict Card.
- `Missing`, `Unclear`, `Conflict`, `Pending`, `Rejected`, and `NeedsClarification` requirements do not count as resolved, even if an interpretation is selected.
- Empty requirement lists return safe zero scores; total score remains clamped to `0..100`.
- Existing weighting/formula is unchanged: `0.25*Coverage + 0.25*Traceability + 0.20*DecisionCompleteness + 0.15*AmbiguityResolution + 0.15*ContradictionDetection`.

### Verification Results (Actual)
- Backend: `pytest` — **24 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **9 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New tests: 10 backend BQS regression tests in `backend/tests/test_engines_and_api.py`; 1 frontend display-consistency test in `frontend/src/test/BqsDisplay.test.tsx`.
- API compatibility: BQS response schema (`BQSBreakdown`, component names/weights/details shape) unchanged; only raw/weighted scores reflect the corrected resolution predicate.

### Remaining Limitations
- Duplicate requirement IDs remain invalid graph data; BQS deterministically uses the first occurrence for scoring while validation continues to flag duplicates.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 8. BQS Cross-Component Approval Semantics Fix (2026-12-31)

### Root Cause
`Decision Completeness` counted `approval_status == "Approved"` without checking classification state or open conflicts. As a result, `Missing + Approved`, `Open Conflict + Approved`, and `Unclear + Approved` inflated Decision Completeness and could contradict `Requirement Coverage`, `Ambiguity Resolution`, and `Contradiction Detection`.

### Corrected Behaviour
- Added shared `_is_genuinely_approved(requirement, open_conflict_ids)` requiring `state == "Confirmed"`, `approval_status == "Approved"`, and the requirement ID not referenced by any `Open` Conflict Card.
- `Decision Completeness` and `Ambiguity Resolution` both use this predicate: Missing/Unclear/Conflict/open-conflict/Pending/Rejected/NeedsClarification requirements are not counted as approved or resolved.
- `Confirmed + Approved` with no open conflict counts as both approved and resolved.
- Duplicate requirement IDs remain deduplicated by first occurrence before all components.
- Existing weights/formula unchanged (`25/25/20/15/15`); all scores remain clamped `0..100`.

### Verification Results (Actual)
- Backend: `pytest` — **27 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **9 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New regression tests: `test_bqs_missing_plus_approved_does_not_increase_decision_completeness`, `test_bqs_open_conflict_plus_approved_does_not_increase_decision_completeness`, `test_bqs_cross_component_consistency_for_mixed_approval_states`; existing open-conflict, unclear, mixed, boundary, and duplicate tests updated/strengthened.

### Remaining Limitations
- Superseded by §9: Decision Completeness and Ambiguity Resolution now use distinct predicates.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 9. BQS Semantic Distinction Update (2026-12-31)

### Rationale
Original HEAD semantics (and the final semantic audit) show two distinct component intents: `Decision Completeness` measures recorded human approval decisions, while `Ambiguity Resolution` measures whether ambiguity has actually been resolved. The prior shared predicate made both identical, effectively double-weighting one property.

### Final Predicates
- **Decision Completeness (20%):** `state not in ("Missing", "Conflict")` AND `approval_status == "Approved"` AND requirement ID not affected by any `Open` Conflict Card. `Unclear + Approved` counts as a recorded human approval.
- **Ambiguity Resolution (15%):** `state == "Confirmed"` AND `approval_status == "Approved"` AND requirement ID not affected by any `Open` Conflict Card. `Unclear` requirements (including `Unclear + Approved` or selected interpretations) do not count as resolved.
- **Invariant:** `Decision Completeness raw >= Ambiguity Resolution raw` always holds; Missing/open-conflict items inflate neither; duplicate IDs remain deduplicated by first occurrence; weights/formula remain `25/25/20/15/15` with total clamped `0..100`.

### Verification Results (Actual)
- Backend: `pytest` — **36 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **9 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New tests: parametrized `test_bqs_semantic_distinction_representative_cases` (8 cases) and `test_bqs_weights_and_total_formula_remain_unchanged`; existing unclear/mixed/cross-component tests updated for distinct semantics and `Decision Completeness >= Ambiguity Resolution`.

### Remaining Limitations
- `Decision Completeness` intentionally credits `Unclear + Approved` as a recorded decision while `Ambiguity Resolution` remains strict; this is the agreed semantic distinction rather than a contradiction.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 10. API Security Hardening — Prompt Injection & Request Size Limits (2026-12-31)

### Security Findings
- All client-provided text was interpolated directly into Gemini prompts (triple-quote delimiters) without explicit untrusted-data boundaries or anti-injection rules; prompt injection was possible at the model layer.
- Gemini output validation only checked JSON root type and top-level keys in services; some malformed nested field types could crash or behave unexpectedly.
- Only `raw_text` / `reply_text` had character limits (`422 INPUT_TOO_LARGE`); no request-body byte limit existed for context-bearing JSON payloads (`/validate`, `/readings`, `/diff`, `/brief`, etc.).

### Implemented Fixes
- **`backend/app/llm/gemini_client.py`:** prepended `UNTRUSTED_DATA_SECURITY_RULES` to all system instructions; client/project text is JSON-encoded and escaped inside `<untrusted_data>` blocks in user prompts; added output shape validation (`_require_list_of_objects`, `_require_object`) raising `GEMINI_SCHEMA_ERROR`; `responseMimeType: application/json` retained.
- **`backend/app/services/m1_classification.py`, `m2_readings.py`, `m4_reconcile.py`:** hardened parsing of malformed model fields; deterministic quote verification, `Pending` approval defaults, and no auto-confirmation of generated assumptions remain in force.
- **`backend/app/core/request_size.py` + `main.py`:** pure-ASGI `RequestBodyLimitMiddleware` rejects oversized `Content-Length` or streamed bodies with HTTP `413` in the standard `{error:{code,message,details}}` envelope (`REQUEST_TOO_LARGE`); `create_app(settings=...)` wires custom settings to route dependencies.
- **`backend/app/core/config.py`, `.env.example`, `api/v1/routes.py`:** configurable `max_request_body_bytes` (default `1_000_000`, env `MAX_REQUEST_BODY_BYTES=1000000`); oversized `raw_text`/`reply_text` returns `413 INPUT_TOO_LARGE` before LLM calls.

### Verification Results (Actual)
- Backend: `pytest` — **45 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **9 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New tests: 9 security regression tests in `backend/tests/test_engines_and_api.py` (prompt wrapping/security rules; malicious injection auto-approval/fabricated evidence; invalid Gemini shapes; malformed readings types; assumptions not auto-confirmed; fabricated reconcile evidence; exact body boundary; oversized body before LLM; oversized raw text before LLM).

### Remaining Security Limitations
- Prompt injection cannot be completely eliminated; deterministic quote verification, server-side state rules, and explicit human approval gates are defense-in-depth controls, not a guarantee against all model manipulation.
- API remains unauthenticated (single-user local MVP); rate limiting is in-memory per process/IP; browser storage is unencrypted.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.
