# Sahayak — Feature Catalogue

> **Maintenance rule:** whenever a feature is added, changed or re-prioritised, update this file **and** any `docs/database/` file that the feature touches.

## 0. The Idea in One Paragraph (simple version)

Many Indians miss government benefits because the process is confusing: which scheme fits me, which documents, which portal, what happens at the OTP step. **Sahayak** does the heavy lifting. The citizen logs in, connects DigiLocker, and we already know their age, address, category and so on. We suggest the 2–3 best schemes. They press *Apply*, and our agents fill the whole form like a person would. When a portal asks for an **OTP or CAPTCHA**, we stop, ask the human, then continue. We notify them, track the application, and if automation fails we hand over a ready-made packet so nothing is lost.

**Example:** Ramesh (42, farmer, UP) logs in → DigiLocker fills his profile → Sahayak shows *PM-Kisan*, *Ayushman Bharat*, *PM Awas* → he taps *Apply* on PM-Kisan → form is auto-filled → portal sends OTP to his phone → Sahayak pauses and notifies him → he enters OTP → submitted → ARN saved → he gets status updates.

**Priority legend:** 🟢 MVP (build first) · 🟡 Phase 2 · 🔵 Phase 3 (production hardening / growth)

---

## 1. Core Features (MVP) 🟢

### F1. Login & Citizen Profile
- **Simple:** Sign in once; the system builds your profile for you.
- **Technical:** Supabase Auth issues a JWT; FastAPI verifies it and uses `sub` as `citizen_id`. DigiLocker (Setu) consent populates `citizen_profiles`. Missing fields are asked once.
- **Data:** `citizen_profiles`, `digilocker_consents` (Mongo); `digilocker:session:*` (Redis); Supabase `auth.users`.

### F2. Document Vault
- **Simple:** Your documents live in one place so you never upload the same thing twice.
- **Technical:** Two ingest paths: DigiLocker (verified) and manual upload (PDF/JPG/PNG → object storage → OCR + Gemini structured extraction). Fields with confidence `< 0.75` require user confirmation. Raw files are TTL-deleted; only extracted facts and a file reference stay.
- **Data:** `citizen_documents` (Mongo), MinIO/S3 bucket `sahayak-docs`.

### F3. Scheme Catalog & Eligibility Engine
- **Simple:** We tell you which schemes you qualify for, and why.
- **Technical:** Schemes are declarative documents with rule trees. Step 1: deterministic rule check (age, income, state, category). Step 2: Gemini ranks the survivors and writes the explanation. Output is the top 2–3 schemes plus any missing documents. Results are cached per profile version.
- **Data:** `schemes`, `recommendations` (Mongo); eligibility cache (Redis).

### F4. Auto-Fill & Apply
- **Simple:** Press *Apply*; the form fills itself and you just review.
- **Technical:** The `ApplicationAutoFillAgent` maps profile and document facts onto the scheme's `form_schema`, producing a draft with a per-field `source` (which document supplied it) and `confidence`. The user reviews, then submits.
- **Data:** `applications` (Mongo).

### F5. Human-in-the-Loop (OTP / CAPTCHA / Consent)
- **Simple:** When a portal wants a code only you can give, we stop and ask you.
- **Technical:** The submission agent detects a gate, writes an `hitl_checkpoints` record, stores a pause token in Redis (TTL), and notifies the citizen. The `/resume` endpoint validates the token and continues. The engine **never** solves or bypasses OTP/CAPTCHA. OTP values are never persisted.
- **Data:** `hitl_checkpoints` (Mongo); `hitl:token:*` (Redis).

### F6. Tracking, Notifications & Fallback
- **Simple:** You always know where your application is, and if something breaks you still get a ready-to-use packet.
- **Technical:** Application state machine with immutable `application_events`. Notifications are written to Mongo and pushed via SSE (Redis pub/sub). On portal failure the state becomes `FALLBACK_GUIDED_SUBMISSION`, a packet is generated, and the user can upload an ARN to resume tracking.
- **Data:** `application_events`, `notifications`, `fallback_packets` (Mongo); packet PDF in object storage.

---

## 2. Additional Features (Phase 2) 🟡

