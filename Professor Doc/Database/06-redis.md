# 6. Redis — The Short-Term Memory

## What it is (simple)
A very fast in-memory store. Everything in it can have a **self-destruct timer** (TTL). We use it for things that are **temporary or need speed**, never as the only copy of important data.

## What we keep in Redis, and why

| Key | Holds | TTL | Problem it solves |
| :--- | :--- | :--- | :--- |
| `dl:sess:{request_id}` | request_id → citizen_id | 60 min | Stops user A reading user B's DigiLocker data |
| `hitl:token:{hash}` | pause token for OTP/CAPTCHA step | 10 min | Secure, single-use, auto-expiring resume permission |
| `hitl:lock:{app_id}` | lock | 30 s | Prevents double "resume" |
| `elig:{citizen}:{profile_version}` | eligibility cache | 24 h | Avoids repeated costly AI calls |
| `llm:cache:{hash}` | cached LLM output (non-personal) | 1–24 h | Saves cost and time |
| `llm:budget:{date}` | daily token counter | 48 h | Stops runaway AI spending |
| `rl:{route}:{citizen}` | request counter | 60 s | Rate limiting against abuse |
| `chat:ctx:{session}` | recent chat turns | 30 min | Fast chat |
| `q:*` streams | work queues | — | Background jobs (OCR, notifications) |
| `sse:{citizen}` | pub/sub channel | — | Live push of notifications to the browser |
| `adapter:circuit:{id}` | circuit state | 5 min | Fast breaker checks |

## Technical ideas to explain

### TTL (Time To Live)
`SET key value EX 600` → key disappears after 600 seconds automatically. No cleanup code, no forgotten secrets.

### Atomic operations
- `SET key val NX EX 30` = "set only if not exists" → safe **lock**.
- `INCR` = atomic counter → safe **rate limiter** and **budget**.
- `GETDEL` = read-and-delete in one step → **single-use token**.

### Rate limiting (fixed window)
`INCR rl:route:user`; if it is the first hit set `EXPIRE 60`; if count > limit → HTTP 429. Protects AI endpoints and OTP resume from abuse.

### Pub/Sub + SSE
When a notification is created, the engine publishes to `sse:{citizen}`; the open server connection streams it to the browser (Server-Sent Events). Result: **real-time** "OTP needed" alerts.

### Streams (queues)
Consumer groups let several workers share jobs and reclaim jobs from crashed workers.

## Failure design
- If Redis goes down: citizen-facing resume says "try again". **Mongo state is unaffected.**
- Therefore Redis is **not a source of truth**.

## Why Redis and not "just Mongo TTL"?
Mongo TTL deletes lazily (about every 60 seconds), and Mongo isn't built for locks, per-second counters or pub/sub at speed. Redis is the right tool for these.

## Local / free
`docker run -d -p 6379:6379 redis:7` or Upstash free tier.

