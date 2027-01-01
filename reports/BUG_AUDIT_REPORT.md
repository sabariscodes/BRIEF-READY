# BriefReady — Bug Audit Report (`BUG_AUDIT_REPORT.md`)

**Repository:** `https://github.com/sabariscodes/BRIEF-READY`  
**Audit Branch:** `audit/hardening-and-fixes`

---

## 1. Confirmed Bugs

### `BUG-FE-01` — Stale Project Metadata Drafts in `SettingsPage`
- **File & Line:** `frontend/src/pages/SettingsPage.tsx:14-16`
- **Affected Module:** Frontend — Project Settings
- **Severity:** **High**
- **Description:** `nameDraft` and `clientDraft` were initialized with `useState(activeProject?.name || '')` without a `useEffect` syncing on `activeProject?.project_id` changes.
- **Reproduction Steps:**
  1. Open `/settings` with no active project (or project A active).
  2. Click **Load Seed Demo Project** (or switch projects in the sidebar).
  3. Observe that `Project Name` and `Client Name` inputs remain empty/stale.
- **Expected Behaviour:** Inputs immediately reflect the newly active project's `name` and `client_name`.
- **Actual Behaviour:** Inputs retain stale initial state; saving overwrites or leaves metadata out of sync.
- **Root Cause:** Missing `useEffect` synchronization when `activeProject` changes.
- **Recommended Fix:** Sync `nameDraft`, `clientDraft`, and `savedMsg` in `useEffect` keyed on `activeProject?.project_id`, `activeProject?.name`, and `activeProject?.client_name`.
- **Fix Status:** **Implemented** (`frontend/src/pages/SettingsPage.tsx:19-23`).
- **Test Evidence:** `frontend/src/test/SettingsPage.test.tsx` (`syncs project name and client draft fields when loading seed demo project`) — **PASS**.

---

### `BUG-FE-02` — Frontend Test Suite Failure on Node 25+/26+ (`window.localStorage` Undefined)
- **File & Line:** `frontend/src/test/setup.ts:1`
- **Affected Module:** Frontend — Vitest / jsdom Test Harness
- **Severity:** **High**
- **Description:** On Node `v26.13.0`, Vitest `jsdom` throws `ExperimentalWarning: localStorage is not available because --localstorage-file was not provided`, leaving `window.localStorage` undefined.
- **Reproduction Steps:** Run `npm test -- --run` in `frontend/` on Node v26.13.0.
- **Expected Behaviour:** All 23 baseline frontend tests pass.
- **Actual Behaviour:** **22 of 23 tests failed** (`7/8` test files) with `TypeError: Cannot read properties of undefined (reading 'clear')`.
- **Root Cause:** Node 26's experimental `localStorage` getter overrides jsdom's storage when `--localstorage-file` is absent, and `setup.ts` did not provide a fallback `Storage` polyfill.
- **Recommended Fix:** Add a deterministic in-memory `Storage` polyfill in `frontend/src/test/setup.ts` when `typeof window.localStorage?.clear !== 'function'`.
- **Fix Status:** **Implemented** (`frontend/src/test/setup.ts:3-39`).
- **Test Evidence:** Re-running `npm test -- --run` after fix (see `TEST_AND_VERIFICATION_REPORT.md`).

---

### `BUG-FE-03` — Unnecessary Context Re-Renders in `ProjectProvider`
- **File & Line:** `frontend/src/context/ProjectContext.tsx:115-127`
- **Affected Module:** Frontend — Global State (`ProjectContext`)
- **Severity:** **Medium**
- **Description:** The `ProjectStoreValue` object passed to `ProjectStoreContext.Provider` was recreated on every render without `useMemo`.
- **Reproduction Steps:** Trigger any state update inside `ProjectProvider` (e.g., `refreshHealth`); all `useProjectStore()` consumers re-render even when their dependencies haven't changed.
- **Expected Behaviour:** Context value reference stays stable unless state slices change.
- **Actual Behaviour:** New object reference on every render.
- **Root Cause:** Missing `useMemo` wrapper around `value`.
- **Recommended Fix:** Wrap `value` in `useMemo` with explicit dependency array.
- **Fix Status:** **Implemented** (`frontend/src/context/ProjectContext.tsx:114-140`).
- **Test Evidence:** Verified via `npx tsc -b`, `npm run build`, and `vitest`.

---

### `BUG-FE-04` — Duplicate IndexedDB Writes & Orphaned Snapshots on Project Deletion
- **File & Line:** `frontend/src/context/ProjectContext.tsx:87-99`, `frontend/src/storage/projectStorage.ts:62-84`
- **Affected Module:** Frontend — Persistence (`localStorage` + IndexedDB)
- **Severity:** **Medium**
- **Description:** `upsertProject` called `persistSnapshotsToIndexedDB`, and `useEffect([activeProject])` immediately called it a second time. Furthermore, `deleteProject(id)` removed the project from `localStorage` state but never deleted its snapshots from IndexedDB.
- **Expected Behaviour:** Snapshots are persisted once per update and cleaned up from IndexedDB when a project is deleted.
- **Actual Behaviour:** Double IndexedDB transaction on upsert; orphaned snapshot records remain indefinitely after delete.
- **Root Cause:** Redundant persistence call in `upsertProject` and missing IndexedDB delete helper.
- **Recommended Fix:** Remove duplicate call in `upsertProject`; add `deleteProjectSnapshotsFromIndexedDB(id)` and invoke it in `deleteProject`.
- **Fix Status:** **Implemented** (`frontend/src/storage/projectStorage.ts:86-105`, `frontend/src/context/ProjectContext.tsx:87-98`).

---

### `BUG-BE-01` — Unbounded Memory Growth in `SlidingWindowRateLimiter`
- **File & Line:** `backend/app/core/rate_limiter.py:13-29`
- **Affected Module:** Backend — Rate Limiter
- **Severity:** **Medium**
- **Description:** `_hits: dict[str, deque[float]]` accumulated keys indefinitely and never evicted expired client IP entries.
- **Expected Behaviour:** Stale IP entries are evicted and total tracked keys remain bounded.
- **Actual Behaviour:** Memory grows monotonically under unique client IPs.
- **Root Cause:** Missing key-eviction and `max_keys` cap.
- **Recommended Fix:** Add `max_keys` cap and `_evict_stale_keys(cutoff)` when inserting new keys at capacity.
- **Fix Status:** **Implemented** (`backend/app/core/rate_limiter.py:10-44`).
- **Test Evidence:** `backend/tests/test_hardening.py::test_rate_limiter_evicts_stale_keys_within_cap` — **PASS**.

---

## 2. Suspected Defects (Not Yet Confirmed at Runtime)

1. **`SUSP-BE-01` (`backend/app/core/request_size.py:30-56`):** `RequestBodyLimitMiddleware` buffers all request chunks in `messages: list[Message]` in memory before replaying. Under many concurrent 999 KB requests, this could cause memory spikes; streaming validation or `uvicorn --limit-concurrency` is recommended for production.
2. **`SUSP-FE-01` (`frontend/src/pages/BriefPage.tsx`):** At 1,032 lines, `BriefPage.tsx` mixes brief rendering, override editing, and replay state; splitting into subcomponents would reduce regression risk.
3. **`SUSP-AI-01` (`backend/app/llm/groq_client.py:116`):** `GroqClient._generate_json` directly invokes `GeminiClient._strip_markdown_fences`, coupling the two providers.
