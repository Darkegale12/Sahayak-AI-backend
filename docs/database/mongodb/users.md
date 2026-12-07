# `users` Collection

**Purpose:** Stores registered user account identity and authentication provider mapping.

## Fields

| Field | Type | Required | Validation / Notes |
|---|---|---|---|
| `_id` | `ObjectId` | Yes | Primary key |
| `external_user_id` | `string` | Yes | 2–128 chars; unique index |
| `email` | `string \| null` | No | Max 254 chars; sparse unique index |
| `phone_hash` | `string \| null` | No | Max 128 chars (hashed phone, never raw) |
| `auth_provider` | `string` | Yes | Default `"supabase"` |
| `role` | `string` | Yes | Default `"student"` |
| `is_active` | `bool` | Yes | Default `true` |
| `created_at` | `datetime` | Yes | UTC timestamp |
| `updated_at` | `datetime` | Yes | UTC timestamp |

## Indexes & Validation
- Unique index: `external_user_id`
- Unique sparse index: `email`
- `$jsonSchema` validator enforces `external_user_id`, `role`, `is_active`.
