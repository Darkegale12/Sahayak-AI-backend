# `chat_sessions`

## Purpose
**Simple:** The conversation history with the Sahayak assistant, so it remembers what you asked.
**Technical:** Stores turns and a rolling summary for the multilingual assistant (F7, F14). Recent turns are also cached in Redis for speed. Long chats are summarised to cap token cost. (Phase 2.)

## Example
```json
{
  "_id": "ObjectId(...)",
  "session_id": "CHAT-8f21",
  "citizen_id": "b1f0c9e2-...",
  "schema_version": 1,
  "lang": "hi",
  "channel": "text",
  "messages": [
    { "role": "user", "text": "मुझे किसान योजना बताओ", "at": "2026-11-15T00:50:00Z" },
    { "role": "assistant", "text": "आप PM-Kisan के लिए पात्र हैं।", "at": "2026-11-15T00:50:02Z",
      "grounding": [{ "scheme_id": "pm_kisan", "source_url": "https://pmkisan.gov.in" }],
      "tokens": { "in": 420, "out": 85 } }
  ],
  "summary": "Citizen asked about farmer schemes; recommended PM-Kisan.",
  "message_count": 2,
  "created_at": "2026-11-15T00:50:00Z",
  "updated_at": "2026-11-15T00:50:02Z",
  "expires_at": "2027-02-15T00:50:02Z"
}
```

## Indexes
| Index | Why |
| :--- | :--- |
| `{ session_id: 1 }` unique | Lookup |
| `{ citizen_id: 1, updated_at: -1 }` | History list |
| TTL on `expires_at` | Auto-delete after 90 days |

## Rules
- The assistant can **read** the profile and recommendations via tools but cannot change applications without an explicit user action.
- When `messages` exceeds ~40, older turns are folded into `summary` and removed.
- Chat text is redacted for Aadhaar/PAN/OTP patterns before storing.

