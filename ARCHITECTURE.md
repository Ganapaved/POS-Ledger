# Ledger Architecture & Verification Guide

## 1. Append-Only Source of Truth vs. Read Models

| Table | Role |
|---|---|
| `events` | Append-only event log keyed by unique `event_id`. Duplicate `event_id` submissions are ignored via `ON CONFLICT (event_id) DO NOTHING`. |
| `store_day_totals` | Materialized per-store, per-business-date sales summary: `gross_sales_minor`, `voids_minor`, `returns_minor`, `net_sales_minor`, `is_closed`, `closed_at`. |
| `pending_returns` | Returns whose `reference_event_id` sale has not yet been ingested (`resolved_at IS NULL`), held until the matching sale arrives. |
| `day_adjustments` | Financial deltas from late events affecting an already-closed `business_date`, recorded without mutating closed `store_day_totals` figures. |
| `gift_cards` | Card balance (`balance_minor`), offline cap (`offline_limit_minor`), offline spend (`offline_spent_minor`), `overspend_flagged`, and `overspend_minor`. |
| `loyalty_accounts` | Cumulative `earned_points`, `burned_points`, and non-negative `balance_points`. |

`events` is the source of truth; every other table is a read model that can be rebuilt from it.

## 2. Business Rules & Invariants

1. **Idempotency**: Re-sending an already-processed batch must not change balances, totals, or point counts.
2. **Orphan return resolution**: Out-of-order returns are parked in `pending_returns` and resolved when the referenced sale arrives.
3. **02:00 day close & adjustments**: Timestamps before `02:00` belong to the previous business day. Once a day is closed, later events affecting it create `day_adjustments` records instead of altering closed day totals.
4. **Gift-card offline protection**: Offline redemptions count toward offline usage and flag overspend when they exceed the cap, while balances stay non-negative.
5. **Loyalty convergence**: Point burns cannot drive `balance_points` below zero; an invalid over-burn fails cleanly and rolls back uncommitted batch changes.
6. **Rebuild determinism**: Running `POST /v1/rebuild` repeatedly over the same `events` log produces identical read models and an identical `sha256` hash.
7. **Database invariants**:
   - `gift_cards.balance_minor >= 0`
   - `loyalty_accounts.balance_points >= 0`
   - `store_day_totals.net_sales_minor = gross_sales_minor - voids_minor - returns_minor`

## 3. Test & Harness Execution Notes

- Invoke pytest via `python -m pytest -v` from the project root so the `.venv` and repository modules resolve correctly.
- Use unique IDs (for example, UUID suffixes) in test cases when running repeated passes against a persistent PostgreSQL instance.
- Run `python harness/run_harness.py` with `DATABASE_URL` set to simulate offline scenarios, verify database invariants, and clean up synthetic test records.