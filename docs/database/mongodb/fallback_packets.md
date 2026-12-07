# `fallback_packets`

## Purpose
**Simple:** If we can't submit for you, we give you everything pre-filled, plus the official link and steps, so you can finish in minutes.
**Technical:** Metadata for a generated "guided submission" bundle: structured answers, instructions, and a PDF stored in object storage. Also records the ARN the citizen uploads afterwards so tracking can continue.

## Example
```json
{
  "_id": "ObjectId(...)",
  "application_id": "APP-2026-000123",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "reason": { "code": "PORTAL_UNAVAILABLE", "detail": "Portal timed out 3 times" },
  "portal_url": "https://pmkisan.gov.in",
  "steps": [
    "Open the portal and choose 'New Farmer Registration'.",
    "Copy the values from the table below.",
    "Upload the attached documents.",
    "Save the acknowledgement number and enter it in Sahayak."
  ],
  "answers": [{ "label": "Name", "value": "Ramesh Kumar" }, { "label": "Land (acres)", "value": "2.0" }],
  "attached_document_ids": ["ObjectId(...)"],
  "pdf": { "bucket": "sahayak-packets", "key": "b1f0c9e2/APP-2026-000123.pdf", "delete_after": "2026-12-15T00:00:00Z" },
  "arn_upload": { "arn": null, "receipt_key": null, "recorded_at": null },
  "created_at": "2026-11-15T00:45:00Z"
}
```

## Reason codes
`PORTAL_UNAVAILABLE`, `NO_PUBLIC_API`, `AUTOMATION_BLOCKED`, `HITL_FAILED`, `ADAPTER_ERROR`, `USER_PREFERRED_MANUAL`.

## Indexes
| Index | Why |
| :--- | :--- |
| `{ application_id: 1 }` unique | One packet per application |
| `{ citizen_id: 1, created_at: -1 }` | List |
| `{ "pdf.delete_after": 1 }` | Cleanup |

## Rules
- Packet answers use the same masking rules as `applications`.
- When `arn_upload.arn` is recorded, the application moves to `SUBMITTED` and portal tracking starts if supported.

