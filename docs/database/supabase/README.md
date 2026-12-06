# Supabase — Authentication Only

## Purpose
**Simple:** Supabase is the front desk: it checks who you are. We do **not** keep our business data there.
**Technical:** The frontend (owned by Poorva) uses Supabase Auth (Google OAuth, later phone/email). The AI engine only **verifies the JWT**; it never writes to Supabase Postgres.

## What the Engine Reads From the JWT
| Claim | Use |
| :--- | :--- |
| `sub` | Becomes `citizen_id` everywhere |
| `email` / `phone` | Optional contact defaults (user confirms) |
| `exp`, `iat` | Expiry validation |
| `aud` = `authenticated` | Must match |
| `app_metadata.role` | `citizen` (default) or `admin` for the console (F12) |

## Verification
- Algorithm and keys: use the project's JWKS endpoint (asymmetric signing keys) where available; otherwise the HS256 JWT secret from env `SUPABASE_JWT_SECRET`.
- Reject expired, wrong-audience, or missing tokens with `401`.
- Admin endpoints additionally require `app_metadata.role == "admin"` (set only server-side in Supabase, never by the user).

## Environment
```
SUPABASE_URL=...
SUPABASE_JWKS_URL=...      # preferred
SUPABASE_JWT_SECRET=...    # fallback for HS256
```

## Free-tier Notes
- Free projects pause after about a week of inactivity, so keep a heartbeat or upgrade for demos and production.
- Row-Level Security is not used since the frontend does not read our data directly. All data access goes through the engine.

## Future Option
If we need a reporting database, Supabase Postgres can host a read-only replica of selected Mongo data (see [../postgres/README.md](../postgres/README.md)).

