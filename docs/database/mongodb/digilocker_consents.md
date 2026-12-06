# `digilocker_consents`

## Purpose
**Simple:** A receipt that says "this citizen allowed us to read these DigiLocker documents, on this date."
**Technical:** Durable audit record of each Setu DigiLocker session. The *live* `request_id` binding lives in Redis (short TTL); this collection keeps the lasting consent trail for DPDP compliance (F13).

## Example
```json
{
  "_id": "ObjectId(...)",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "setu_request_id": "a7c1e0...",
  "status": "completed",
  "purpose": "scheme_eligibility_and_application",
  "scopes": ["aadhaar", "income_certificate"],
  "documents_fetched": [
    { "doc_type": "aadhaar", "fetched_at": "2026-11-15T00:05:00Z", "citizen_document_id": "ObjectId(...)" }
  ],
  "consent_granted_at": "2026-11-15T00:04:30Z",
  "consent_revoked_at": null,
  "expires_at": "2026-11-15T01:04:30Z",
  "created_at": "2026-11-15T00:03:00Z"
}
```

## Fields
| Field | Type | Notes |
| :--- | :--- | :--- |
| `status` | enum | `initiated` → `completed` / `expired` / `failed` / `revoked` |
| `purpose` | string | Required for purpose-limitation |
| `scopes` | string[] | What was requested |
| `documents_fetched` | array | Links to `citizen_documents` |

## Indexes
| Index | Why |
| :--- | :--- |
| `{ setu_request_id: 1 }` unique | Callback correlation |
| `{ citizen_id: 1, created_at: -1 }` | Consent history screen |

## Rules
- Never store the Aadhaar XML or tokens here.
- Revoking sets `consent_revoked_at` and triggers deletion of documents fetched under that consent (if the citizen chose "delete").

