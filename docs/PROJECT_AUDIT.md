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
- Per-card conflict resolution previously required all open conflicts resolved in one request; fixed in §11.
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

---

## 11. Sequential Per-Card Conflict Resolution Fix (2026-12-31)

### Root Cause
`ApproveMerge` rejected any request where open conflicts remained outside the submitted `conflict_resolutions` list (`UNRESOLVED_CONFLICTS_ON_MERGE`), so the three-card ConflictsPage workflow could not resolve CONF-01, CONF-02, CONF-03 sequentially. `RequestClarification` also resolved all open cards at once instead of honoring per-card submissions.

### Implemented Fix
- Added `_validate_conflict_resolutions()` in `m5_diff_gate.py`: rejects duplicate conflict IDs (`DUPLICATE_CONFLICT_RESOLUTION`), unknown IDs (`CONFLICT_NOT_FOUND`), and already-resolved cards (`CONFLICT_ALREADY_RESOLVED`) with HTTP 409.
- `ApproveMerge` now allows conflict-resolution-only requests (empty `approved_req_ids`/`rejected_req_ids`) to resolve a subset of cards; staged scope merges still return `409 UNRESOLVED_CONFLICTS_ON_MERGE` while other conflicts remain open.
- Targeted `RequestClarification` resolves only selected `conflict_resolutions` cards; whole-diff legacy behavior remains when `conflict_resolutions` is empty.
- Resolved cards preserve `original_approved_statement`, `affected_requirement_ids`, and `downstream_impact` (REQ-06 remains linked downstream of CONF-01); other cards stay Open unchanged; histories/versions follow existing resolution rules; partial resolution preserves remaining conflict lines in `pending_diff`.
- `ConflictsPage.tsx` adds an in-flight ref guard and disables card actions while a request is running to prevent duplicate/overlapping submissions.

### Verification Results (Actual)
- Backend: `pytest` — **49 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **9 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New backend tests: sequential 3-card resolution (AdoptNew → KeepApproved → MergeCustom) with downstream REQ-06 preservation; duplicate/already-resolved rejection including API 409; staged-merge gate preserved; targeted sequential RequestClarification.

### Remaining Limitations
- Duplicate protection is per-request and against persisted context state; stateless API cannot globally deduplicate concurrent stale-context submissions.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 12. Replay / Scope Diff Consistency Fix (2026-12-31)

### Verified Issues Addressed
- Stale pending diff metadata after version bumps (M3 decisions did not rebase pending diff).
- Conflict resolutions not consistently creating decision records/snapshots for KeepPrevious and RequestClarification; Replay UI omitted conflict decisions/conflict states and historical activity.
- Historical replay leaked current `brief_overrides`; snapshot omitted historical activity.
- Assumption Meter did not deduplicate requirement IDs or exclude open-conflict affected downstream requirements like BQS.

### Implemented Fix
- **Pending diff validation/rebase:** `validate_pending_diff_metadata()` (409 `STALE_PENDING_DIFF`) validates `base_version`, `proposed_version`, and `diff_id`; `rebase_pending_diff()` preserves staged changes while re-basing; M3 `decide` rebases pending diff to new version.
- **Conflict audit:** `DecisionRecord` optional `conflict_id`, `resolution_choice`, `downstream_impact`; all conflict resolution paths append structured decisions with reviewer/timestamp/rationale and create version snapshots (`M5_KEEP_PREVIOUS`, `M5_REQUEST_CLARIFICATION`, enriched `M5_APPROVE_MERGE` summaries). Original statements/downstream impacts retained.
- **Historical replay:** `VersionSnapshot` optional `activity_log` + `brief_overrides` (defaults for old snapshots); replay uses snapshot overrides, ignores current overrides, returns current context unchanged; `ReplayPage` renders conflict states, conflict decisions, and historical activity.
- **Metrics:** Assumption Meter deduplicates requirements and excludes Open Conflict Card affected IDs (including downstream); BQS weights/formula unchanged; stored/replayed metrics align for new snapshots.

### Verification Results (Actual)
- Backend: `pytest` — **52 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **9 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New tests: `test_stale_pending_diff_metadata_rejected_before_gate`, `test_assumption_meter_deduplicates_and_excludes_open_conflict_affected_downstream`, `test_replay_scope_diff_consistency_end_to_end` (three sequential resolutions, replay visibility, REQ-02 staging, M3 rebase to DIFF-15, approval to v15, v14 retention, metric equality, no current-state mutation).

### Remaining Limitations
- Legacy snapshots lack `activity_log`/`brief_overrides` and load with empty defaults (old historical activity unavailable); pre-formula-change stored metric totals may differ from replay recomputation.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 13. Rationale Completeness & Duplicate Decision Prevention (2026-12-31)

