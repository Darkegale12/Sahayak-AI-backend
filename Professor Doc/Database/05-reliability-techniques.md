# 5. Reliability Techniques — Why the System Won't Lose or Duplicate Things

Reliability here means: **no duplicate applications, no lost steps, no half-written data, and graceful behaviour when government portals fail.**

---

## 5.1 Transactions (ACID)
- **Problem:** moving an application to `REQUIRES_HUMAN_REVIEW` needs two writes: update `applications` **and** add an `application_events` record. If the server crashes between them, the diary and reality disagree.
- **Solution:** a MongoDB **multi-document transaction**: both succeed or both are undone.
- **Requirement:** MongoDB must run as a **replica set** (even a single-node one locally). Atlas free tier already is.
- **ACID in simple words:** **A**tomic (all or nothing), **C**onsistent (rules hold), **I**solated (no half-seen changes), **D**urable (saved survives crash).

## 5.2 Idempotency
- **Problem:** user double-clicks *Apply* or the network retries → two applications.
- **Solution:** `idempotency_key` (e.g., `citizen-scheme-draftN`) with a **unique index**. The second insert fails safely and we return the first application.
- **Definition:** an operation is *idempotent* if doing it twice has the same effect as once.

## 5.3 Partial unique index — one active application per scheme
- Unique on `{citizen_id, scheme_id}` **only while the application is not finished**. So you can re-apply after a rejection, but not hold two live applications for the same scheme.

## 5.4 Optimistic locking (`version`)
- **Problem:** two processes (e.g., user edits a field while an agent is updating) overwrite each other. This is a **lost update**.
- **Solution:** each document has `version`. Updates say "change it **only if version is still 4**, and make it 5". If someone else already changed it, the update matches nothing → we reload and retry.
- **Why "optimistic":** we assume conflicts are rare, so no heavy locks; we just check at write time.

## 5.5 Distributed locks (Redis)
- `SET lock:key value NX EX 30`: only one worker gets the lock for 30 s (e.g., resuming a paused application). Prevents two simultaneous resumes.

## 5.6 State machine
- Allowed transitions are defined in code (e.g., you cannot jump from `DRAFT_CREATED` to `APPROVED`). Invalid moves are rejected. This gives predictable behaviour and a clear timeline.

## 5.7 Append-only audit log
- `application_events` is insert-only. Benefits: tamper-resistance, full timeline, debugging, analytics. Enforced by DB permissions, not only by convention.

## 5.8 Human-in-the-loop with expiry
- A pause that waits forever is a bug. Each checkpoint expires (10 min). A background **sweeper** moves stuck states to a safe state and notifies the user. Max 3 attempts, then fallback.

## 5.9 Circuit breaker for portals
- **Problem:** a government portal is down; our agents keep retrying and wasting time/cost.
- **Solution:** `portal_adapters` tracks consecutive failures. After N failures the **circuit opens**: new applications skip automation and go directly to **fallback packet**. After a cool-down it retries ("half-open").
- **Analogy:** an electrical circuit breaker: it stops damage when something is wrong.

## 5.10 Fallback = no dead ends
- Every failure path ends in something useful: a pre-filled packet, portal link, steps, and **ARN upload** so tracking continues. The user is never left with "something went wrong".

## 5.11 Caching with correct invalidation
- Eligibility result cached by `{citizen_id, profile_version}`. Profile changes → new version → old cache unused. **No stale advice.**

## 5.12 Confidence gating for AI/OCR
- OCR or LLM extraction with confidence `< 0.75` is **not trusted**; the human confirms. This reduces wrong rejections caused by AI mistakes.

## 5.13 Deterministic eligibility, AI for explanation
- Hard rules run as code → same input always gives the same answer, testable. The LLM ranks and explains. Combining them gives **reliability + helpfulness**.

## 5.14 Worker-safe queues and reminders
- Redis Streams with consumer groups: a crashed worker's job can be reclaimed. Reminders are **claimed atomically** (`findOneAndUpdate`) so none is sent twice.

## 5.15 Derived data is rebuildable
- Redis, vector index, cached fields can be lost and rebuilt from MongoDB. Only MongoDB is the **single source of truth**, which makes backup and recovery simple.

## Failure scenarios (great for presentations)

| What goes wrong | What the system does |
| :--- | :--- |
| User double-clicks Apply | Idempotency key → one application |
| Server crashes mid-update | Transaction rolls back → state and diary consistent |
| Redis restarts | Pause tokens lost → user taps "Try again"; no business data lost |
| Portal is down | Circuit opens → fallback packet |
| User never enters OTP | Checkpoint expires → safe state + notification |
| OCR misreads income | Low confidence → human confirms |
| Two edits at once | Optimistic lock → retry, no lost update |
| Database leaked | No Aadhaar, no OTPs; HMAC without key is useless; tokens hashed |

