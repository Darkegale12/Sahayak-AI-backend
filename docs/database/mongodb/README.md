# MongoDB — Overview & Conventions

**Database name:** `sahayak` (current prototype uses `BE_Project_Sahayak_AI_User_Information_DB`; migrate via `MONGODB_DB_NAME`).

## Collections

| Collection | Doc | Purpose (simple) |
| :--- | :--- | :--- |
| `citizen_profiles` | [citizen_profiles.md](citizen_profiles.md) | Who the citizen is |
| `digilocker_consents` | [digilocker_consents.md](digilocker_consents.md) | Record of DigiLocker permission |
| `citizen_documents` | [citizen_documents.md](citizen_documents.md) | Facts extracted from documents |
| `dependents` | [dependents.md](dependents.md) | Family members applied for |
| `schemes` | [schemes.md](schemes.md) | Government scheme catalog |
| `recommendations` | [recommendations.md](recommendations.md) | Saved eligibility results |
| `applications` | [applications.md](applications.md) | Each application and its state |
| `application_events` | [application_events.md](application_events.md) | Append-only history / audit |
| `hitl_checkpoints` | [hitl_checkpoints.md](hitl_checkpoints.md) | OTP/CAPTCHA/consent pauses |
| `fallback_packets` | [fallback_packets.md](fallback_packets.md) | Pre-filled manual-submission packets |
| `notifications` | [notifications.md](notifications.md) | In-app/email/SMS messages |
| `reminders` | [reminders.md](reminders.md) | Scheduled deadline/expiry nudges |
| `chat_sessions` | [chat_sessions.md](chat_sessions.md) | Assistant conversations |
| `portal_adapters` | [portal_adapters.md](portal_adapters.md) | Health/config of portal integrations |

## Implemented Scholarship & Normalized Architecture (`app/db/`, `Sahayak-Ai`)

| Domain | Collections | Doc |
| :--- | :--- | :--- |
| User Identity | `users` | [users.md](users.md) |
| Student / Citizen Profile | `student_profiles` | [student_profiles.md](student_profiles.md) |
| Academic History | `education_records` | [education_records.md](education_records.md) |
| Document Metadata | `student_documents` | [student_documents.md](student_documents.md) |
| Scholarship Catalog & Fields | `scholarship_sources`, `scholarship_schemes`, `scheme_versions`, `field_definitions`, `scheme_field_requirements` | [scholarship_catalog.md](scholarship_catalog.md) |
| Applications, Whisper/NLP & Scraping | `applications`, `application_status_history`, `sessions`, `session_messages`, `extraction_logs`, `scraping_runs`, `source_snapshots`, `fallback_events` | [applications_sessions_scraping.md](applications_sessions_scraping.md) |

## Relationships

```mermaid
erDiagram
    citizen_profiles ||--o{ citizen_documents : owns
    citizen_profiles ||--o{ dependents : has
    citizen_profiles ||--o{ digilocker_consents : grants
    citizen_profiles ||--o{ recommendations : receives
    citizen_profiles ||--o{ applications : submits
    schemes ||--o{ applications : "applied to"
    schemes ||--o{ recommendations : "ranked in"
    applications ||--o{ application_events : logs
    applications ||--o{ hitl_checkpoints : pauses
    applications ||--o| fallback_packets : "falls back to"
    citizen_profiles ||--o{ notifications : gets
    citizen_profiles ||--o{ reminders : has
    schemes }o--|| portal_adapters : "submitted via"
```

## Global Conventions

1. **Identity:** `citizen_id` (string) = Supabase JWT `sub`. It is **never** taken from request bodies. Every citizen-owned collection has it and an index starting with it.
2. **Keys:** `_id` is `ObjectId` unless noted. Public IDs (`application_id`, `scheme_id`) are separate string fields with unique indexes.
3. **Timestamps:** UTC `Date` in `created_at` and `updated_at`.
4. **Versioning:** each doc has `schema_version` (int). Migrations bump it.
5. **PII:** Aadhaar stored only as `aadhaar_last4` + a keyed hash (`aadhaar_hash`, HMAC-SHA256 with server secret). Full numbers, OTPs and CAPTCHA values are **never stored**. Phone and address fields are encrypted at rest at the disk level; field-level encryption is a phase 3 option.
6. **Deletion:** citizen deletion is a hard delete across all collections, files and vectors (see F13), except `application_events`, which are anonymised (`citizen_id` replaced with a tombstone) to keep audit integrity.
7. **Validation:** `$jsonSchema` validators are applied in `validationLevel: moderate`, `validationAction: error`.

## Local Setup (single-node replica set, needed for transactions)

```bash
docker run -d --name mongo -p 27017:27017 mongo:7 --replSet rs0 --bind_ip_all
docker exec mongo mongosh --eval "rs.initiate()"
```

`MONGODB_URI=mongodb://localhost:27017/?replicaSet=rs0&directConnection=true`

## Change Checklist (every schema change)
- [ ] Update the collection `.md`
- [ ] Bump `schema_version` and add a migration note
- [ ] Update indexes section
- [ ] Update `docs/api.md` if the API shape changed

