# Redis — Key Patterns & TTLs

## Purpose
**Simple:** Redis is the system's short-term memory. Things here are allowed to disappear, so nothing here is the only copy of important data.
**Technical:** Ephemeral state, locks, caches, rate limits, queues and pub/sub. Every key has a TTL except queues and counters that are explicitly managed.

## Key Patterns
| Key | Type | TTL | Purpose | Example |
| :--- | :--- | :--- | :--- | :--- |
| `dl:sess:{setu_request_id}` | hash | 60 min | Binds Setu `request_id` → `citizen_id` so nobody reads another user's data | `{citizen_id, created_at}` |
| `hitl:token:{sha256(token)}` | hash | 10 min | Pause token for an OTP/CAPTCHA gate | `{application_id, checkpoint_id, attempts}` |
| `hitl:lock:{application_id}` | string (NX) | 30 s | Only one resume at a time | — |
| `elig:{citizen_id}:{profile_version}` | string (JSON) | 24 h | Cached eligibility result | top schemes |
| `llm:cache:{sha256(prompt+model)}` | string | 1–24 h | Deterministic LLM response cache for non-personal prompts | — |
| `llm:budget:{yyyymmdd}` | counter | 48 h | Daily token spend guard (F18) | `INCRBY` |
| `rl:{route}:{citizen_id}` | counter | 60 s | Rate limit window | — |
| `chat:ctx:{session_id}` | list | 30 min | Recent turns for fast chat | — |
| `q:notify` / `q:reminders` / `q:ocr` | list/stream | none | Work queues | Redis Streams recommended |
| `sse:{citizen_id}` | pub/sub channel | none | Push notifications to open browser tabs | — |
| `adapter:circuit:{adapter_id}` | hash | 5 min | Circuit-breaker state | `{state, opened_at}` |
| `lock:sweeper:{name}` | string (NX) | 60 s | Leader election for background jobs | — |

## Rules
- **Never store OTP or CAPTCHA values.** Only the token that lets the user resume.
- Tokens are stored as hashes; the plain token goes only to the browser.
- Use `SET key value NX EX ttl` for locks; use Lua or `GETDEL` for single-use tokens.
- If Redis is down: citizen-facing endpoints fail safely (HITL resume returns "try again"); durable state in Mongo is unaffected.
- Use Redis Streams with consumer groups for queues so a crashed worker's job can be reclaimed.

## Local & Free
- Local: `docker run -d -p 6379:6379 redis:7`
- Free cloud: Upstash (command limits apply; avoid chatty polling).

