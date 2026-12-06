# PostgreSQL — Decision Record

## Status: **Not used in the MVP**

## Why not (simple)
We would be running two databases to store things that already fit well in one. Each extra database means more setup, backups, credentials and bugs.

## Why not (technical)
- Our core entities (forms, extracted document facts, rule trees) are nested, variable-shape documents → natural in Mongo.
- The only multi-record atomic operation is "update application + append event", handled by a Mongo transaction on a replica set.
- Supabase's Postgres already exists but is owned by Auth; we should not couple business data to it.

## When we would add it
| Trigger | Use |
| :--- | :--- |
| Heavy BI / SQL reporting by officials or the college panel | Read-only **reporting replica** (Supabase Postgres or Neon free) loaded nightly from Mongo |
| Financial-grade ledger needs (e.g., disbursement tracking) | Dedicated Postgres tables with strict constraints |
| Frontend needs direct, RLS-protected reads | Mirror just those tables into Supabase |

## Rule if added
Mongo remains the **single source of truth**. Postgres is a derived copy; never write business state to both directly.

## Review date
Re-evaluate at the end of Phase 2.

