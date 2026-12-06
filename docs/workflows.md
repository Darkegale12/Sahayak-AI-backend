# Workflow State Machine, HITL Checkpoints & Fallbacks

## 1. Application Lifecycle State Machine

```
DRAFT_CREATED ──► AUTO_FILLED ──► USER_REVIEW_REQUIRED ──► READY_FOR_SUBMISSION
                                          │                        │
                                          ▼                        ▼
                                REQUIRES_USER_ACTION      REQUIRES_HUMAN_REVIEW
                                (missing doc / low OCR)   (OTP / CAPTCHA / Consent)
                                          │                        │
                                          └──────────┬─────────────┘
                                                     ▼
                                           SUBMISSION_IN_PROGRESS
                                            │                  │
                              API / Portal  │                  │ Portal Unavailable /
                              Succeeded     ▼                  ▼ Timeout / Unsupported
                                        SUBMITTED     FALLBACK_GUIDED_SUBMISSION
                                            │                  │
                                            │   User Uploads   │
                                            │   ARN / Receipt  │
                                            ◄──────────────────┘
                                            │
                                            ▼
                              UNDER_REVIEW ──► APPROVED / REJECTED
```

## 2. Human-in-the-Loop (HITL) Pause States

| State | Trigger | System Behavior | Resume Condition |
| :--- | :--- | :--- | :--- |
| `REQUIRES_USER_ACTION` | Missing required document or OCR confidence `< 0.75` | Pauses auto-fill, highlights exact missing/low-confidence fields, sends notification | Citizen uploads document or confirms extracted values |
| `REQUIRES_HUMAN_REVIEW` | Portal requests **OTP**, **CAPTCHA**, or **final legal consent** | Halts automation immediately, stores checkpoint in Redis/MongoDB, notifies citizen | Citizen submits OTP/CAPTCHA or explicit consent in UI |

> **Strict Rule**: The engine **never** attempts to solve, guess, or bypass CAPTCHAs or OTPs.

## 3. Fallback Strategy (If Automated Submission Fails)

If an external government portal is down, times out, rejects the automated payload, or lacks an official API:
1. Application transitions to `FALLBACK_GUIDED_SUBMISSION` (never silently dropped).
2. Engine generates a **Pre-Filled Submission Packet** (structured field values + attached verified document references + official portal URL) stored temporarily in Object Storage.
3. Citizen receives an in-app + email/SMS notification with:
   - Exact reason automated submission could not complete.
   - One-click download/copy of their 100% auto-filled data.
   - Direct link to the official portal and an **Upload ARN / Receipt** action so tracking continues seamlessly.
4. If the citizen is later found ineligible (`REJECTED`), the engine automatically surfaces the **next best eligible alternative scheme(s)** from their profile.

## 4. Audit & Recovery

Every state transition appends an immutable event to `audit_logs` in MongoDB:
- `application_id`, `citizen_id`, `from_state`, `to_state`, `actor` (`agent` | `citizen` | `portal_adapter`), `timestamp`, and `metadata` (with PII redacted).
