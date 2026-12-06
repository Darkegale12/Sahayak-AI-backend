# `schemes`

## Purpose
**Simple:** The list of government schemes, each written as data: who qualifies, what documents are needed, what the form looks like, and where to apply.
**Technical:** Declarative catalog driving eligibility (`rules`), auto-fill (`form_schema`) and submission (`submission`). Adding a scheme means adding a document, not code. Scales to thousands.

## Example
```json
{
  "_id": "ObjectId(...)",
  "scheme_id": "pm_kisan",
  "schema_version": 1,
  "name": { "en": "PM-Kisan Samman Nidhi", "hi": "पीएम-किसान सम्मान निधि" },
  "level": "central",
  "state": null,
  "ministry": "Ministry of Agriculture & Farmers Welfare",
  "category": "agriculture",
  "status": "active",
  "benefit": {
    "summary": "₹6,000 per year in three instalments",
    "estimated_annual_value_inr": 6000,
    "type": "cash_transfer"
  },
  "rules": {
    "all": [
      { "field": "occupation", "op": "in", "value": ["farmer"] },
      { "field": "land_holding_acres", "op": "gt", "value": 0 },
      { "not": { "field": "flags.is_income_taxpayer", "op": "eq", "value": true } }
    ]
  },
  "required_documents": ["aadhaar", "land_record", "bank_passbook"],
  "form_schema": {
    "version": 1,
    "fields": [
      { "key": "applicant_name", "label": "Name", "type": "text", "required": true,
        "map_from": "full_name.value" },
      { "key": "land_area", "label": "Land (acres)", "type": "number", "required": true,
        "map_from": "land_holding_acres.value" },
      { "key": "bank_account", "label": "Bank account number", "type": "text", "required": true,
        "map_from": null, "ask_user": true }
    ]
  },
  "submission": {
    "adapter_id": "pm_kisan_portal",
    "mode": "guided_fallback",
    "portal_url": "https://pmkisan.gov.in",
    "gates_expected": ["otp"]
  },
  "deadlines": { "type": "rolling", "closes_on": null },
  "provenance": {
    "source_url": "https://pmkisan.gov.in",
    "effective_date": "2019-02-01",
    "last_verified_at": "2026-11-01T00:00:00Z",
    "needs_review": false
  },
  "created_at": "2026-11-15T00:00:00Z",
  "updated_at": "2026-11-15T00:00:00Z"
}
```

## Fields
| Field | Notes |
| :--- | :--- |
| `scheme_id` | Stable slug, unique |
| `rules` | Tree of `all` / `any` / `not` with leaf `{field, op, value}`. Ops: `eq ne gt gte lt lte in nin exists` |
| `benefit.estimated_annual_value_inr` | Used in ranking (F16) |
| `form_schema.fields[].map_from` | Dot-path into the profile; `null` + `ask_user` means ask the citizen |
| `submission.mode` | `api`, `portal_automation`, `guided_fallback` |
| `submission.gates_expected` | Used to warn the user: `otp`, `captcha`, `consent` |
| `provenance.needs_review` | Set by F19 change detection; hides scheme from recommendations until reviewed |

## Indexes
| Index | Why |
| :--- | :--- |
| `{ scheme_id: 1 }` unique | Lookups |
| `{ status: 1, level: 1, state: 1, category: 1 }` | Candidate filtering |
| `{ "deadlines.closes_on": 1 }` | Deadline reminders |
| text index on `name.en`, `name.hi`, `benefit.summary` | Search |

## Rules
- Rule evaluation is deterministic code. The LLM never decides hard eligibility.
- A change to `rules` or `form_schema` bumps `form_schema.version`; existing applications keep the version they started with.
