# Professor Doc — Database Design of Sahayak AI Engine

**Project:** Sahayak — AI-powered government scheme discovery & application assistant (backend: `citizen-ai-engine`)
**Purpose of this folder:** Explain *what* data stores we chose, *how* they work, *why* we chose them, and *what problems each one solves*, in a form you can study from and present.

## How to read this folder

| # | File | Read it to understand |
| :--- | :--- | :--- |
| 1 | [01-problem-and-data-needs.md](01-problem-and-data-needs.md) | What problem we solve and what data the system must keep |
| 2 | [02-why-these-databases.md](02-why-these-databases.md) | Why MongoDB + Redis + Object Storage + Supabase (+ Vector later), and why not PostgreSQL |
| 3 | [03-mongodb.md](03-mongodb.md) | Every collection, simply and technically |
| 4 | [04-security-techniques.md](04-security-techniques.md) | **Hashing, HMAC, masking, TTL, encryption, why last-4 digits of Aadhaar** |
| 5 | [05-reliability-techniques.md](05-reliability-techniques.md) | Transactions, idempotency, optimistic locking, append-only log, circuit breaker |
| 6 | [06-redis.md](06-redis.md) | Short-term memory: tokens, cache, rate limits, queues |
| 7 | [07-object-storage-supabase-vector.md](07-object-storage-supabase-vector.md) | File storage, authentication, semantic search |
| 8 | [08-viva-questions-and-answers.md](08-viva-questions-and-answers.md) | Likely teacher questions with confident answers |

## One-minute summary (say this first)

> "Sahayak helps citizens find and apply for government schemes. Our data is mostly **documents of varying shape** (forms, extracted certificate facts, eligibility rules), so we use **MongoDB** as the system of record. Short-lived and secret-adjacent state, such as OTP-pause tokens, caches and rate limits, goes in **Redis**, which expires data automatically. Uploaded files go in **object storage**, not the database, and are deleted after use. **Supabase** only handles login. We protect sensitive data by **never storing OTPs, storing Aadhaar only as last-4 plus a keyed hash**, redacting logs, and keeping an append-only audit trail. We deliberately avoided running PostgreSQL as well, to keep the system simple and reliable, and documented when we would add it."

## Honest status note (important for your report)

This folder explains the **designed, documented architecture** (see `docs/database/`). As of this writing:
- The **schemas, indexes, rules and security approach are fully designed and documented.**
- The running prototype currently uses MongoDB with seed users, schemes and applications; **Redis, object storage, JWT verification, hashed Aadhaar and the full state machine are the next implementation steps.**

When you present, say *"designed and documented, implementation in progress"* for those parts. That is accurate and teachers respect it more than overclaiming.

## Maintenance rule
When a schema, store or security rule changes in `docs/database/`, update the matching file here too.

