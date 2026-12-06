# `applications`

## Purpose
**Simple:** One record per "I want to apply for this scheme". It holds the filled form, the current step and the result.
**Technical:** The workflow aggregate. Stores the state-machine position, the auto-filled draft (with per-field provenance), submission outcome and tracking info. Every state change also appends to `application_events`.

## Example
```json
{
  "_id": "ObjectId(...)",
  "application_id": "APP-2026-000123",
  "citizen_id": "b1f0c9e2-...",
  "dependent_id": null,
  "schema_version": 1,
  "scheme_id": "pm_kisan",
  "scheme_snapshot": { "name": "PM-Kisan Samman Nidhi", "form_schema_version": 1 },
  "state": "REQUIRES_HUMAN_REVIEW",
  "state_entered_at": "2026-11-15T00:30:00Z",
  "draft": {
    "fields": {
      "applicant_name": { "value": "Ramesh Kumar", "source": "profile:full_name", "confidence": 1.0, "user_edited": false },
      "land_area": { "value": 2.0, "source": "document:land_record", "confidence": 0.94, "user_edited": false },
      "bank_account": { "value": "XXXXXX7788", "source": "user", "confidence": 1.0, "user_edited": true }
    },
    "completeness_pct": 100,
    "attached_document_ids": ["ObjectId(...)"]
  },
  "submission": {
    "mode": "portal_automation",
    "adapter_id": "pm_kisan_portal",
    "attempts": 1,
    "last_attempt_at": "2026-11-15T00:29:50Z",
    "active_checkpoint_id": "ObjectId(...)"
  },
  "outcome": {
    "arn": null,
    "submitted_at": null,
    "portal_status": null,
    "rejection_reason": null,
    "rejection_category": null
  },
  "fallback_packet_id": null,
  "assist": null,
  "idempotency_key": "b1f0c9e2-pm_kisan-draft-1",
  "version": 4,
  "created_at": "2026-11-15T00:25:00Z",
  "updated_at": "2026-11-15T00:30:00Z"
}
```

## States
`DRAFT_CREATED → AUTO_FILLED → USER_REVIEW_REQUIRED → READY_FOR_SUBMISSION → SUBMISSION_IN_PROGRESS → SUBMITTED → UNDER_REVIEW → APPROVED | REJECTED`
Side states: `REQUIRES_USER_ACTION`, `REQUIRES_HUMAN_REVIEW`, `FALLBACK_GUIDED_SUBMISSION`, `FAILED`, `CANCELLED`.

## Fields
| Field | Notes |
| :--- | :--- |
| `application_id` | Human-friendly, unique |
| `scheme_snapshot` | Freeze the form version the user started with |
| `draft.fields.<k>.source` | Provenance for the review screen |
| `idempotency_key` | Prevents duplicate applications on double click or retry |
| `version` | Optimistic-lock counter: updates use `{_id, version}` |
| `outcome.arn` | Portal reference number once submitted |

## Indexes
| Index | Why |
| :--- | :--- |
| `{ application_id: 1 }` unique | Public lookup |
| `{ citizen_id: 1, state: 1, updated_at: -1 }` | "My applications" |
| `{ citizen_id: 1, scheme_id: 1 }` partial on non-terminal states, unique | One active application per scheme per person |
| `{ idempotency_key: 1 }` unique | Retry safety |
| `{ state: 1, updated_at: 1 }` | Stuck-workflow sweeper |

## Rules
- State changes use a Mongo transaction: update `applications` (with version check) and insert into `application_events` together.
- Full bank account numbers are masked in storage after submission.
- A sweeper moves apps stuck in `SUBMISSION_IN_PROGRESS` > 15 min to `FALLBACK_GUIDED_SUBMISSION`.

