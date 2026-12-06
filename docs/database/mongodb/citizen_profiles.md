# `citizen_profiles`

## Purpose
**Simple:** One record per citizen holding the facts we need to judge eligibility and fill forms: age, address, income, category and so on.
**Technical:** Source of truth for the `VerifiedCitizenContext` passed from `DocumentProfileAgent` to `SchemeEligibilityAgent`. Each field remembers where it came from so we can trust (or re-ask) it.

## Example
```json
{
  "_id": "ObjectId(...)",
  "citizen_id": "b1f0c9e2-7a1d-4c0e-9d43-0a1c2f3e4d55",
  "schema_version": 1,
  "full_name": { "value": "Ramesh Kumar", "source": "digilocker", "verified": true },
  "gender": { "value": "male", "source": "digilocker", "verified": true },
  "date_of_birth": { "value": "1983-06-12", "source": "digilocker", "verified": true },
  "age_cached": 42,
  "mobile": { "value": "+919800000000", "source": "user", "verified": false },
  "address": {
    "line1": "Village Rampur", "district": "Meerut", "state": "Uttar Pradesh",
    "pincode": "250001", "constituency": "Hastinapur", "source": "digilocker"
  },
  "relative": { "name": "Shyam Kumar", "relation": "father" },
  "occupation": { "value": "farmer", "source": "user", "verified": false },
  "annual_income_inr": { "value": 150000, "source": "income_certificate", "verified": true },
  "category": { "value": "OBC", "source": "caste_certificate", "verified": true },
  "land_holding_acres": { "value": 2.0, "source": "land_record", "verified": true },
  "education": { "highest": "10th", "is_student": false, "current_course": null },
  "flags": { "has_craft_id": false, "is_bpl": false, "is_disabled": false },
  "aadhaar": { "last4": "4821", "hash": "hmac_sha256:...", "verified_via": "digilocker" },
  "preferred_language": "hi",
  "notification_prefs": { "in_app": true, "sms": true, "email": false },
  "profile_version": 7,
  "completeness_pct": 88,
  "consents": { "data_processing": { "granted_at": "2026-11-15T00:00:00Z" } },
  "created_at": "2026-11-15T00:00:00Z",
  "updated_at": "2026-11-15T00:10:00Z"
}
```

## Fields
| Field | Type | Req | Notes |
| :--- | :--- | :--- | :--- |
| `citizen_id` | string | ✅ | Supabase `sub`; unique |
| `<fact>.value/source/verified` | object | — | `source`: `digilocker`, `ocr:<doc_type>`, `user` |
| `age_cached` | int | — | Derived from DOB; recomputed daily or on read |
| `aadhaar.hash` | string | — | HMAC, never plain Aadhaar |
| `profile_version` | int | ✅ | Increments on any fact change; used to invalidate eligibility cache |
| `completeness_pct` | int | — | Drives "complete your profile" nudges |

## Indexes
| Index | Why |
| :--- | :--- |
| `{ citizen_id: 1 }` unique | Lookup by login |
| `{ "aadhaar.hash": 1 }` unique sparse | Prevent duplicate accounts for one Aadhaar |
| `{ "address.state": 1, "category.value": 1 }` | Admin analytics |

## Rules
- `verified: true` facts from DigiLocker are overwritten only by a newer DigiLocker pull.
- A user-entered value never overrides a verified one without a confirmation step.
- Any write increments `profile_version`.
