# Sahayak — Production System Architecture

## 1. Overview

**Sahayak** is a citizen-centric AI platform that helps Indian citizens discover eligible government welfare schemes, verify identity/documents once, auto-fill complex applications, pause cleanly for human-in-the-loop (OTP/CAPTCHA/consent) checkpoints, and track applications end-to-end with structured fallbacks.

## 2. System Topography

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    Sahayak-Frontend (React 19 + Vite)                   │
│  • Supabase Auth (Google OAuth / Credentials)                           │
│  • Citizen Dashboard, Scheme Discovery, Dynamic Form Review             │
│  • HITL Checkpoint Modal (OTP / CAPTCHA / Consent) & Notifications      │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTPS + Supabase JWT (Bearer)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                  citizen-ai-engine (Python / FastAPI)                   │
│                                                                         │
│  ┌─ Auth & Security Middleware ──────────────────────────────────────┐  │
│  │  JWT Verification (sub -> citizen_id) • CORS Allowlist • RateLimit│  │
│  └───────────────────────────────────────────────────────────────────┘  │
│                                                                         │
│  ┌─ Multi-Agent Orchestration (Google Gemini / ADK) ─────────────────┐  │
│  │  1. DocumentProfileAgent   -> Normalizes DigiLocker + OCR facts   │  │
│  │  2. SchemeEligibilityAgent -> Ranks top 2-3 high-value schemes    │  │
│  │  3. ApplicationAutoFill    -> Maps profile to declarative schemas │  │
│  │  4. HITL Checkpoint        -> Pauses on OTP / CAPTCHA / Consent   │  │
│  │  5. Submission & Fallback  -> API Adapter OR Guided Fallback Pack │  │
│  │  6. Tracking & Notify      -> Lifecycle state + In-App/Email/SMS  │  │
│  └───────────────────────────────────────────────────────────────────┘  │
│                                                                         │
│  ┌─ External Integrations ───────────────────────────────────────────┐  │
│  │  • Setu DigiLocker API (Verified Aadhaar & Issued Documents)      │  │
│  │  • Google Gemini API (Reasoning, Extraction, Explanations)        │  │
│  │  • Notification Adapters (In-App SSE/Poll + Email/SMS Interface)  │  │
│  └───────────────────────────────────────────────────────────────────┘  │
└───────────┬──────────────────────────┬────────────────────┬─────────────┘
            │                          │                    │
            ▼                          ▼                    ▼
┌───────────────────────┐  ┌───────────────────────┐  ┌───────────────────┐
│        MongoDB        │  │         Redis         │  │  Object Storage   │
│ • citizen_profiles    │  │ • HITL session state  │  │ (MinIO / S3)      │
│ • citizen_documents   │  │ • DigiLocker OAuth    │  │ • Temp OCR files  │
│ • schemes (catalog)   │  │   state correlation   │  │   (TTL scrubbed)  │
│ • applications        │  │ • Rate limiting       │  │ • Pre-filled PDF  │
│ • notifications       │  │ • LLM response cache  │  │   fallback packs  │
│ • audit_logs          │  └───────────────────────┘  └───────────────────┘
└───────────────────────┘
```

## 3. Component Boundaries

| Component | Responsibility |
| :--- | :--- |
| **`Sahayak-Frontend`** | Citizen UI, Supabase login, DigiLocker consent redirect handling, top-3 scheme recommendations, dynamic form review, HITL OTP/CAPTCHA/consent prompts, fallback packet download, and notification center. |
| **`citizen-ai-engine`** | JWT verification, DigiLocker session orchestration, OCR ingestion, 2+ agent reasoning & auto-fill pipeline, workflow state machine, fallback packet generation, and notification dispatch. |
| **MongoDB** | System of record for citizen profiles, verified document facts, declarative scheme definitions (`form_schema` + eligibility rules), application workflows, notifications, and immutable audit logs. |
| **Redis** | Ephemeral state: DigiLocker `request_id` ↔ `citizen_id` binding, active HITL pause tokens with TTL, API rate limits, and deterministic eligibility/LLM caching. |
| **Object Storage (MinIO / S3)** | Encrypted temporary storage for raw uploaded documents during OCR (scrubbed post-verification) and generated pre-filled fallback application packets. |

## 4. Core End-to-End Citizen Flow

1. **Authenticate & Onboard**: Citizen signs in via Supabase Auth. FastAPI validates the JWT and creates/loads their `citizen_profile` in MongoDB.
2. **Verify Identity & Documents**: Citizen connects **Setu DigiLocker** (or uploads supporting docs for OCR). `DocumentProfileAgent` extracts and normalizes age, gender, income, category, occupation, landholding, and education into `citizen_profiles`.
3. **Discover Top 2–3 High-Value Schemes**: `SchemeEligibilityAgent` evaluates declarative rules + Gemini reasoning and returns the **top 2–3 highest-impact eligible schemes** with match scores, benefit summary, and missing-doc alerts.
4. **Click Apply & Auto-Fill**: Citizen selects a scheme; the engine auto-fills the scheme's declarative `form_schema` from verified profile & document facts.
5. **HITL Checkpoint (OTP / CAPTCHA / Consent)**: When submission reaches an OTP, CAPTCHA, or final legal declaration, the workflow pauses (`REQUIRES_HUMAN_REVIEW`), notifies the citizen, and waits for explicit human input before resuming.
6. **Submit, Track, or Fallback**:
   - **API Success**: Application is submitted, ARN/reference ID is stored, and tracking + notifications begin.
   - **Portal Failure / Unsupported Portal**: Engine transitions to `FALLBACK_GUIDED_SUBMISSION`, generates a pre-filled PDF/JSON packet + official portal link, and lets the citizen submit manually and upload their ARN for continued tracking.


## 5. Related Documents

- [unified-system-guide.md](unified-system-guide.md): how all 4 merged modules align, `.env` reference, expansion guide, and feature-by-feature test commands.
- [features.md](features.md): the full feature catalogue and delivery order.
- [database/README.md](database/README.md): data store overview, PostgreSQL decision, and feature → store map.
- [database/mongodb/README.md](database/mongodb/README.md): all 14 collections, relationships and conventions.
- [database/redis/README.md](database/redis/README.md) · [object-storage](database/object-storage/README.md) · [supabase](database/supabase/README.md) · [vector](database/vector/README.md) · [postgres](database/postgres/README.md)

> **Note:** the topography diagram above lists PostgreSQL nowhere on purpose. See the [PostgreSQL decision record](database/postgres/README.md).
