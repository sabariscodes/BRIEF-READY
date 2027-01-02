# BriefReady — API Contracts (`API_CONTRACTS.md`)

**Base URL:** `/api/v1`  
**Content-Type:** `application/json`  
**Validation:** Strict Pydantic v2 request/response schemas.

---

## 1. System Readiness

### `GET /api/v1/health`
Returns service health and backend-only AI configuration status (never exposes secrets).

**Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "briefready-backend",
  "version": "1.0.0",
  "gemini_configured": false,
  "gemini_model": "gemini-2.5-flash"
}
```

---

## 2. Core Pipeline Endpoints

### `POST /api/v1/analyze` — M1 Extraction & Classification
Converts raw unstructured client text into structured `RequirementNode` objects with deterministic verbatim quote verification and dependency validation.

**Request:**
```json
{
  "project_id": "proj-1",
  "project_name": "E-Commerce Storefront",
  "raw_text": "Build a modern e-commerce website with a simple checkout process...",
  "existing_context": null
}
```
**Response (`200 OK`):**
```json
{
  "project_context": { "...": "Updated SharedProjectContext" },
  "extracted_count": 6,
  "unverified_quote_count": 0,
  "warnings": []
}
```
**Errors:** `422` (empty/invalid text), `503` (`GEMINI_API_KEY_MISSING`), `502`/`504` (`GEMINI_UPSTREAM_ERROR` / timeout).

---

### `POST /api/v1/validate` — Deterministic Evidence & Graph Validation
Re-runs deterministic validation on a `ProjectContext`: quote verification against stored `raw_inputs`, dependency existence checks, circular dependency detection, invalid state transitions, and recalculated `BQS` + `Assumption Meter`.

**Request:**
```json
{
  "project_context": { "...": "SharedProjectContext" }
}
```
**Response (`200 OK`):**
```json
{
  "valid": true,
  "project_context": { "...": "Validated SharedProjectContext" },
  "issues": [
    {
      "severity": "warning",
      "code": "CIRCULAR_DEPENDENCY",
      "requirement_id": "REQ-03",
      "message": "Cycle detected: REQ-03 -> REQ-04 -> REQ-03"
    }
  ],
  "bqs": { "...": "BQSBreakdown" },
  "assumption_meter": { "...": "AssumptionMeter" }
}
```

---

### `POST /api/v1/readings` — M2 Two Readings & M3 Priority / Trade-Offs
Generates or evaluates Two Readings (`Reading A` vs. `Reading B`) for unclear requirements, calculates deterministic graph-computed Scope Strips (`screens`, `tables`, `dependencies`), calculates deterministic priority `P = 0.6B + 0.4D`, and returns configurable weighted trade-off evaluations. Also supports recording explicit human selection (`SelectA`, `SelectB`, `SelectBoth`, `Other`, `Unsure`) and weighted criteria configuration.

**Request:**
```json
{
  "project_context": { "...": "SharedProjectContext" },
  "requirement_id": "REQ-02",
  "action": "generate",
  "weights": {
    "requirement_alignment": 0.25,
    "technical_feasibility": 0.20,
    "user_experience": 0.20,
    "dependency_impact": 0.20,
    "scalability": 0.15
  },
  "human_decision": null
}
```
*(When `action == "decide"`, `human_decision` records `selected_option`, `rationale`, `owner`, `custom_explanation`.)*

**Response (`200 OK`):**
```json
{
  "project_context": { "...": "Updated SharedProjectContext" },
  "interpretation": { "...": "InterpretationRecord with deterministic ScopeStrips" },
  "decision_evaluation": { "...": "DecisionComparison with P = 0.6B + 0.4D" }
}
```

---

### `POST /api/v1/reconcile` — M4 Interactive Update & Conflict Detection
Processes a subsequent client reply against the current `SharedProjectContext`. Verifies reply quotes deterministically, maps changes to existing `REQ-*` IDs, traces downstream `depends_on` impact, generates `ConflictCard`s for any conflict/modification touching approved items without overwriting them, and builds a candidate `ScopeDiffProposal`.

**Request:**
```json
{
  "project_context": { "...": "SharedProjectContext" },
  "reply_text": "Customers should track their previous orders in their accounts."
}
```
**Response (`200 OK`):**
```json
{
  "project_context": { "...": "Updated SharedProjectContext with open ConflictCards & pending_diff" },
  "conflicts_created": [ "...": "ConflictCard[]" ],
  "proposed_changes_count": 2,
  "reply_quote_warnings": []
}
```

---

### `POST /api/v1/diff` — M5 Scope Diff & Approval Gate
Computes or resolves the pull-request-style `ScopeDiffProposal` across the 8-step workflow (`Propose → Validate → Impact → Diff → Review → Resolve Conflicts → Human Approval → Merge`).

**Request:**
```json
{
  "project_context": { "...": "SharedProjectContext" },
  "action": "apply_gate",
  "gate_decision": {
    "action": "ApproveMerge",
    "conflict_resolutions": [
      {
        "conflict_id": "CONF-01",
        "resolution": "AdoptNew",
        "rationale": "Client confirmed account order tracking is mandatory",
        "owner": "Developer"
      }
    ],
    "approved_req_ids": ["REQ-02", "REQ-07"],
    "reviewer": "Rajeswaran D",
    "note": "Merged v2 after client confirmation"
  }
}
```
*(Actions: `compute`, `apply_gate` with `ApproveMerge | KeepPrevious | RequestClarification`.)*

**Response (`200 OK`):**
```json
{
  "project_context": { "...": "Updated SharedProjectContext + new VersionSnapshot" },
  "scope_diff": { "...": "ScopeDiffProposal" },
  "snapshot_created": { "...": "VersionSnapshot or null" }
}
```
**Errors:** `409 Conflict` if `ApproveMerge` is attempted while unresolved conflicts remain for targeted items, or `422` on invalid approval state transition.

---

### `POST /api/v1/brief` — Approved Brief, BQS & Assumption Meter
Generates the structured editable Project Brief strictly from approved context, computes deterministic `BQS` and `Assumption Meter`, and optionally returns a specific historical snapshot view for Decision Replay.

**Request:**
```json
{
  "project_context": { "...": "SharedProjectContext" },
  "snapshot_version": null
}
```
**Response (`200 OK`):**
```json
{
  "brief": { "...": "ApprovedProjectBrief (sections + markdown)" },
  "bqs": { "...": "BQSBreakdown" },
  "assumption_meter": { "...": "AssumptionMeter" },
  "replay_version": 2
}
```

---

## 3. Centralized Error Schema

All non-2xx errors return a uniform envelope:
```json
{
  "error": {
    "code": "GEMINI_API_KEY_MISSING",
    "message": "GEMINI_API_KEY is not configured in the backend environment.",
    "details": {}
  }
}
```
