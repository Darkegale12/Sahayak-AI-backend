# Citizen AI Engine — System Architecture

## System Topography

```
Citizen Frontend (Next.js / React)
        │
        │ REST / HTTPS
        ▼
Core Backend (Java / Spring Boot)
        │
        │ REST / Service API Key
        ▼
Citizen AI Engine (Python / FastAPI)
        │
        ├── Master Planner / Orchestrator Agent (Google ADK 2.x)
        │       │
        │       ├── Scheme Recommendation Agent ────► RAG Pipeline ──► Qdrant
        │       ├── Document Intelligence Agent ───► OCR Pipeline ──► PaddleOCR / PyMuPDF
        │       ├── Citizen Profile Agent ─────────► Core Backend Client
        │       ├── Eligibility Agent ──────────────► Rule Engine + LLM Explanation
        │       ├── Application Generation Agent ──► Form Schema Mapping
        │       ├── Verification Agent ────────────► Human Checkpoint (OTP/CAPTCHA/Consent)
        │       ├── Submission Assistance Agent ───► Payload Handover
        │       ├── Application Tracking Agent ────► Portal API Adapters
        │       └── Notification Agent ────────────► SMS/Email Payload Formatting
        │
        └── Infrastructure Integration Clients
                ├── PostgreSQL (Eligibility rules, Workflow state)
                ├── Qdrant (Vector database for scheme RAG)
                ├── Redis (LLM caching & Session state)
                └── MinIO (Temporary document uploads)
```

## Component Boundaries

1. **AI Engine (This Repository)**: Owns LLM calls, multi-agent workflows, Google ADK orchestration, RAG retrieval, OCR, eligibility reasoning, and application draft preparation.
2. **Core Backend (Spring Boot)**: Owns authentication, citizen account management, enterprise business entities, official submission execution, and database records of authority.
3. **Frontend (Next.js)**: User interface, forms, human-in-the-loop interaction dialogs.
