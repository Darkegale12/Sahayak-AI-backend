# 8. Viva — Likely Questions and Confident Answers

## Architecture & choices

**Q1. Why MongoDB instead of MySQL/PostgreSQL?**
Our data is nested and varies by document and scheme (forms, extracted certificate facts, rule trees). Documents map naturally. We still enforce structure with `$jsonSchema` validators and get ACID transactions via a replica set. We also avoided running two databases to keep the system simple and reliable.

**Q2. Then why is Redis needed?**
Some data is temporary and secret-adjacent: OTP-pause tokens, rate limits, caches, locks, queues. Redis has per-key expiry, atomic operations and pub/sub. Nothing in Redis is the only copy of important data.

**Q3. Why are files not stored in the database?**
Files bloat and slow the database. We store files in object storage (private, auto-deleting) and keep only a reference and the extracted facts in MongoDB.

**Q4. Why Supabase and not your own login?**
Authentication is security-critical. Supabase handles OAuth and issues signed JWTs. We only verify them. We do not store business data there.

**Q5. Will you ever use PostgreSQL?**
Only if we need SQL reporting or a financial ledger, as a read-only copy fed from MongoDB. MongoDB stays the single source of truth.

**Q6. What is the "single source of truth"?**
The one place that holds the real data. Here it is MongoDB. Redis, caches and vector indexes are derived and rebuildable.

## Security

**Q7. Why don't you store the full Aadhaar?**
Data minimisation. If the database leaks, the full number could be misused. Law and UIDAI guidance also expect masking. We keep the last 4 digits for display only.

**Q8. Why also store a hash?**
To detect duplicate accounts for the same Aadhaar without keeping the number. A hash is a one-way fingerprint: same input gives the same output, but you can't reverse it.

**Q9. Why HMAC and not normal SHA-256?**
Aadhaar numbers have a small search space (~10¹¹–10¹²). With plain SHA-256, an attacker with our database could hash all possibilities and recover numbers. HMAC mixes in a secret key kept outside the database, so a database dump alone is useless.

**Q10. Why not bcrypt?**
bcrypt is deliberately slow for passwords. We need fast deterministic matching, so keyed HMAC is the right choice.

**Q11. Why don't you store OTPs?**
They're single-use secrets belonging to the citizen and the portal. Storing them adds risk and no value. We pass them straight to the portal session and discard them. We never solve or bypass OTP/CAPTCHA. We pause and ask the human.

**Q12. How do you stop one user reading another's data?**
`citizen_id` comes only from the verified JWT `sub`, never from the request body, and every query filters by it. DigiLocker `request_id`s are bound to the citizen in Redis. This prevents IDOR (broken access control).

**Q13. What is a JWT and how do you verify it?**
A signed token with claims (user id, expiry, audience). We verify the signature with Supabase's key, plus expiry and audience.

**Q14. How do you handle privacy law (DPDP)?**
Consent records with purpose, ability to revoke and delete, data minimisation, automatic deletion (TTL), masked storage, and log redaction.

**Q15. What happens if the database is leaked?**
No full Aadhaar, no OTPs, no raw documents beyond a short window, tokens are hashed, Aadhaar hashes are HMAC-keyed. Impact is limited by design. Field-level encryption is planned as an extra layer.

## Reliability

**Q16. How do you avoid duplicate applications?**
Idempotency keys with a unique index, and a partial unique index allowing one active application per scheme per citizen.

**Q17. What is a transaction and where do you use it?**
All-or-nothing operations. When changing application state, we update `applications` and append to `application_events` in one transaction.

**Q18. What is optimistic locking?**
A `version` field. An update only applies if the version is unchanged, preventing lost updates from concurrent edits without heavy locks.

**Q19. What if a government portal is down?**
A circuit breaker stops retries after repeated failures and the application goes to a fallback packet: pre-filled data, official link, steps, and ARN upload so tracking continues.

**Q20. What if the user never enters the OTP?**
The checkpoint expires in 10 minutes; a sweeper moves the application to a safe state and notifies the user. After three failed attempts we offer fallback.

**Q21. Why is eligibility rule-based and not just AI?**
Eligibility is a legal/financial decision and must be consistent and testable. Rules run as deterministic code. The AI ranks and explains. Low-confidence OCR is confirmed by a human.

**Q22. Why an append-only audit log?**
Trust and traceability. Nobody (including our code) can rewrite history; DB permissions allow insert and read only.

**Q23. What is TTL and why use it?**
Time-to-live: data deletes itself after a set time. It enforces retention and privacy automatically.

## Scalability

**Q24. Will it scale to thousands of schemes and users?**
Schemes are data, not code, so adding thousands is just inserts. Indexes are designed for common queries (compound, partial, unique). Redis caching and rate limits protect AI cost. MongoDB scales via a bigger cluster and sharding if needed.

**Q25. Free tier limits?**
Atlas M0 (512 MB), Upstash free, R2/MinIO and Supabase free are enough for the project and demo; production would move to paid tiers without code changes, since we use standard APIs.

## Honest-status questions

**Q26. Is everything implemented?**
The architecture, schemas, indexes and security rules are fully designed and documented. The prototype runs MongoDB with seeded users, schemes and applications; Redis, object storage, JWT verification, hashed Aadhaar and the full state machine are the next implementation phases.

**Q27. What are the limitations?**
Many portals have no public API, so fallback is the common path. Production DigiLocker access needs official approval. Field-level encryption and antivirus scanning are future work.

## Ten terms to know

| Term | One-line meaning |
| :--- | :--- |
| Hash | One-way fingerprint of data |
| HMAC | Hash mixed with a secret key |
| TTL | Auto-delete timer |
| Idempotency | Doing it twice = doing it once |
| ACID | Atomic, Consistent, Isolated, Durable |
| Optimistic locking | Version check on update |
| JWT | Signed identity token |
| Circuit breaker | Stop calling a failing service |
| Data minimisation | Keep only what you need |
| Single source of truth | One authoritative store |

