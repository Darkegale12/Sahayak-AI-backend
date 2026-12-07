# `citizen_documents`

## Purpose
**Simple:** The "document vault". For each document we keep *what it says* (income, caste, land size…), not the scanned file itself.
**Technical:** Metadata and extracted structured facts per document, with OCR confidence, validity window and a pointer to the temporary file in object storage. Facts feed `citizen_profiles`.

## Example
```json
{
  "_id": "ObjectId(...)",
  "citizen_id": "b1f0c9e2-...",
  "dependent_id": null,
  "schema_version": 1,
  "doc_type": "income_certificate",
  "source": "upload",
  "status": "needs_confirmation",
  "file": {
    "bucket": "sahayak-docs",
    "key": "b1f0c9e2/income_certificate/2026-11-15-ab12.pdf",
    "mime": "application/pdf",
    "size_bytes": 482113,
    "sha256": "9f2c...",
    "delete_after": "2026-11-22T00:00:00Z"
  },
  "extracted": {
    "annual_income_inr": { "value": 150000, "confidence": 0.93 },
    "issuing_authority": { "value": "Tehsildar, Meerut", "confidence": 0.81 },
    "issue_date": { "value": "2026-03-01", "confidence": 0.88 },
    "holder_name": { "value": "Ramesh Kumar", "confidence": 0.62 }
  },
  "min_confidence": 0.62,
  "needs_user_confirmation": true,
  "confirmed_by_user_at": null,
  "valid_until": "2027-03-31",
  "created_at": "2026-11-15T00:06:00Z",
  "updated_at": "2026-11-15T00:06:20Z"
}
```

## Fields
| Field | Type | Notes |
| :--- | :--- | :--- |
| `doc_type` | enum | `aadhaar`, `income_certificate`, `caste_certificate`, `land_record`, `bonafide`, `bank_passbook`, `ration_card`, `disability_certificate`, `other` |
| `source` | enum | `digilocker` or `upload` |
| `status` | enum | `uploaded` → `processing` → `needs_confirmation` → `verified` / `rejected` |
| `extracted.<field>.confidence` | float 0–1 | Below `0.75` ⇒ user must confirm |
| `file.delete_after` | Date | After this, the file is removed; `file` set to `null` |
| `valid_until` | date | Powers F15 expiry alerts |
| `dependent_id` | ObjectId/null | For F10 family documents |

## Indexes
| Index | Why |
| :--- | :--- |
| `{ citizen_id: 1, doc_type: 1, created_at: -1 }` | Latest doc of a type |
| `{ "file.delete_after": 1 }` (partial: file exists) | Cleanup job |
| `{ valid_until: 1 }` (partial: status verified) | Expiry reminders |
| `{ "file.sha256": 1, citizen_id: 1 }` | De-duplicate re-uploads |

## Rules
- Raw Aadhaar number is never in `extracted`.
- On confirmation, accepted facts are merged into `citizen_profiles` and `profile_version` increments.
- DigiLocker documents are `verified` on arrival and skip the confidence gate.

