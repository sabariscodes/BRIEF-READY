# BriefReady — Implementation Roadmap (`IMPLEMENTATION_ROADMAP.md`)

## Phase 1 — Audit, Architecture, Schemas & Shared Project Context
- Complete `PROJECT_AUDIT.md`, `ARCHITECTURE.md`, `API_CONTRACTS.md`, `IMPLEMENTATION_ROADMAP.md`, `DEVELOPMENT_STATUS.md`.
- Initialize `backend/` (Python 3.12 + `uv`, FastAPI, Pydantic v2, pytest) and `frontend/` (React, TypeScript, Vite, Tailwind, React Router, Axios, Vitest).
- Implement canonical Pydantic v2 models (`SharedProjectContext`, `RequirementNode`, `InterpretationRecord`, `DecisionRecord`, `ConflictCard`, `ScopeDiffProposal`, `VersionSnapshot`, `ApprovedProjectBrief`).

## Phase 2 — M1 Classification Engine & Deterministic Evidence Verification
- Build Gemini structured JSON client with timeout, retry, error codes, and zero frontend exposure.
- Implement deterministic quote normalizer/verifier (`quote_verified`, unsupported claim flagging).
- Implement `POST /api/v1/analyze` and `POST /api/v1/validate` + unit/edge-case tests.

## Phase 3 — M2 Two Readings & Dependency Graph Scope Calculator
- Build directed dependency graph analyzer (`depends_on`, cycle detection, downstream reachability).
- Build deterministic graph-based Scope Strip calculator (`screens`, `tables`, `dependencies`).
- Implement M2 Two Readings generator + 5 non-binary choice handlers (`SelectA`, `SelectB`, `SelectBoth`, `Other`, `Unsure`).

## Phase 4 — M3 Decision Support Engine & Priority Formula (`P = 0.6B + 0.4D`)
- Implement deterministic `B` (blocking impact) and `D` (scope divergence) normalization (`0..1`).
- Implement configurable 5-criteria weighted trade-off evaluator and advisory recommendation formatter.
- Implement `POST /api/v1/readings` covering generation, evaluation, and explicit human decision recording.

## Phase 5 — M4 Interactive Update Engine & Conflict Cards
- Implement reply parsing, mapping to existing `REQ-*` IDs, addition/modification/removal/contradiction detection.
- Enforce immutable approved-version invariant and Conflict Card creation (`POST /api/v1/reconcile`).

## Phase 6 — M5 Scope Diff, Approval Gate & Version Snapshots
- Implement 8-step pull-request governance workflow (`Propose → Validate → Impact → Diff → Review → Resolve Conflicts → Human Approval → Merge`).
- Build state transition validator and append-only `VersionSnapshot` generator (`POST /api/v1/diff`).

## Phase 7 — Assumption Meter, Decision Replay, BQS & Approved Brief
- Implement deterministic BQS (`25/25/20/15/15`) and weighted Assumption Meter.
- Implement strict approved-only Project Brief generator + deliverables checklist (`POST /api/v1/brief`).

## Phase 8 — Frontend (All 11 Pages), End-to-End Integration & Verification
- Build dark navy/slate + white/neutral + blue/teal SaaS interface across all 11 routes.
- Wire `SharedProjectContext` (`localStorage` + IndexedDB snapshots) cleanly to all 6 backend endpoints.
- Provide explicitly badged Seed Demo Projects (clearly separated from live Gemini analysis).
- Run complete backend pytest suite, frontend Vitest suite, TypeScript/Vite production build, and live end-to-end API workflow tests.
