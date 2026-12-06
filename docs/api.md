# REST API Specification (v1)

All protected endpoints require `Authorization: Bearer <supabase_jwt>`.

## 1. Health & Readiness
- **GET** `/api/v1/health` — Liveness probe.
- **GET** `/api/v1/health/ready` — Readiness probe (verifies MongoDB & Redis connectivity).

## 2. Citizen Profile & DigiLocker Onboarding
- **GET** `/api/v1/sahayak/me` — Fetch or initialize the authenticated citizen's normalized profile.
- **POST** `/api/v1/digilocker/start` — Create Setu DigiLocker consent session bound to the authenticated citizen.
- **GET** `/api/v1/digilocker/status/{request_id}` — Check consent status (ownership-verified).
- **GET** `/api/v1/digilocker/aadhaar/{request_id}` — Fetch verified Aadhaar & sync normalized facts into `citizen_profiles`.
- **POST** `/api/v1/documents/analyze` — Upload supporting document (PDF/image) for OCR extraction & confidence check.

## 3. Scheme Discovery & Eligibility (Top 2–3 Recommendations)
- **GET** `/api/v1/sahayak/schemes` — List declarative schemes & metadata.
- **GET** `/api/v1/sahayak/schemes/{scheme_id}` — Get scheme eligibility criteria & declarative `form_schema`.
- **POST** `/api/v1/sahayak/evaluate` — Run `DocumentProfileAgent` → `SchemeEligibilityAgent` for the authenticated citizen; returns top 2–3 high-value eligible schemes with match scores, key benefits, and missing-doc flags.

## 4. Application Auto-Fill, HITL & Fallbacks
- **POST** `/api/v1/sahayak/applications/draft` — Generate 100% auto-filled application draft (`DRAFT_CREATED` / `AUTO_FILLED`).
- **POST** `/api/v1/sahayak/applications/{app_id}/submit` — Start submission; either completes (`SUBMITTED`), pauses for OTP/CAPTCHA/consent (`REQUIRES_HUMAN_REVIEW`), or triggers `FALLBACK_GUIDED_SUBMISSION`.
- **POST** `/api/v1/sahayak/applications/{app_id}/resume` — Submit human-entered OTP, CAPTCHA token, or consent confirmation to resume a paused workflow.
- **POST** `/api/v1/sahayak/applications/{app_id}/fallback-arn` — Record manual portal ARN/receipt when submitted via guided fallback.
- **GET** `/api/v1/sahayak/applications` — List citizen's applications, current state, and audit timeline.

## 5. Notifications
- **GET** `/api/v1/notifications` — List in-app notifications (action needed, submitted, fallback ready, status updates).
- **PATCH** `/api/v1/notifications/{id}/read` — Mark notification as read.
- **GET** `/api/v1/notifications/stream` — SSE stream for real-time HITL & status alerts.
