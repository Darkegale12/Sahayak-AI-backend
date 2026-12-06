# 5. Frontend TypeScript & Teammate Integration Contracts

## A. Main Endpoint: `POST /api/v1/intent/resolve`

### Request Body (Frontend TypeScript Omnibox)
```json
{
  "query": "I don't have voter ID. Start with my voter ID",
  "user_id": "user_teenage_student",
  "session_id": "isess-optional-123",
  "preferred_language": "en"
}
```

### Response Body
```json
{
  "query_id": "iq-9f1a2b3c4d",
  "session_id": "isess-optional-123",
  "intent": "START_APPLICATION",
  "confidence": 0.96,
  "guardrail": {
    "allowed": true,
    "code": "PASSED",
    "redacted_query": "I don't have voter ID. Start with my voter ID",
    "detected_language": "en",
    "pii_redacted_types": [],
    "user_feedback": null
  },
  "assistant_message": "Great news, Aarav Patel! All mandatory documents for Voter ID Card are already verified in your vault. Ready to generate your 100% auto-filled draft.",
  "matched_schemes": [
    {
      "scheme_id": "nvsp-voter-id",
      "name": "NVSP Form 6 — New Voter ID Card Registration",
      "short_name": "Voter ID Card",
      "category": "Civic & Identity",
      "similarity_score": 0.888,
      "matched_via": "alias"
    }
  ],
  "citizen_context": {
    "user_found": true,
    "user_id": "user_teenage_student",
    "citizen_name": "Aarav Patel",
    "verified_documents": ["Aadhaar Card", "12th Board Marksheet", "College Enrollment ID", "Caste Certificate", "Family Income Certificate", "Bank Passbook"],
    "pending_applications_count": 0,
    "pending_applications": [],
    "missing_documents_for_target": [],
    "missing_profile_fields_for_target": [],
    "ready_to_autofill": true
  },
  "handoff": {
    "target_module": "FORM_AUTOFILL_ENGINE",
    "endpoint_hint": "/api/v1/sahayak/applications/draft",
    "http_method": "POST",
    "matched_scheme_id": "nvsp-voter-id",
    "payload_template": {
      "user_id": "user_teenage_student",
      "scheme_id": "nvsp-voter-id"
    },
    "requires_login": false,
    "requires_missing_docs": false
  },
  "follow_up_questions": [],
  "resolution_engine": "gemini_agent"
}
```

---

## B. How Each Teammate Consumes `handoff`

| Teammate Focus | `handoff.target_module` | What Our Module Gives Them |
| :--- | :--- | :--- |
| **Form Filling & Scraping Teammate** | `FORM_AUTOFILL_ENGINE` | Verified `matched_scheme_id`, `payload_template`, `ready_to_autofill`, and exact `missing_profile_fields_for_target`. |
| **Eligibility Score Teammate** | `ELIGIBILITY_ENGINE` | `endpoint_hint: /api/v1/sahayak/evaluate/{user_id}` + pre-checked `verified_documents` list. |
| **Document Vault / MCP Teammate** | `DOCUMENT_VAULT` (or when `requires_missing_docs = true`) | Exact `missing_documents_for_target` list so their MCP/uploader knows which certificate to fetch next. |
| **Frontend TypeScript Team** | All modules | Renders `assistant_message`, shows `follow_up_questions` chips if `CLARIFICATION_NEEDED`, or triggers `handoff.endpoint_hint` on 1 click! |
