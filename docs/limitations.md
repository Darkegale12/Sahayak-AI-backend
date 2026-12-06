# Known System Limitations & Production Prerequisites

## 1. Government & External Integrations
- **DigiLocker / API Setu**: Sandbox credentials are used in development; production deployment requires approved Setu/API Setu production credentials and registered redirect URLs.
- **Government Portal Submissions**: Many state/central portals do not expose public submission APIs. Where no official API exists, the engine uses `FALLBACK_GUIDED_SUBMISSION` (pre-filled packet + official portal deep-link + manual ARN tracking).

## 2. Security & Compliance Constraints
- **No CAPTCHA/OTP Bypass**: The system will **never** bypass CAPTCHA, OTP, or identity verification mechanisms. Human-in-the-loop checkpoints (`REQUIRES_HUMAN_REVIEW`) are mandatory.
- **Current Prototype Gaps Being Hardened**:
  - Replace open CORS (`*`) with explicit origin allowlists.
  - Enforce Supabase JWT verification on all citizen-scoped endpoints.
  - Replace hardcoded frontend localhost probing and fallback Supabase keys with environment configuration (`VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`).
