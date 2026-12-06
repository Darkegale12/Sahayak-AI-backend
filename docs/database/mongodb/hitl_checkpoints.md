# `hitl_checkpoints`

## Purpose
**Simple:** A "paused, waiting for you" ticket created when a portal asks for an OTP, CAPTCHA, or your final consent.
**Technical:** Durable record of a human-in-the-loop gate. The *secret pause token* lives in Redis with a TTL; this document is the durable, queryable record. Resolution values (OTP, CAPTCHA text) are **never stored**. They go straight to the live portal session.

## Example
```json
{
  "_id": "ObjectId(...)",
  "application_id": "APP-2026-000123",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "gate_type": "otp",
  "status": "pending",
  "prompt": {
    "title": "Enter the OTP sent to your phone",
    "hint": "Sent to ******9800 by the PM-Kisan portal",
    "input": { "type": "numeric", "length": 6 },
    "captcha_image_key": null
  },
  "token_hash": "sha256:...",
  "attempts": 0,
  "max_attempts": 3,
  "requested_at": "2026-11-15T00:30:00Z",
  "expires_at": "2026-11-15T00:40:00Z",
  "resolved_at": null,
  "resolution": null
}
```

## Fields
| Field | Notes |
| :--- | :--- |
| `gate_type` | `otp`, `captcha`, `consent`, `payment_confirm`, `other` |
| `status` | `pending` → `resolved` / `expired` / `cancelled` / `failed` |
| `token_hash` | Hash of the Redis token; the plain token is only given to the UI |
| `prompt.captcha_image_key` | Temporary object-storage key for the CAPTCHA image shown to the human; deleted on resolve/expiry |
| `resolution` | Only metadata like `{ "by": "citizen", "method": "ui" }`. No secret values |

## Indexes
| Index | Why |
| :--- | :--- |
| `{ application_id: 1, status: 1 }` | Find the active pause |
| `{ citizen_id: 1, status: 1, requested_at: -1 }` | Pending actions inbox |
| `{ expires_at: 1 }` partial on `pending` | Expiry sweeper |

## Rules
- An application has at most one `pending` checkpoint.
- On expiry: status `expired`, the application goes to `REQUIRES_USER_ACTION` with a "Try again" action, and the citizen is notified.
- After `max_attempts` failures the checkpoint fails and fallback is offered.