| # | Feature | Simple description | Technical notes | Data |
| :--- | :--- | :--- | :--- | :--- |
| F7 | **Multilingual chat assistant** (Hindi / Marathi / English) | Ask questions in your own language. | Gemini with citizen-context tool calls; session memory with TTL summarisation. | `chat_sessions`, Redis session cache |
| F8 | **Scheme knowledge search (RAG)** | Answers grounded in official circulars, with source links. | Chunk → embed → vector search; every chunk keeps `source_url`, `effective_date`. | Vector index |
| F9 | **Deadline & renewal reminders** | "Your scholarship closes in 7 days." | Scheduled jobs scan `reminders`; enqueue notifications. | `reminders`, Redis queue |
| F10 | **Family & dependents** | Apply on behalf of parents or children. | `dependents` linked to the owner; eligibility run per dependent. | `dependents` |
| F11 | **Rejection recovery** | If rejected, we explain why and suggest the next best scheme. | Uses `applications` + `recommendations` history; rejection reason classification. | `applications`, `recommendations` |
| F12 | **Admin console** | Staff can edit schemes and see adapter health and funnel metrics. | Role-based access; aggregation pipelines; adapter heartbeat. | `schemes`, `portal_adapters`, `application_events` |

---

## 3. Recommended Production-Grade Additions 🔵

These make the system trustworthy for real citizens. Each is small to build once the foundations exist.

| # | Feature | Why it matters | Technical notes | Data |
| :--- | :--- | :--- | :--- | :--- |
| F13 | **Consent & Privacy Center** (DPDP Act alignment) | Citizens must see, revoke and delete what we hold. | Consent ledger per purpose; export-my-data; delete-my-data (cascades to files and vectors). | `digilocker_consents`, `consent_records` fields in profile |
| F14 | **Voice & low-literacy mode** | Many users cannot read long forms comfortably. | Speech-to-text and text-to-speech, simple language; reuses F7 agent. | `chat_sessions` |
| F15 | **Document freshness & expiry alerts** | Income and caste certificates expire; old ones cause rejections. | `valid_until` on documents; reminder created automatically. | `citizen_documents`, `reminders` |
| F16 | **Benefit value estimator** | Rank schemes by rupee impact, not just match %. | `benefit.estimated_annual_value_inr` in scheme; used in ranking. | `schemes`, `recommendations` |
| F17 | **Human-assist handoff** (CSC / helpline) | Some users need a person; some portals cannot be automated. | Assisted-session record with a one-time share code for a helper. | `applications.assist` field, `notifications` |
| F18 | **Observability & LLM cost guard** | Control cost, debug failures, prove reliability. | Per-request trace id, token usage per agent step, daily budget in Redis. | `application_events.meta`, Redis counters |
| F19 | **Scheme change detection** | Rules and deadlines change; stale data causes wrong advice. | Periodic re-verification of `source_url`; flags schemes as `needs_review`; notifies affected citizens. | `schemes.provenance` |

---

## 4. How the Features Fit Together

```mermaid
flowchart LR
    F1[F1 Login & Profile] --> F2[F2 Document Vault]
    F2 --> F3[F3 Eligibility]
    F3 --> F4[F4 Auto-Fill]
    F4 --> F5[F5 HITL Pause]
    F5 --> F6[F6 Track / Notify / Fallback]
    F6 --> F11[F11 Rejection Recovery]
    F11 --> F3
    F9[F9 Reminders] --> F6
    F15[F15 Doc Expiry] --> F9
    F19[F19 Change Detection] --> F3
```

## 5. Delivery Order

1. **Foundation:** auth/JWT, Mongo collections, Redis, object storage (F1, F2).
2. **Brain:** schemes and eligibility (F3, F16).
3. **Action:** auto-fill, HITL, fallback, tracking, notifications (F4–F6).
4. **Growth:** chat, reminders, family, rejection recovery (F7, F9–F11).
5. **Hardening:** privacy center, observability, change detection, admin (F12–F14, F17–F19) and RAG (F8) when the catalog outgrows rule filtering.

## 6. Honest Constraints

- Many portals have no public API. Where none exists, F6 fallback is the *normal* path rather than the exception.
- Production DigiLocker access needs approved credentials; sandbox is used until then.
- No OTP/CAPTCHA bypass, ever.

