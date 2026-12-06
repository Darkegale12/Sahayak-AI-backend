# `recommendations`

## Purpose
**Simple:** A saved "report card" of which schemes suit a citizen, so we don't recompute it each time and can show history.
**Technical:** Output of `SchemeEligibilityAgent`, keyed by the `profile_version` it was computed for. Used as the cache source, for the top-2–3 view, and for rejection recovery (F11).

## Example
```json
{
  "_id": "ObjectId(...)",
  "citizen_id": "b1f0c9e2-...",
  "dependent_id": null,
  "schema_version": 1,
  "profile_version": 7,
  "generated_at": "2026-11-15T00:15:00Z",
  "total_schemes_analyzed": 42,
  "eligible_count": 5,
  "top": [
    {
      "rank": 1,
      "scheme_id": "pm_kisan",
      "match_score": 96,
      "priority": "HIGH",
      "estimated_annual_value_inr": 6000,
      "rationale": "You are a farmer with 2 acres of land.",
      "missing_documents": ["bank_passbook"]
    },
    { "rank": 2, "scheme_id": "ayushman_bharat", "match_score": 91, "priority": "HIGH",
      "estimated_annual_value_inr": 500000, "rationale": "Income below the limit.",
      "missing_documents": [] }
  ],
  "excluded": [{ "scheme_id": "pm_vishwakarma", "reason": "occupation not matching" }],
  "model": { "name": "gemini-3.5-flash", "input_tokens": 3100, "output_tokens": 640 },
  "superseded_by": null
}
```

## Indexes
| Index | Why |
| :--- | :--- |
| `{ citizen_id: 1, profile_version: -1 }` | Latest valid result |
| `{ citizen_id: 1, generated_at: -1 }` | History |
| TTL on `generated_at` (180 days) | Keep storage small |

## Rules
- A result is valid only if `profile_version` equals the profile's current version.
- `excluded` keeps the "why not" so the UI can say what to change to qualify.

