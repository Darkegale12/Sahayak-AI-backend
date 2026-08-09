# Workflow State Machine & Lifecycle

## State Flow Diagram

```
REQUEST_RECEIVED ──► INTENT_ANALYZED ──► SCHEMES_RETRIEVED ──► SCHEME_SELECTED
                                                                     │
                                                                     ▼
COMPLETED ◄── TRACKING ◄── SUBMITTED ◄── READY_FOR_SUBMISSION ◄── USER_REVIEW_REQUIRED
                                                 ▲                      │
                                                 │                      ▼
                                      VERIFICATION_REQUIRED ◄── ELIGIBILITY_EVALUATED
```

## Failure & Human Intervention States

- `REQUIRES_USER_ACTION`: Pauses workflow when citizen input or missing documents are needed.
- `REQUIRES_HUMAN_REVIEW`: Stops automated workflow for explicit user consent, CAPTCHA, or OTP input.
- `FAILED`: Terminal error state with structured `AgentError` details.