### Root Causes
- Conflict-resolution backend paths stored caller `rationale` verbatim; incomplete strings (e.g. `Resolved CONF-03 via`) or generic defaults lacked conflict ID/resolution choice.
- M3 human decision submission had no duplicate check, and ReadingsPage lacked an in-flight decision guard, allowing repeated identical `Unsure` decisions/records.

### Implemented Fixes
- **Rationale normalization:** Added `_complete_conflict_rationale()` used by `AdoptNew`, `KeepApproved`, `MergeCustom`, `KeepPrevious` (`KeepApproved` decision choice), and `RequestClarification`; new decisions always include conflict ID and resolution choice while preserving custom rationale text, reviewer/owner, timestamp, requirement ID, and downstream impact. Existing historical snapshot decisions are untouched.
- **Duplicate human decisions:** M3 compares the latest decision for the requirement (`selected_option`, `rationale`, `owner`) before mutating and returns 409 `DUPLICATE_DECISION`; different choices/rationales remain recordable. `ReadingsPage` adds an in-flight `useRef` guard, disables decision buttons during submission, shows submitting state for `Unsure`, and displays duplicate errors clearly.
- **Backward compatibility:** Historical snapshots preserve existing decisions/rationale verbatim (including incomplete legacy strings); replay never mutates current state.

### Verification Results (Actual)
- Backend: `pytest -q` — **57 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **10 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New tests: `test_conf03_adopt_new_produces_complete_rationale`, `test_all_conflict_resolution_choices_store_complete_audit_info`, `test_historical_snapshot_rationale_is_not_backfilled_or_mutated`, `test_duplicate_human_decision_is_prevented_and_different_decisions_allowed`, `test_duplicate_human_decision_api_returns_409`; frontend test `prevents repeated decision submissions and displays duplicate decision errors`.

### Remaining Limitations
- Legacy snapshots with incomplete rationales remain stored/displayed as-is by design (no backfill/rewrite).
- Duplicate detection is against latest decision per requirement in submitted context; stateless concurrent stale-context requests remain globally undedupable without server persistence.
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 14. Stale Decision Context Warning & Decision Support/Replay Audit (2026-12-31)

### Root Causes
- M2 reading text is frozen at generation time, but `InterpretationRecord`/`DecisionRecord` did not record which project context/requirement versions it was generated and approved under. Later requirement updates (e.g., deadline 30 → 15 days) left approved Reading A wording misleading with no warning.
- Existing Decision Support duplicate protection and snapshot/version behavior required audit assertions; stale-context handling did not exist.

### Implemented Fixes
- **Context metadata (backward-compatible optional fields):** `InterpretationRecord` now captures `source_context_version`, `source_requirement_versions`, and `decision_context_version`; `DecisionRecord` captures `context_version`. M2 records source context; M3 records decision context post-decision. Historical interpretations/snapshots retain original fields/values and are never rewritten.
- **Frontend warning (`utils/decisionContext.ts`):** Evaluates approved interpretation drift using decision context version, non-target source requirement versions/sets, and legacy timestamp fallback. `ReadingsPage`, `DecisionSupportPage`, and `BriefPage` show “Approved interpretation used an earlier project context” warning, display current requirement context separately, and preserve original decision wording/evidence (no fabricated decisions). Decision log shows `Context` version.
- **Decision Support audit:** Verified duplicate identical submissions return 409 `DUPLICATE_DECISION` without mutation/version/snapshot changes; genuinely different decisions record normally; each success increments version/snapshot exactly once; reviewer/rationale preserved.
- **Decision Replay audit:** Verified snapshots immutable, historical requirement descriptions/decisions/conflicts/activity preserved, current brief overrides do not leak, and stored vs replayed BQS/Assumption Meter match via tests.

### Verification Results (Actual)
- Backend: `pytest -q` — **58 passed**, 1 warning (third-party Starlette/httpx deprecation), 0 failed.
- Frontend: `npm test -- --run` — **11 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated).
- New tests: backend `test_approved_reading_a_context_is_preserved_when_deadline_changes` (+ strengthened duplicate-decision snapshot/no-mutation assertions); frontend stale-context warning test on Two Readings and Decision Support preserving original 30-day wording alongside current 15-day requirement.

### Remaining Limitations
- Legacy interpretations without context metadata rely on timestamp fallback; context changes without revision timestamps may not trigger a warning.
- Warning is metadata/version-based (earlier project context), not semantic diffing of exact changed words.
- Legacy snapshots with incomplete rationales remain stored/displayed as-is by design (no backfill/rewrite).
- `npm audit` reports 10 pre-existing vulnerabilities in the locked frontend dependency tree.

---

## 15. Approved Brief Stale-Context Warning & Clarification Separation (2026-12-31)

### Parser / Build Investigation
- Inspected `frontend/src/pages/ReadingsPage.tsx` around line 427. The current syntax (`onClick={() => handleDecision('Custom')}`) is valid; `tsc -b && vite build` and Vitest parse the file cleanly. The reported Vite/Babel parser error was not reproducible against the current working file (consistent with a stale HMR/editor state). No functionality, controls, or code was removed.

