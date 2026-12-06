# `notifications`

## Purpose
**Simple:** The inbox. Every message we want you to see ("OTP needed", "Application submitted", "Deadline in 7 days").
**Technical:** Durable notification store. Delivery is multi-channel: in-app (SSE push via Redis pub/sub + polling), and an email/SMS adapter interface. Each channel's delivery state is tracked separately.

## Example
```json
{
  "_id": "ObjectId(...)",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "type": "ACTION_REQUIRED",
  "priority": "high",
  "title": "OTP needed for PM-Kisan",
  "body": "Enter the code sent to ******9800 within 10 minutes.",
  "lang": "en",
  "link": { "kind": "application", "application_id": "APP-2026-000123", "checkpoint_id": "ObjectId(...)" },
  "channels": {
    "in_app": { "status": "delivered", "delivered_at": "2026-11-15T00:30:01Z" },
    "sms": { "status": "queued", "attempts": 0 },
    "email": { "status": "skipped" }
  },
  "read_at": null,
  "dedupe_key": "hitl:APP-2026-000123:otp:1",
  "expires_at": null,
  "created_at": "2026-11-15T00:30:00Z"
}
```

## Types
`ACTION_REQUIRED`, `APPLICATION_SUBMITTED`, `STATUS_UPDATE`, `FALLBACK_READY`, `DOCUMENT_EXPIRING`, `DEADLINE_REMINDER`, `SCHEME_RECOMMENDED`, `SCHEME_CHANGED`, `SYSTEM`.

## Indexes
| Index | Why |
| :--- | :--- |
| `{ citizen_id: 1, read_at: 1, created_at: -1 }` | Inbox and unread count |
| `{ dedupe_key: 1 }` unique sparse | No duplicate alerts |
| `{ "channels.sms.status": 1, created_at: 1 }` partial on queued | Outbound sender |
| TTL on `created_at` (365 days) | Retention |

## Rules
- Notification text never includes OTPs, full Aadhaar or full account numbers.
- `ACTION_REQUIRED` for HITL is sent on **all enabled channels** immediately.
- SMS/email respect citizen preferences, which live in `citizen_profiles`.

