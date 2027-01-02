# BriefReady — Test & Evaluation Report (`TEST_AND_EVALUATION_REPORT.md`)

**Date:** 2027-01-01  
**Branch:** `audit/hardening-and-fixes`  

## 1. Automated Test Suites
| Suite | Command | Result |
| :--- | :--- | :--- |
| **Backend (`pytest`)** | `cd backend && py -m pytest -v` | **120 passed** (115 original + 4 adversarial/E2E + 1 multi-domain benchmark) |
| **Frontend (`vitest`)** | `cd frontend && npx vitest run` | **24 passed** across 9 test files |
| **TypeScript Check** | `cd frontend && npx tsc --noEmit` | **Passed** (0 errors) |
| **Production Build** | `cd frontend && npm run build` | **Passed** (`dist/assets/index-Cg1DNeTA.js` `388.34 kB`) |

## 2. Multi-Domain Evaluation Dataset (`backend/tests/eval_dataset.json`)
Evaluated deterministic rule enforcement across **4 distinct domains** (`E-Commerce`, `Healthcare Clinic Portal`, `Fintech Expense Tracker`, `EdTech Learning Platform`):
- **Deterministic Rule Correctness (100% on benchmark):**
  - Vague terms (`modern`, `secure`, `fast`, `simple`, `intuitive`) reliably downgraded from `Confirmed` to `Unclear`.
  - All `Confirmed` items verified against verbatim `source_quote` (`quote_verified == True`).
  - All extracted items defaulted to `approval_status == "Pending"`.
  - `Two Readings` generated distinct interpretations (`scope_divergence_d > 0.0`) and bounded `P = 0.6B + 0.4D` in `[0.0, 1.0]`.
  - Invalid `snapshot_version` (`999`) reliably raised `404 SNAPSHOT_NOT_FOUND` without falling back to current state.

> **Honest Scope Note:** Automated tests above use deterministic LLM mocks so CI runs without live API keys. Live Groq (`openai/gpt-oss-120b`) extraction, Two Readings, reconciliation, and brief generation were separately verified against `https://briefready-six-sigma.vercel.app` (`200 OK` across all 7 endpoints).
