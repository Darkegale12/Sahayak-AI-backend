# `application_events`

## Purpose
**Simple:** A diary. Every time something happens to an application, one line is added and never changed.
**Technical:** Append-only audit and timeline collection. Drives the citizen's progress timeline, debugging, analytics (funnel) and cost tracking (F18).

## Example
```json
{
  "_id": "ObjectId(...)",
  "application_id": "APP-2026-000123",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "seq": 6,
  "type": "STATE_CHANGED",
  "from_state": "SUBMISSION_IN_PROGRESS",
  "to_state": "REQUIRES_HUMAN_REVIEW",
  "actor": { "kind": "agent", "name": "SubmissionAndFallbackAgent" },
  "message": "Portal sent an OTP. Waiting for the citizen.",
  "meta": {
    "trace_id": "5d3f...",
    "adapter_id": "pm_kisan_portal",
    "gate": "otp",
    "llm": { "input_tokens": 0, "output_tokens": 0 }
  },
  "at": "2026-11-15T00:30:00Z"
}
```

## Event types
`CREATED`, `AUTOFILLED`, `FIELD_EDITED`, `STATE_CHANGED`, `HITL_REQUESTED`, `HITL_RESOLVED`, `SUBMISSION_ATTEMPT`, `SUBMITTED`, `FALLBACK_GENERATED`, `ARN_RECORDED`, `PORTAL_STATUS`, `NOTIFIED`, `ERROR`.

## Indexes
| Index | Why |
| :--- | :--- |
| `{ application_id: 1, seq: 1 }` unique | Ordered timeline, no duplicates |
| `{ citizen_id: 1, at: -1 }` | Citizen activity feed |
| `{ type: 1, at: -1 }` | Admin/analytics |
| TTL on `at` (e.g. 2 years) | Retention policy |

## Rules
- **Never updated or deleted** by application code (enforced by a restricted DB role: insert + find only).
- `actor.kind`: `agent`, `citizen`, `portal_adapter`, `system`, `admin`.
- No PII or OTP values in `message` or `meta`. A redaction step runs before insert.
- On citizen deletion, `citizen_id` is replaced by a tombstone value and events are kept.

