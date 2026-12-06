# `dependents`

## Purpose
**Simple:** Lets one person apply for family, such as a parent's pension or a child's scholarship.
**Technical:** Lightweight profile owned by a `citizen_id`. Eligibility and applications can target a dependent via `dependent_id`. (Phase 2, F10.)

## Example
```json
{
  "_id": "ObjectId(...)",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "relation": "son",
  "full_name": "Aarav Kumar",
  "date_of_birth": "2008-04-02",
  "gender": "male",
  "is_student": true,
  "current_course": "Class 12",
  "category": "OBC",
  "authorization": { "basis": "guardian", "confirmed_at": "2026-11-15T00:20:00Z" },
  "created_at": "2026-11-15T00:20:00Z",
  "updated_at": "2026-11-15T00:20:00Z"
}
```

## Indexes
| Index | Why |
| :--- | :--- |
| `{ citizen_id: 1, relation: 1 }` | List family |

## Rules
- Owner must confirm authority (`guardian`, `child_of_senior`, `spouse`).
- Dependents inherit the owner's `address` unless overridden.
- Deleting the owner deletes all dependents.

