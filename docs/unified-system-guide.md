# Sahayak AI Backend — Unified 4-Module Architecture, `.env` & Testing Guide

> **Branch:** `dev` (combines `feature/discovery-query-intent`, `feat/document-vault-management`, `feat/deterministic-eligibility-engine`, and `feature/mongodb-database-webscraping`).

---

## 1. How the 4 Team Modules Align (What Comes After What)

```mermaid
flowchart LR
    S["Background: Scrapers & DB\n(app/scrapers/ + app/db/)"] -. seeds schemes .-> DB[("MongoDB")]

    U["1. Citizen Signs In & Uploads Docs\nDocument Vault + DigiLocker\n(/api/v1/documents/*, /api/v1/digilocker/*)"] --> DB
    DB --> I["2. Citizen Types/Speaks Goal\nDiscovery & Query Intent + 5-Layer Guardrails\n(/api/v1/intent/resolve)"]
    I -- CHECK_ELIGIBILITY --> E["3. Deterministic Eligibility & Top-Benefit Ranker\n(/api/v1/eligibility/recommend)"]
    I -- DOCUMENT_VAULT_QUERY --> U
    I -- START_APPLICATION --> A["4. Auto-Fill Draft + ADK MainOrchestratorAgent\n(/api/v1/sahayak/applications/draft)"]
    E --> A
```

### Step-by-Step Citizen Sequence
1. **Step 1 — Document Vault & DigiLocker (`feat/document-vault-management`)**:
   - Citizen authenticates (Supabase JWT or dev header `X-Citizen-Id`).
   - Uploads PDF/JPG/PNG (`POST /api/v1/documents/upload`) or connects DigiLocker (`POST /api/v1/digilocker/start`).
   - OCR extracts fields with `< 0.75` confirmation gate; `POST /api/v1/documents/{id}/confirm` persists to `citizen_documents` AND syncs into `user_profiles.documents` (bumping `profile_version`).
2. **Step 2 — Discovery & Query Intent (`feature/discovery-query-intent`)**:
   - Citizen types any English, Hindi, Marathi, or Hinglish query in the omnibox (`POST /api/v1/intent/resolve`).
   - 5-layer guardrails scrub Indian PII and block prompt/NoSQL injection, OTP bypass, and off-topic chatter.
   - Local `bge-small-en-v1.5` embeddings + Indic lexicon match the scheme, read live readiness from both `user_profiles` and `citizen_documents`, and emit a structured `handoff` (`ELIGIBILITY_ENGINE`, `DOCUMENT_VAULT`, `FORM_AUTOFILL_ENGINE`, `APPLICATION_TRACKER`, or `QNA_RESPONDER`).
3. **Step 3 — Deterministic Eligibility & Top-Benefit Ranker (`feat/deterministic-eligibility-engine`)**:
   - `POST /api/v1/eligibility/recommend` evaluates recursive JSON rule trees (Kleene 3-valued logic) deterministically, ranks top 2–3 schemes by annual rupee value (`estimated_annual_value_inr`) + match score, caches by `(user_id, profile_version)`, and flags exact `missing_documents`.
4. **Step 4 — Auto-Fill, Orchestration & Tracking (`app/intent/main_orchestrator_agent.py` + `sahayak.py`)**:
   - `START_APPLICATION` invokes Google ADK `MainOrchestratorAgent` (for `nvsp-voter-id`, `pm-kisan`, `nsp-scholarship`) or hands off to `POST /api/v1/sahayak/applications/draft` & `/submit`.
5. **Background Pipeline — Normalized Scholarship DB & Scrapers (`feature/mongodb-database-webscraping`)**:
   - `app/scrapers/` (NSP, AICTE, MahaDBT) + `app/db/seed_scholarships.py` collect public scholarship guidelines, detect rule changes, and respect `robots.txt` / CAPTCHA gates.

---

## 2. Complete `.env` Reference (What You Need)

### Required for Local Development
```env
APP_NAME=sahayak-ai-engine
APP_ENV=development
LOG_LEVEL=INFO
API_HOST=0.0.0.0
API_PORT=8000

# MongoDB
MONGODB_URI=mongodb://localhost:27017/
MONGODB_DB_NAME=BE_Project_Sahayak_AI_User_Information_DB

# AI Models (Gemini Free Tier + Local Ollama Fallback)
GEMINI_API_KEY=your_gemini_api_key
DEFAULT_MODEL=gemini-3.5-flash-lite
ELIGIBILITY_MODEL_ID=gemini/gemini-3.5-flash-lite
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b

# Auth (Dev allows X-Citizen-Id header; Production requires SUPABASE_JWT_SECRET)
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
SUPABASE_JWT_SECRET=your_supabase_jwt_secret
ALLOW_DEV_HEADER_AUTH=true
```

### Optional / Production Services
```env
# Document Vault & MinIO (falls back to in-memory if MinIO is offline locally)
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET_NAME=sahayak-docs
AADHAAR_HMAC_SECRET=change-me-to-32-char-random-secret-in-prod
ENABLE_PADDLEOCR=false

# Setu DigiLocker (falls back to labeled mock mode if placeholders)
SETU_BASE_URL=https://dg-sandbox.setu.co
SETU_CLIENT_ID=your_setu_client_id
SETU_CLIENT_SECRET=your_setu_client_secret
SETU_PRODUCT_INSTANCE_ID=your_setu_product_instance_id
SETU_REDIRECT_URL=http://localhost:8443/dashboard?digilocker=success

# Local Offline Embeddings (auto-detected if folder exists in models/embeddings/)
# LOCAL_EMBEDDING_MODEL_PATH=models/embeddings/bge-small-en-v1.5
```

---

## 3. How to Expand the Backend Cleanly

| What You Want to Add | Where to Add It (Zero Core Rewrites) |
| :--- | :--- |
| **New Government Scheme** | Insert a declarative JSON doc (with `rules`, `benefit.estimated_annual_value_inr`, `required_documents`, `form_schema`) into MongoDB `schemes` — Intent, Eligibility, and Auto-Fill pick it up automatically. |
| **New Portal Scraper** | Subclass `BaseScholarshipScraper` in `app/scrapers/<portal>.py` and implement `parse_public_scheme_info()`. |
| **New Document Type** | Add enum value to `DocumentType` in `app/schemas/documents.py` + extraction rules in `app/ocr/extraction/extractor.py`. |
| **New Citizen Intent** | Add enum in `app/intent/constants.py`, multilingual triggers in `app/intent/lexicon.py`, and handoff mapping in `app/intent/service.py`. |
| **New Real-Time Portal Adapter** | Implement `app/integrations/government/<portal>.py` and wire HITL pause/resume (`REQUIRES_HUMAN_REVIEW`). |

---

## 4. How to Test Feature by Feature (PowerShell)

```powershell
cd "c:\Users\Hp\Desktop\BE Project\citizen-ai-engine"

# 1. Run Eligibility + Normalized DB/Scrapers + Intent Core tests
python -m pytest tests/eligibility tests/db tests/intent/test_step1_guardrails.py tests/intent/test_step3_mongo_context.py -v

# 2. Run all 24 Intent & API E2E tests
python -m unittest discover -s tests\intent -p "test_step*.py" -v

# 3. Run the 15 Vivid Indian-Market Use Cases (live BGE + MongoDB + Google ADK)
python scripts/test_15_indian_intent_cases.py

# 4. Run Document Vault tests (requires `pip install PyMuPDF`)
python -m pytest tests/unit/test_document_validation_and_ocr.py tests/unit/test_document_tools.py tests/integration/test_document_vault_api.py -v
```
