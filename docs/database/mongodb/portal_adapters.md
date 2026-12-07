# `portal_adapters`

## Purpose
**Simple:** A list of the government websites/APIs we can talk to, and whether each one is working today.
**Technical:** Registry and health state of submission/tracking adapters. Used by the engine to choose `api`, `portal_automation` or `guided_fallback`, and by the admin console (F12) to see which portals are failing.

## Example
```json
{
  "_id": "ObjectId(...)",
  "adapter_id": "pm_kisan_portal",
  "schema_version": 1,
  "name": "PM-Kisan Portal",
  "capabilities": { "submit": false, "track": false, "prefill_packet": true },
  "mode": "guided_fallback",
  "enabled": true,
  "gates_expected": ["otp"],
  "health": {
    "status": "degraded",
    "last_check_at": "2026-11-15T00:00:00Z",
    "consecutive_failures": 2,
    "last_error_code": "TIMEOUT"
  },
  "circuit": { "state": "closed", "opened_at": null, "retry_after": null },
  "rate_limit_per_min": 10,
  "created_at": "2026-11-01T00:00:00Z",
  "updated_at": "2026-11-15T00:00:00Z"
}
```

## Indexes
| Index | Why |
| :--- | :--- |
| `{ adapter_id: 1 }` unique | Lookup |
| `{ enabled: 1, "health.status": 1 }` | Admin dashboard |

## Rules
- A circuit breaker opens after N consecutive failures; while open, new applications go directly to `FALLBACK_GUIDED_SUBMISSION`.
- Adapter secrets (portal credentials, if any) are **not stored here**. They come from environment or a secret manager.

