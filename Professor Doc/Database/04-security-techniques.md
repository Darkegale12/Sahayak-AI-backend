# 4. Security Techniques — What We Used and Why

This is the file to study most. It answers: *"Why hash? Why last-4 digits? Why HMAC? Why not store OTPs?"*

---

## 4.1 Why we do NOT store the full Aadhaar number

- **Simple:** If a database leaks, a full Aadhaar number can be misused for fraud. So we keep as little as possible.
- **Technical:** this is **data minimisation**: store only what the purpose needs. Aadhaar is sensitive personal data; Indian rules (Aadhaar Act / UIDAI guidance and the DPDP Act) restrict storage and require masking. Masked display (e.g., `XXXX-XXXX-4821`) is the common, accepted practice.

## 4.2 Why "last 4 digits"

- **Simple:** The last 4 digits are enough to *show* the user "this is your Aadhaar ending 4821", but not enough to *use* the Aadhaar.
- **Technical:** 4 digits = 10,000 possibilities for 1 of ~billions of numbers, so it identifies nothing on its own. It is used for **display and human confirmation** only.

## 4.3 Why we also store a hash

- **Problem:** we still need to detect "this Aadhaar already has an account" (duplicate prevention), but we have deleted the number. How can we compare something we don't keep?
- **Solution:** a **hash** is a one-way fingerprint. Same input → same fingerprint; you cannot go backwards from fingerprint to input.

```
Aadhaar 1234 5678 9012  ──hash──►  9f2c7a...  (stored)
Next signup, same number ──hash──►  9f2c7a...  (match → duplicate!)
```

- **Properties of a good hash:** deterministic, one-way, tiny change → totally different output.

## 4.4 Why HMAC (a *keyed* hash) and not plain SHA-256

- **Weakness of a plain hash for Aadhaar:** an Aadhaar number has only about 10¹¹–10¹² possibilities. An attacker who steals our database can simply **hash every possible number** (a *brute-force / rainbow-table attack*) and match fingerprints → recover real Aadhaar numbers in hours.
- **Fix:** **HMAC-SHA256** mixes a **secret key** (a "pepper") into the hash. The key is stored **outside the database** (environment/secret manager).

```
hash  = SHA256(aadhaar)                    ← attacker can brute-force offline
hmac  = HMAC_SHA256(secret_key, aadhaar)   ← attacker needs the key too
```

| Attacker has… | Plain SHA-256 | HMAC-SHA256 |
| :--- | :--- | :--- |
| Only the database dump | Can brute-force | **Cannot** (no key) |
| Database + key | Can brute-force | Can brute-force (so protect the key) |

- **Why not bcrypt/argon2 (password hashing)?** Those are *slow on purpose* for low-entropy passwords. Here we need a fast deterministic lookup/uniqueness check, so keyed HMAC is the right tool. The secret key provides the protection.
- **Sentence to remember:** *"We use HMAC-SHA256 because Aadhaar has a small search space; the secret key prevents offline brute-force from a leaked database."*

## 4.5 Why we NEVER store OTPs or CAPTCHA answers

- **Simple:** An OTP is a one-time secret that belongs to the citizen and the portal. We just pass it along.
- **Technical:** storing it gains nothing (it's single-use) and creates risk (leak, replay, legal liability). The OTP goes from the user's browser → engine → live portal session in memory, then is discarded. `hitl_checkpoints.resolution` stores only metadata (`{by: "citizen"}`).
- **Ethics/legal:** the engine **does not solve or bypass** OTP/CAPTCHA. It pauses and asks the human. This keeps us on the right side of portal terms and law.

## 4.6 Why the pause token is stored hashed

- The pause token proves "you are the person who may resume application X". If Redis or Mongo leaked, plain tokens could be used to hijack a paused application.
- We store `sha256(token)`; only the browser holds the real token. Token is high-entropy random, so plain SHA-256 is sufficient here (unlike Aadhaar).
- Single-use: consumed with `GETDEL`; expires in 10 minutes.

## 4.7 Log redaction

- **Problem:** developers often print request data to logs; logs then leak Aadhaar, PAN, phone, tokens.
- **Solution:** a logging processor scrubs patterns (12-digit Aadhaar, PAN format, OTP-like fields, bearer tokens, API keys) before writing. Same redaction applies before saving chat text and event messages.

## 4.8 Data minimisation and retention (TTL)

| Data | Kept for | Mechanism |
| :--- | :--- | :--- |
| Uploaded documents (raw file) | ~7 days | Object-storage lifecycle + `delete_after` |
| CAPTCHA images | 15 min | Lifecycle rule |
| Pause tokens | 10 min | Redis TTL |
| Recommendations | 180 days | Mongo TTL index |
| Chat | 90 days | Mongo TTL index |
| Audit events | ~2 years | Mongo TTL index |

- **Idea:** *keep data only as long as it has a purpose.* TTL (time-to-live) makes deletion automatic, so privacy does not depend on someone remembering.

## 4.9 Authentication & authorization

- **Authentication** (who are you?): Supabase Auth issues a **JWT** (signed token). The engine verifies the **signature**, **expiry**, and **audience**.
- **Authorization** (what may you touch?): `citizen_id` is taken from the verified JWT `sub` — **never from the request body**. Every query is filtered by that `citizen_id`.
- **Why it matters:** otherwise a user could change `user_id=other` and read someone else's Aadhaar data (an IDOR / broken-access-control vulnerability, the #1 OWASP risk).
- **DigiLocker session binding:** Setu `request_id` is bound to the `citizen_id` in Redis, so one user cannot query another's session.
- **Admin role:** `app_metadata.role = admin`, settable only server-side.

## 4.10 Encryption

- **In transit:** HTTPS/TLS for all traffic; TLS to Atlas and object storage.
- **At rest:** disk/server-side encryption on MongoDB (Atlas), object storage (SSE).
- **Field-level encryption** (e.g., MongoDB Client-Side Field Level Encryption) for phone/address is a **phase 3 option**, noted honestly as future work.

## 4.11 Principle of least privilege

- The app DB user has only the permissions needed. `application_events` allows **insert + find only**, so even a bug cannot rewrite history.
- Buckets are private; files are accessed via short-lived **pre-signed URLs** (2–5 minutes).

## 4.12 Input safety for uploads

- Allowlist of file types (PDF/JPEG/PNG), size limit (10 MB), verify **magic bytes** (real file type), not just the filename. Antivirus scan planned (phase 3).

## Summary table

| Technique | Problem solved |
| :--- | :--- |
| Data minimisation | Less data = less damage on leak |
| Last-4 digits | Safe display and confirmation |
| HMAC-SHA256 | Duplicate detection without brute-force risk |
| No OTP storage | Removes the replay/leak risk |
| Hashed pause tokens | Token theft from storage is useless |
| Log redaction | Accidental PII leakage in logs |
| TTL everywhere | Automatic retention and privacy |
| JWT verification + `sub` | Stops accessing others' data |
| Least privilege / append-only | Limits blast radius, protects audit |

