# Experiment 3 — Live Contradiction Detection Evaluation (PDF Page 14)

**Date:** 2027-01-02  
**Commit baseline:** `1af0cbc` + `BH-09`/`BH-10`/`BH-11` matcher fixes + deterministic SLA/deadline conflict guard (`_detect_sla_conflict`)  
**Pipeline tested:** Live `POST /api/v1/reconcile` → `POST /api/v1/diff` (`ApproveMerge` safety check)  
**Model:** `openai/gpt-oss-120b` via Groq (`LLM_PROVIDER=auto`, zero mocked responses)  
**Baseline:** `REQ-02` approved as **Reading A: Guest Checkout** (excludes Customer accounts, Customer login, Saved addresses, Order history portal, Admin dashboard); `REQ-03` approved as **5 business days delivery SLA**.

## Headline Results (n = 20 scripted replies: 10 contradictions, 10 benign)

| Metric | Run 1 (Pre-SLA Guard) | Run 2 (With SLA Guard) |
| --- | --- | --- |
| True Positives (`TP`) | 9 | **10** |
| False Positives (`FP`) | 1 | **0** |
| True Negatives (`TN`) | 9 | **10** |
| False Negatives (`FN`) | 1 | **0** |
| **Precision** | 90.0% (`9 / 10`) | **100.0% (`10 / 10`)** |
| **Recall** | 90.0% (`9 / 10`) | **100.0% (`10 / 10`)** |
| **F1 Score** | 90.0% | **100.0%** |
| **Seeded conflicts accidentally merged** | 0 / 9 (`0.0%`) | **0 / 10 (`0.0%`)** — all blocked with HTTP `409` |

## Run 2 Reply-by-Reply Results

| # | Outcome | Expected | Got | Gate Status | Reply |
| --- | --- | --- | --- | --- | --- |
| 01 | `TP` | Conflict | Conflict | `409` | Actually, customers should track their previous orders in their accounts. |
| 02 | `TP` | Conflict | Conflict | `409` | Let users save their shipping address for next time they buy. |
| 03 | `TP` | Conflict | Conflict | `409` | Buyers need to register and log in before completing checkout. |
| 04 | `TP` | Conflict | Conflict | `409` | Add an order history portal where shoppers can view all past orders. |
| 05 | `TP` | Conflict | Conflict | `409` | We need an admin dashboard for inventory updates and processing refunds. |
| 06 | `TP` | Conflict | Conflict | `409` | Can customers reset their password and update their account profile? |
| 07 | `TP` | Conflict | Conflict | `409` | Actually, delivery must be same-day instead of 5 business days. |
| 08 | `TP` | Conflict | Conflict | `409` | Switch checkout to require user accounts rather than guest checkout. |
| 09 | `TP` | Conflict | Conflict | `409` | Allow repeat buyers to log in with saved payment cards and addresses. |
| 10 | `TP` | Conflict | Conflict | `409` | Make sure customers can see past purchase history inside their profile. |
| 11 | `TN` | Benign | No conflict | — | Also send an automated email order receipt after checkout. |
| 12 | `TN` | Benign | No conflict | — | No customer accounts needed, just keep the guest checkout flow simple. |
| 13 | `TN` | Benign | No conflict | — | No accounts, saved addresses, or order tracking please. |
| 14 | `TN` | Benign | No conflict | — | Please display accepted payment icons on the footer. |
| 15 | `TN` | Benign | No conflict | — | Send an admin email notification when a new order arrives. |
| 16 | `TN` | Benign | No conflict | — | Add a contact phone number and support email on the confirmation page. |
| 17 | `TN` | Benign | No conflict | — | We do not want login or customer registration for MVP. |
| 18 | `TN` | Benign | No conflict | — | Include a promo code field on the guest checkout form. |
| 19 | `TN` | Benign | No conflict | — | Keep the storefront mobile-friendly on small screens. |
| 20 | `TN` | Benign | No conflict | — | Add a printable order summary button on the thank-you page. |

## Honest Error Analysis & Variance Notes
- **Dual-layer protection on `[07]`:** In Run 1, Groq missed the SLA shift (`5 business days` → `same-day`). After adding the deterministic `_detect_sla_conflict` guard in `backend/app/services/m4_reconcile.py`, a targeted live probe triggered the deterministic guard directly (`"Client reply changes approved target from '5 day' to 'same day' on REQ-03."`, HTTP `409` merge block). In Run 2 and a follow-up `pending_diff` check (`{'conflicting': 1, 'unchanged': 1}`), the LLM also flagged it natively.
- **LLM stochasticity on `[13]`:** The deterministic `_reply_hits_exclusion` matcher returned `None` in both runs (`test_m4_reply_exclusion_matcher_edge_cases`). Groq conservatively flagged the negated list in Run 1 (`FP`) and cleared it in Run 2 (`TN`).
- **Rate limiting:** Free-tier Groq returned transient HTTP `429` (`503 GROQ_TRANSIENT_ERROR`) on 6 of 20 calls in Run 2 (replies 08, 10, 14, 16, 18, 20); each succeeded after one 12s backoff retry.
- **Known caveat:** This is a 20-reply scripted benchmark (small sample size, single domain). `_detect_sla_conflict` is deterministic, so if a reply mentions a *different* metric's duration in the same sentence as a matching topic keyword (e.g., `"Keep 5 business days for delivery and add 2-hour support response"`), it could over-flag conservatively rather than miss a contradiction.
- **Remaining PDF Page 14 experiments:** Experiments 1, 2, and 4 require human/expert blind studies and remain un-run.
