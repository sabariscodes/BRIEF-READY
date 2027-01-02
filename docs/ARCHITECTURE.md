# BriefReady — System Architecture (`ARCHITECTURE.md`)

**Core Invariant:** `AI Proposes → Deterministic Python Validates → Humans Approve`

---

## 1. High-Level Topology

```
┌───────────────────────────────────────────────────────────────────────────┐
│                    FRONTEND (React 18 + TypeScript + Vite)                │
│  Tailwind CSS • React Router • Axios API Client                           │
│  SharedProjectContext (localStorage + IndexedDB Snapshot Store)           │
│  11 Connected Views: Dashboard, Intake, Analysis, Two Readings,           │
│  Decision Support, Updates, Conflicts, Scope Diff, Replay, Brief, Settings│
└───────────────────────────────────────┬───────────────────────────────────┘
                                        │ HTTPS / JSON (REST /api/v1/*)
                                        ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                  BACKEND (Python 3.12 + FastAPI + Pydantic v2)            │
│  Middleware: CORS, Request ID & Structured Logging, Rate Limiter, Errors  │
│                                                                           │
│  ┌─────────────────────┐  ┌─────────────────────┐  ┌───────────────────┐  │
│  │ M1: Classification  │  │ M2: Two Readings    │  │ M3: Decision Supp.│  │
│  │ + Quote Verifier    │  │ + Graph Scope Calc  │  │ + P = 0.6B + 0.4D │  │
│  └─────────┬───────────┘  └──────────┬──────────┘  └─────────┬─────────┘  │
│            │                         │                       │            │
│  ┌─────────▼───────────┐  ┌──────────▼──────────┐  ┌─────────▼─────────┐  │
│  │ M4: Interactive     │  │ M5: Scope Diff      │  │ Deterministic BQS │  │
│  │ Update & Conflicts  │  │ & Approval Gate     │  │ Assumption & Brief│  │
│  └─────────────────────┘  └─────────────────────┘  └───────────────────┘  │
│                                        │                                  │
│                          ┌─────────────▼─────────────┐                    │
│                          │ GeminiService (Backend)   │                    │
│                          │ Structured JSON + Retries │                    │
│                          └─────────────┬─────────────┘                    │
└────────────────────────────────────────┼──────────────────────────────────┘
                                         │ Backend-Only GEMINI_API_KEY
                                         ▼
                             Google Gemini REST API
```

---

## 2. Single Source of Truth: `SharedProjectContext`

Every module reads and returns updates against a unified `ProjectContext` document:

- `project_id`, `name`, `client_name`, `created_at`, `updated_at`, `is_demo`
- `raw_inputs`: Immutable list of timestamped client texts (`intake` + `reply` sources with `input_id`)
- `requirements`: Map/list of `RequirementNode` objects (`id` stable, e.g., `REQ-01`), each separating:
  - `state`: `Confirmed | Unclear | Missing | Conflict`
  - `approval_status`: `Pending | Approved | Rejected | NeedsClarification`
  - `source_quote`, `source_input_id`, `quote_verified: bool`, `verification_note`
  - `depends_on: list[str]` (directed edges validated acyclic / cycle-flagged)
  - `implied_screens: int`, `implied_tables: int`, `category` (`functional | non_functional | role | constraint | deadline | deliverable`)
  - `version: int`, `history: list[RequirementRevision]`
- `interpretations`: `InterpretationRecord` objects keyed by `interpretation_id`, referencing `requirement_id` with `reading_a` / `reading_b` + deterministic `graph_scope_strip` + `review_status` (`Pending | SelectedA | SelectedB | SelectedBoth | Custom | Unsure`) + `custom_explanation`
- `decisions`: Append-only `DecisionRecord` log (`decision_id`, `requirement_id`, `alternatives`, `evaluation_results`, `priority_score`, `selected_option`, `rationale`, `owner`, `timestamp`)
- `conflicts`: `ConflictCard` records (`conflict_id`, `affected_requirement_ids`, `original_approved_statement`, `new_client_statement`, `new_input_id`, `new_quote_verified`, `conflict_explanation`, `downstream_impact`, `current_version`, `proposed_resolution`, `status: Open | Resolved`)
- `pending_diff`: Latest `ScopeDiffProposal` awaiting explicit human gate action
- `snapshots`: Immutable `VersionSnapshot` array powering **Decision Replay** (`version`, `timestamp`, `summary`, `trigger_action`, `requirements`, `interpretations`, `decisions`, `bqs`, `assumption_meter`)
- `activity_log`: Chronological audit entries
- `brief_edits`: Optional user-editable section overrides layered on top of generated approved brief

---

## 3. Module-by-Module Responsibility Split

