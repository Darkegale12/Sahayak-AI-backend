# Security Architecture & Data Handling

## 1. Authentication & Authorization Boundary

1. **Citizen Authentication**: Handled by **Supabase Auth** (Google OAuth / credentials). Frontend sends `Authorization: Bearer <supabase_jwt>` on all protected API requests.
2. **Server-Side JWT Verification**: FastAPI verifies the Supabase JWT signature/claims on every protected endpoint and derives `citizen_id` (`sub`) strictly from the verified token — never from client-supplied `user_id` fields.
3. **DigiLocker Session Binding**: `request_id` from Setu is bound to the authenticated `citizen_id` in Redis with a short TTL, so no user can read another citizen's Aadhaar/document payload.
4. **CORS & Secrets**:
   - Production CORS allows only explicit origins (`CORS_ORIGINS`), never `*` with credentials.
   - `GEMINI_API_KEY`, `SETU_*` secrets, `SUPABASE_JWT_SECRET`, and DB credentials are server-side env vars only.
   - Frontend contains no hardcoded fallback keys.

## 2. PII Protection & Log Redaction

- Structured logging scrubs Aadhaar, PAN, OTPs, bearer tokens, and API keys.
- Raw DigiLocker XML/PDFs and uploads are stored temporarily in encrypted object storage and scrubbed on TTL; MongoDB stores normalized facts and masked identifiers (last 4 digits).

## 3. Human Verification Integrity

- **No CAPTCHA/OTP bypass**: the engine pauses in `REQUIRES_HUMAN_REVIEW` whenever a portal presents OTP, CAPTCHA, or consent.

## 4. Input Validation & Rate Limiting

- Upload MIME allowlist (`application/pdf`, `image/jpeg`, `image/png`) and max size.
- Redis-backed rate limiting on evaluation, DigiLocker initiation, and resume endpoints.