### Implemented Fixes
- **Backend Approved Brief warnings:** `ApprovedProjectBrief` now includes optional `interpretation_context_warnings` computed from interpretation context metadata (with legacy timestamp fallback). Each warning preserves original wording, identifies the requirement and source/current context version, and lists current approved deadline/deliverable context. Original interpretations and decisions are not rewritten.
- **Frontend Approved Brief:** `BriefPage` renders every approved interpretation with its original Reading A/B wording and a per-interpretation `Context warning` when generated under an earlier project context. For REQ-02, the preserved 30-day wording is shown alongside the current 15-day approved deadline and a statement that the interpretation was not rewritten or reconfirmed by the client.
- **Clarification separation:** `BriefPage` groups `Approved Interpretations` separately from `Approved Reading Decisions`, `Conflict Resolution Decisions`, and `Clarification Requests — Not Approved Interpretations`. Repeated historical `Unsure / Request Clarification` records remain preserved/visible in the clarification group and are labeled as not approved scope/interpretations or client reconfirmation.
- **Data preservation:** No browser storage reset, historical snapshot/decision edits, or current-state mutation; no commit/push/merge; no dependency changes.

### Verification Results (Actual)
- Backend: `pytest -q` — **58 passed**, 1 third-party Starlette/httpx deprecation warning, 0 failed.
- Frontend: `npm test -- --run` — **12 passed** across 3 test files, 0 failed.
- Frontend production build: `tsc -b && vite build` — succeeded (`dist/` generated); parser error not present.
- `git diff --check` — clean (exit 0).
- New/updated tests: backend `test_approved_reading_a_context_is_preserved_when_deadline_changes` now asserts the Approved Brief warning payload/current 15-day deadline; frontend test verifies REQ-02 warning + original 30-day wording/current 15-day deadline + clarification group preserving repeated requests.
- Browser verification was not performed; validation was automated tests/build only.

### Remaining Limitations
- Warnings are context-metadata/version-based (not semantic text diffing), so they communicate that an earlier interpretation context differs rather than enumerating exact changed words.
- Clarification requests remain historical decision records; the UI separates them clearly, but backend still returns all `decisions_and_rationale` in one list for backward compatibility.
- Legacy snapshots with incomplete rationales and legacy interpretations without context metadata retain earlier fallback limitations noted in §14.

---

## 16. v16 Legacy Stale-Context Warning Follow-Up (2026-12-31)

### Root Cause (Why v16 showed no warning)
- The v16 browser project has an approved REQ-02 interpretation whose original wording references the 30-day timeline, created before context metadata existed (`source_context_version=None`, `source_requirement_versions={}`). Approving it at v16 sets `decision_context_version=16`.
- Backend `_is_interpretation_context_stale()` checked version equality first and only entered the legacy fallback when `decision_context_version is None`; it therefore returned `False` and `interpretation_context_warnings` was **absent from the `/api/v1/brief` API response**. Frontend `evaluateInterpretationContext()` had the same gate.
- Even when a warning existed, `BriefPage` rendered it only in the right-side Approved Interpretations panel, not inside the Confirmed & Human-Approved Scope section beside REQ-02.

### Fix
- `backend/app/services/brief_generator.py`: added unconditional deadline-duration mismatch detection between approved interpretation wording and current approved deadline/deliverable descriptions (e.g. 30-day vs 15-day), plus legacy fallback for changed deadline history; warning payload now includes `earlier_deadline_mentions` and current deadline context with original-wording preservation wording.
- `frontend/src/utils/decisionContext.ts`: mirrored duration mismatch detection/structure (`earlierDeadlineMentions`, `currentDeadlineContext`) independent of metadata.
- `frontend/src/pages/BriefPage.tsx`: renders `Stale context warning` directly inside the confirmed REQ-02 card as well as the Approved Interpretations panel, explicitly separating earlier 30-day decision context from current approved 15-day deadline and preserving original wording/source quote without implying client reconfirmation.

### Verification Results (Actual)
- Backend `pytest -q`: **59 passed**, 1 third-party warning. New test `test_v16_legacy_approved_reading_at_current_version_warns_about_30_vs_15_day_context` verifies service output and actual `POST /api/v1/brief` response warning payload/30-day/15-day/current deadline/original wording.
- Frontend `npm test -- --run`: **13 passed** across 3 files. New test checks warning inside the Confirmed & Human-Approved Scope section for the legacy v16 REQ-02 scenario.
- Build: `tsc -b && vite build` passed; `git diff --check` clean.
- Conclusion: warning was missing from the API response and also not rendered in Confirmed Scope; both paths are fixed. Browser-local storage was not accessed/reset; verification used deterministic API/test/build checks, not browser-session inspection.