### Module 1 — Intelligence Classification Engine (`services/m1_classification.py`, `services/evidence.py`)
- Calls `GeminiService.extract_requirements(raw_text)` with strict JSON schema.
- **Deterministic Evidence Verifier**: Normalizes whitespace (`re.sub(r'\s+', ' ', s).strip()`) and case (also strips smart quotes / outer punctuation if exact match fails while tracking match strength), checks substring presence inside original `raw_text`.
- Unverified quotes set `quote_verified = False`, attach `"Unsupported AI claim: quote not found verbatim in source text"` review flag, and force `approval_status = Pending`.
- Detects duplicate IDs/titles and validates `depends_on` references (flagging unknown refs or cycles cleanly).

### Module 2 — Context-Aware Two Readings Engine (`services/m2_readings.py`, `services/graph_engine.py`)
- Targets `Unclear` or high-impact vague requirements (`modern`, `simple`, `fast`, `secure`, etc.).
- Calls `GeminiService.generate_two_readings(...)` for `Reading A` and `Reading B` (`implied_functionality`, `scope_inclusions`, `scope_exclusions`, `dependencies`, `assumptions`).
- **Deterministic Graph Scope Calculator (`graph_engine.py`)**:
  - Builds directed graph from `requirements` + `depends_on` + proposed reading impact.
  - Computes `screen_count`, `db_table_count`, `dependency_edge_count`, and `downstream_affected_ids` purely from graph nodes and deterministic component rules — **never from LLM guesses**.
- Supports 5 non-binary actions: `SelectA`, `SelectB`, `SelectBoth`, `Other`, `Unsure`.

### Module 3 — Decision Support Engine (`services/m3_decision.py`)
- Evaluates alternatives (`Reading A`, `Reading B`, `Both`, etc.) on 5 weighted criteria:
  `requirement_alignment`, `technical_feasibility`, `user_experience`, `dependency_impact`, `scalability`.
- **Deterministic Priority Formula**: `P = 0.6 * B + 0.4 * D`
  - `B` (Blocking Impact, `0..1`): `len(reachable_downstream_blocked) / max(1, total_requirements - 1)`
  - `D` (Scope Divergence, `0..1`): normalized delta across requirements, screens, tables, and dependency edges between Reading A and Reading B.
- AI provides advisory rationale/trade-offs; final `selected_option`, `rationale`, and `owner` require explicit human submission.

### Module 4 — Interactive Update Engine (`services/m4_reconcile.py`)
- Processes follow-up client messages (`reply_text`).
- Calls `GeminiService.reconcile_reply(reply_text, existing_requirements)` to propose additions, modifications, removals, and contradictions mapped to existing `REQ-*` IDs.
- **Evidence Verification** runs on every reply statement against `reply_text`.
- **CRITICAL INVARIANT:** If a modification/removal/contradiction targets an item with `approval_status == "Approved"` (or already-decided interpretation), Module 4 **NEVER overwrites it**. It sets `state = "Conflict"` (or flags a conflict proposal), keeps the approved statement & `version` intact, traces downstream `depends_on` impact, and creates a `ConflictCard`.

### Module 5 — Scope Diff & Approval Gate (`services/m5_diff_gate.py`)
- Implements the 8-step pull-request governance flow (`Propose → Validate → Impact → Diff → Review → Resolve Conflicts → Human Approval → Merge`).
- Classifies every requirement line into `added`, `modified`, `removed`, `unchanged`, or `conflicting`, each carrying `source_quote` and `quote_verified`.
- Enforces valid state transitions and rejects merging open conflicts unless resolved explicitly (`ApproveMerge`, `KeepPrevious`, `RequestClarification`).
- On merge, increments `version`, appends `RequirementRevision`, creates an immutable `VersionSnapshot`, and updates `ProjectContext`.

### Deterministic Metrics & Brief (`services/metrics.py`, `services/brief_generator.py`)
- **BQS (0–100):** `0.25*Coverage + 0.25*Traceability + 0.20*DecisionCompleteness + 0.15*AmbiguityResolution + 0.15*ContradictionDetection`.
- **Assumption Meter (0–100%):** Blocking-impact-weighted percentage of scope still marked `Unclear`, `Missing`, `Conflict`, or `Pending` approval.
- **Approved Project Brief:** Built strictly from `approval_status == "Approved"` items; unapproved items appear strictly under `Unresolved Questions & Pending Risks`, never as confirmed scope.

---

## 4. Security, Resilience & Storage Boundaries

- `GEMINI_API_KEY` loaded solely in backend via `pydantic-settings` / `.env`.
- Backend enforces input length limits, per-IP in-memory sliding-window rate limiting, HTTP timeouts (`25s`), bounded retries (`2`), structured JSON logs, and centralized exception handlers.
- Frontend persists complete `ProjectContext` in `localStorage` (`briefready.projects.v1`) plus version snapshots mirrored in IndexedDB (`briefready_snapshots_db`) with safe fallback if IndexedDB is unavailable.
