# 3. MongoDB — Every Collection Explained

Database: `sahayak`. Full field-level schemas live in `docs/database/mongodb/`. Here: **what, why, example, technical trick.**

## Overview map
```
citizen_profiles ──< citizen_documents
        │──< dependents
        │──< digilocker_consents
        │──< recommendations >── schemes
        │──< applications >── schemes
                 │──< application_events   (history)
                 │──< hitl_checkpoints     (OTP/CAPTCHA pauses)
                 └──1 fallback_packets     (manual packet)
        │──< notifications
        │──< reminders
        │──< chat_sessions
portal_adapters  (health of government portals)
```

---

## 3.1 `citizen_profiles` — "Who is this person?"
- **Simple:** One card per citizen: name, age, address, income, category.
- **Example:** Ramesh, 42, farmer, UP, OBC, 2 acres.
- **Technical idea — provenance per field:** each fact is stored as `{value, source, verified}`.
  - `source: "digilocker"` → trusted.
  - `source: "user"` → typed by the user; may need confirmation.
- **Why:** government decisions depend on trusted data. We can show "verified by DigiLocker" and avoid overwriting verified facts with unverified ones.
- **`profile_version`:** increases on every change. Cached eligibility results remember which version they were computed for, so stale results are never shown.
- **`age_cached`:** age is derived from date of birth; we cache it for speed but treat DOB as truth.

## 3.2 `digilocker_consents` — "Did the citizen allow us?"
- **Simple:** A receipt of permission.
- **Technical:** stores `purpose`, `scopes`, `consent_granted_at`, `revoked_at`. Supports privacy law principles: **consent, purpose limitation, revocation**.
- **Why separate from the profile:** consent history must survive even if profile facts change.

## 3.3 `citizen_documents` — "What do the documents say?"
- **Simple:** We keep *what a document says*, not the picture.
- **Example:** income certificate → `annual_income_inr: 150000, confidence 0.93`.
- **Technical:**
  - Each extracted field has a **confidence** (0–1) from OCR/LLM.
  - If any field `< 0.75` → `needs_user_confirmation = true` → a human confirms. This stops an OCR mistake from wrongly rejecting someone.
  - `file.delete_after`: the raw file is deleted soon (data minimisation).
  - `valid_until`: lets us warn when a certificate expires.
  - `sha256` of the file: detects duplicate uploads.

## 3.4 `dependents` — "Apply for family"
- Parent's pension or child's scholarship. Owner must confirm authority (guardian, etc.). Phase 2.

## 3.5 `schemes` — "The catalog, written as data"
- **Simple:** Each scheme is a data record: who qualifies, which documents, what the form looks like.
- **Example rule:** land > 0 acres AND not an income-taxpayer.
- **Technical — declarative rules:** rules are a tree (`all` / `any` / `not` with `{field, op, value}`), evaluated by **deterministic code**.
  - **Why not let the AI decide eligibility?** LLMs can be wrong or inconsistent. Eligibility is a legal/financial decision, so it is rule-based; AI only *ranks and explains*.
  - Adding a scheme = adding a record, not changing code → scales to thousands.
- **`form_schema.map_from`:** maps each form field to a profile path (e.g., `full_name.value`) → enables auto-fill.
- **`provenance`** (`source_url`, `effective_date`, `needs_review`): every scheme can be traced to an official source and flagged if it changed.
- **`form_schema.version`:** old applications keep the form version they started with.

## 3.6 `recommendations` — "Saved report card"
- **Simple:** Which schemes suit you, saved so we don't recompute.
- **Technical:** tied to `profile_version`; valid only if it matches. Stores `excluded` with reasons ("why not") and token usage. Has a **TTL** so storage doesn't grow forever.

## 3.7 `applications` — "One application's journey"
- **Simple:** The filled form + where it is now.
- **Technical:**
  - **State machine** (`DRAFT_CREATED → … → SUBMITTED → APPROVED/REJECTED`, with pause states). Invalid jumps are not allowed.
  - **Per-field provenance** in the draft (which document filled it) → user can review confidently.
  - **`idempotency_key`** and a **partial unique index** (one active application per scheme per person) → double clicks cannot create duplicates.
  - **`version`** counter for optimistic locking (see file 5).
  - **`scheme_snapshot`** freezes scheme/form version at start.

## 3.8 `application_events` — "The diary"
- **Simple:** Every happening is written once and never edited.
- **Technical:** append-only; `seq` unique per application; DB role allows only insert + read. Gives audit, timeline, debugging, analytics. If a citizen deletes their account, events are **anonymised**, not removed, to keep audit integrity.

## 3.9 `hitl_checkpoints` — "Paused, waiting for you"
- **Simple:** When a portal asks for OTP/CAPTCHA, we stop and ask the human.
- **Technical:** stores gate type, prompt, attempts, expiry. It stores **no OTP value**. The resume token lives in Redis (hashed). On expiry → the app returns to a safe "try again" state. After 3 failures → fallback.
- **Why:** ethics + law + portal rules. We never bypass OTP/CAPTCHA.

## 3.10 `fallback_packets` — "If automation fails, you still win"
- Pre-filled answers + steps + official link + PDF (in object storage). After the citizen submits manually, they upload the **ARN** (reference number) and tracking continues.

## 3.11 `notifications` — "Inbox"
- Multi-channel delivery status tracked per channel (in-app, SMS, email). `dedupe_key` prevents duplicate alerts. Never contains OTPs/full Aadhaar.

## 3.12 `reminders` — "Remind me later" (Phase 2)
- Deadlines, certificate expiry. Workers **claim** a reminder atomically so two workers never send it twice.

## 3.13 `chat_sessions` — "Assistant memory" (Phase 2)
- Messages + rolling summary (controls LLM cost). TTL 90 days. Sensitive patterns redacted.

## 3.14 `portal_adapters` — "Is the government website working today?"
- Health + circuit breaker state per portal. If a portal keeps failing, new applications go straight to fallback (see file 5).

---

## Index types used (and why)
| Index type | Used on | Why |
| :--- | :--- | :--- |
| **Unique** | `citizen_id`, `application_id`, `idempotency_key` | No duplicates |
| **Compound** | `{citizen_id, state, updated_at}` | Fast "my applications" |
| **Partial** | active checkpoint, files that still exist | Smaller, faster, targeted |
| **Sparse** | optional unique fields (e.g., `aadhaar.hash`) | Unique only where present |
| **TTL** | `recommendations`, `chat_sessions`, `notifications`, events | Auto-delete = retention policy |
| **Text** | `schemes` name/summary | Basic search |

## Validation
`$jsonSchema` validators (`validationLevel: moderate`, `validationAction: error`) → flexible documents, but the structure of critical fields is enforced.

