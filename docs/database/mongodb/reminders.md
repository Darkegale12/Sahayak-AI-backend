# `reminders`

## Purpose
**Simple:** "Remind me later." Used for scheme deadlines, document expiry and follow-ups on pending applications.
**Technical:** Schedule records scanned by a periodic job (every few minutes). When `due_at` passes, a notification is created and the reminder is marked fired. (Phase 2, F9 and F15.)

## Example
```json
{
  "_id": "ObjectId(...)",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "kind": "DOCUMENT_EXPIRY",
  "ref": { "citizen_document_id": "ObjectId(...)", "doc_type": "income_certificate" },
  "due_at": "2027-03-24T04:00:00Z",
  "status": "scheduled",
  "message_key": "doc_expiring_7d",
  "auto_created_by": "system",
  "fired_at": null,
  "created_at": "2026-11-15T00:06:30Z"
}
```

## Kinds
`SCHEME_DEADLINE`, `DOCUMENT_EXPIRY`, `APPLICATION_FOLLOWUP`, `PROFILE_INCOMPLETE`, `RENEWAL`.

## Indexes
| Index | Why |
| :--- | :--- |
| `{ status: 1, due_at: 1 }` | Scheduler scan |
| `{ citizen_id: 1, due_at: 1 }` | Citizen's list |
| `{ "ref.citizen_document_id": 1 }` sparse | Cancel on doc replace |

## Rules
- Scheduler claims a reminder using `findOneAndUpdate(status: scheduled → firing)` so multiple workers never double-send.
- Replacing a document cancels its expiry reminder and creates a new one.

