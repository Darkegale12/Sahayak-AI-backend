# Multi-Agent Architecture & Responsibilities

## 1. Orchestration Model

`citizen-ai-engine` uses a structured multi-agent pipeline powered by **Google Gemini (`google-genai`)** with deterministic Pydantic schemas for inter-agent handoffs and MongoDB/Redis persistence for workflow state.

## 2. Core Agents

| Agent | Responsibility | Input | Output |
| :--- | :--- | :--- | :--- |
| **`DocumentProfileAgent`** | Reads DigiLocker KYC + OCR-extracted document facts + stored MongoDB profile; normalizes demographics, income, category, landholding, and education. | `citizen_id`, raw DigiLocker/OCR payloads | `VerifiedCitizenContext` (flags low-confidence `< 0.75` fields) |
| **`SchemeEligibilityAgent`** | Evaluates declarative scheme rules + Gemini reasoning; ranks and returns the **top 2–3 highest-value eligible schemes** with rationale and missing docs. | `VerifiedCitizenContext`, `schemes` catalog | `EvaluationSummaryResult` |
| **`ApplicationAutoFillAgent`** | Maps `VerifiedCitizenContext` onto a scheme's declarative `form_schema` to produce a complete pre-filled draft. | `VerifiedCitizenContext`, `form_schema` | `AutoFilledApplicationDraft` |
| **`SubmissionAndFallbackAgent`** | Executes submission via portal adapter; pauses immediately on OTP/CAPTCHA/consent (`REQUIRES_HUMAN_REVIEW`), or generates a pre-filled fallback packet (`FALLBACK_GUIDED_SUBMISSION`) if the portal fails. | `AutoFilledApplicationDraft`, portal adapter | `SubmissionResult` / `FallbackPacket` |
| **`TrackingAndNotificationAgent`** | Monitors application status transitions, emits audit events, and dispatches in-app + Email/SMS notifications. | Workflow state transition event | `NotificationPayload` + `AuditLogEntry` |

## 3. Agent Design Rules

1. **Typed Contracts**: Every agent handoff uses strict Pydantic v2 models.
2. **Deterministic First, LLM Second**: Hard eligibility thresholds (age, income caps, state) are evaluated deterministically before LLM ranking and explanation.
3. **Human-in-the-Loop Safety**: No agent may bypass OTP, CAPTCHA, or legal consent gates.
