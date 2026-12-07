# Sahayak AI Engine — Document Management, Secure Storage & Integration

## 1. Feature Objective

Feature 1 (**Document Management, Secure Storage & Document Integration**) provides the citizen Document Vault for `sahayak-ai-engine`. It enables citizens to upload welfare-related documents once, extract structured attributes with field-level confidence scoring, confirm uncertain fields, reuse previously uploaded files across scheme applications, store original binaries privately in MinIO, and optionally fetch issuer-backed documents via a modular DigiLocker adapter.

Key design guarantees:
- **OCR is never treated as proof of authenticity**: manual uploads carry `is_authenticity_verified = false` even after citizen confirmation.
- **Strict citizen ownership**: every vault read, extraction, confirmation, download, and deletion validates ownership against the authenticated `citizen_id`.
- **Source separation**: manual uploads (`source="upload"`) and DigiLocker pulls (`source="digilocker"`) are explicitly tagged and distinguishable.

---

## 2. Supported Document Categories

Defined in [`app/schemas/documents.py`](../app/schemas/documents.py) (`DocumentType`):

| Category Enum | Description |
| :--- | :--- |
| `aadhaar` | Aadhaar / Identity proof (stored masked as `XXXX-XXXX-<last4>`) |
| `income_certificate` | Family / Annual Income Certificate |
| `caste_certificate` | Caste / Social Category / EWS Certificate |
| `domicile_certificate` | State Domicile / Residence Certificate |
| `ration_card` | NFSA / BPL / APL Ration Card |
| `land_record` | Land Records / 7/12 Extract / Khasra-Khatauni |
| `bank_passbook` | Bank Account Passbook (account number masked on extraction) |
| `disability_certificate` | Disability / UDID Certificate |
| `education_certificate` | Marksheets, Degree Certificates, College Bonafide |

Additional compatible enum values (`pan`, `voter_id`, `driving_license`, `passport`, `bank_statement`, `electricity_bill`, `birth_certificate`, `other`, `unknown`) are also supported.

---

## 3. Architecture

```text
FastAPI Endpoints (app/api/v1/documents.py, app/api/v1/endpoints/digilocker.py)
        │  (Auth via Supabase JWT or dev X-Citizen-Id in deps.py)
        ▼
DocumentService (app/services/document_service.py)  ◄── DocumentVaultTools (app/agents/document/tools.py)
   ├── Validation & SHA-256 Deduplication
   ├── MinIOClient (app/integrations/minio/client.py)        -> Private object storage (sahayak-docs)
   ├── MongoDBManager (app/integrations/mongodb.py)          -> citizen_documents & digilocker_consents
   ├── DocumentIntelligenceAgent (app/agents/document/agent.py)
   │      └── DocumentProcessingPipeline (app/ocr/pipeline.py)
   │             ├── DocumentPreprocessor (Pillow / OpenCV / PyMuPDF)
   │             ├── OCRExtractor + PaddleOCRProvider (PyMuPDF + PaddleOCR)
   │             └── OCRValidator (field confidence + cross-doc consistency)
   └── DigiLockerAdapter (app/integrations/government/digilocker.py)
          ├── Live Setu / API Setu Requester mode (when credentials configured)
          └── Mock mode (clearly labeled when credentials unavailable)
```

---

## 4. Document Upload Workflow

1. **Authenticate Citizen**: `get_current_citizen_id` resolves `citizen_id` from a verified Supabase JWT (`sub` claim) or `X-Citizen-Id` in non-production development mode.
2. **Validate File**: `DocumentService.validate_upload` checks non-empty size, maximum size (`10 MB` default), allowed MIME types (`application/pdf`, `image/jpeg`, `image/png`), filename sanitization, and **magic bytes** (`%PDF-`, JPEG `FF D8 FF`, PNG `89 50 4E 47`).
3. **Deduplicate / Reuse**: Computes `sha256`. If `reuse_existing=True` and a matching non-deleted document exists for the citizen, returns the existing `DocumentMetadata` (`reused=True`) without duplicating storage.
4. **OCR Classification & Extraction**: Runs `DocumentIntelligenceAgent` -> `DocumentProcessingPipeline`.
5. **Private Storage**: Generates a unique scoped MinIO key `{citizen_id}/{doc_type}/{YYYY-MM-DD}-{uuid12}.{ext}` and stores bytes in the private `sahayak-docs` bucket with SHA-256 metadata and SSE flag.
6. **Persist Metadata**: Saves `DocumentMetadata` into MongoDB `citizen_documents` with status `needs_confirmation` (if uncertain/missing fields or consistency conflicts) or `uploaded`.

---

## 5. OCR Extraction Workflow

Implemented across [`app/ocr/pipeline.py`](../app/ocr/pipeline.py), [`app/providers/ocr.py`](../app/providers/ocr.py), [`app/ocr/preprocessing/processor.py`](../app/ocr/preprocessing/processor.py), [`app/ocr/extraction/extractor.py`](../app/ocr/extraction/extractor.py), and [`app/ocr/validation/validator.py`](../app/ocr/validation/validator.py):

1. **Preprocessing**: Images are EXIF-transposed, checked for minimum resolution (`400x300`) and blur (Laplacian variance), contrast-enhanced (CLAHE), and denoised before OCR.
2. **Text & Region Extraction**:
   - Digital PDFs: `PaddleOCRProvider` extracts native selectable text blocks and bounding boxes via **PyMuPDF (`fitz`)**.
   - Scanned PDFs: Pages lacking selectable text are rendered at `300 DPI` via PyMuPDF and passed to **PaddleOCR** (when installed/enabled).
   - Images: Processed directly through **PaddleOCR**.
3. **Classification**: Keyword scoring classifies documents across the 9+ supported categories, honoring user hints when consistent.
4. **Structured Field Parsing**: Regex & layout rules extract normalized fields and mask sensitive Aadhaar/bank account digits.
5. **Confidence & Consistency Gate**: Evaluates field-level confidence scores, missing expected fields, and cross-document discrepancies (name, DOB, caste category).

---

## 6. Extracted Fields

Core extracted fields (stored in `extracted_fields` and `confirmed_fields`):
- `full_name`
- `date_of_birth` (normalized `YYYY-MM-DD`)
- `address`
- `certificate_number` (Aadhaar masked to `XXXX-XXXX-<last4>`; passbook account masked to `XXXX<last4>`)
- `annual_income` (numeric INR string)
- `caste_category` (`SC`, `ST`, `OBC`, `EWS`, `General`, etc.)
- `issue_date` (normalized `YYYY-MM-DD`)
- `expiry_date` (normalized `YYYY-MM-DD`, mapped to `valid_until`)

Category-specific fields: `ifsc_code`, `land_area_acres`, `disability_percentage`, `institution_name`, `issuing_authority`.

---

## 7. Confidence Scoring

- **Threshold**: Configurable via `OCR_MIN_CONFIDENCE_THRESHOLD` (default `0.75`).
- **Per-Field Scoring**: Each `DocumentField` matches its extracted snippet against OCR region confidences and applies small deterministic boosts (`+0.02` to `+0.04`) when strict structural patterns (ISO/Indian dates, IFSC format, 12-digit masked Aadhaar, numeric income) match.
- **Unclear & Missing Detection**:
  - Any field with `confidence < 0.75` is marked `needs_review = True` and listed in `unclear_fields`.
  - Required fields per document type missing from OCR output are listed in `missing_fields`.
  - Any quality warning, unclear field, missing field, or cross-document conflict sets `needs_user_confirmation = True` and status `needs_confirmation`.
- **Citizen Confirmation**: `POST /api/v1/documents/{document_id}/confirm` lets the citizen confirm or override uncertain/missing fields, marks `status = confirmed`, clears `needs_user_confirmation`, and re-runs cross-document consistency checks.

---

## 8. Storage Architecture

- **Engine**: MinIO (S3-compatible object storage) via [`MinIOClient`](../app/integrations/minio/client.py), with an automatic in-memory fallback when MinIO is offline in local/unit-test environments.
- **Bucket**: `sahayak-docs` (configured via `MINIO_BUCKET_NAME`, never public).
- **Object Key Format**: `{citizen_id}/{doc_type}/{YYYY-MM-DD}-{unique12}.{ext}` (path segments sanitized to prevent traversal).
- **Integrity & Encryption**: Computes SHA-256 on upload and verifies SHA-256 on download; requests SSE-S3 (`DOCUMENT_SSE_ENABLED=true`) when supported by the MinIO server.
- **Retention**: Tracks `storage.delete_after` (default 7 days via `DOCUMENT_RAW_RETENTION_DAYS`). Raw MinIO presigned URLs are never persisted in MongoDB or written to logs.

---

## 9. Database Schema

Uses existing **MongoDB** infrastructure (`BE_Project_Sahayak_AI_User_Information_DB` / `MONGODB_DB_NAME`) via [`MongoDBManager`](../app/integrations/mongodb.py), aligned with [`docs/database/mongodb/citizen_documents.md`](database/mongodb/citizen_documents.md) and [`docs/database/mongodb/digilocker_consents.md`](database/mongodb/digilocker_consents.md):

### Collection: `citizen_documents`
- Unique index: `{ document_id: 1 }`
- Compound indexes: `{ citizen_id: 1, doc_type: 1, created_at: -1 }`, `{ citizen_id: 1, "storage.sha256": 1 }`
- Key attributes: `document_id`, `citizen_id`, `doc_type`, `source` (`upload` | `digilocker`), `status`, `original_filename`, `storage` (`bucket`, `object_key`, `mime_type`, `size_bytes`, `sha256`, `encrypted`, `delete_after`), `classification_confidence`, `overall_confidence`, `extracted_fields`, `confirmed_fields`, `missing_fields`, `unclear_fields`, `consistency_issues`, `needs_user_confirmation`, `is_authenticity_verified`, `issue_date`, `valid_until`, `digilocker_request_id`, `digilocker_uri`, `created_at`, `updated_at`, `confirmed_at`.

### Collection: `digilocker_consents`
- Unique index: `{ setu_request_id: 1 }`
- Query index: `{ citizen_id: 1, created_at: -1 }`
- Key attributes: `setu_request_id`, `citizen_id`, `mode` (`live_setu` | `mock`), `status` (`initiated` | `completed` | `revoked`), `purpose`, `scopes`, `documents_fetched`, `consent_granted_at`, `consent_revoked_at`, `expires_at`, `created_at`.

---

## 10. API Endpoints

All vault and DigiLocker endpoints live under `/api/v1` and require authentication (`Authorization: Bearer <supabase_jwt>` or `X-Citizen-Id` in non-production dev mode):

> **Frontend Integration Note (`Sahayak-Frontend`)**: Every request to `/api/v1/documents/*` (except `/analyze`) and `/api/v1/digilocker/*` is protected by `Depends(get_current_citizen_id)` and returns `401 Unauthorized` without auth headers. Ensure `Sahayak-Frontend` attaches `Authorization: Bearer <supabase_jwt>` (or `X-Citizen-Id` during local development when `ALLOW_DEV_HEADER_AUTH=true`) when calling DigiLocker or Document Vault endpoints. In `APP_ENV=production`, Supabase JWT `aud="authenticated"` and a non-default `AADHAAR_HMAC_SECRET` are strictly enforced.

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/v1/documents/upload` | Validate, deduplicate/reuse, store in MinIO, classify & extract via OCR |
| `GET` | `/api/v1/documents` | List citizen's documents (filterable by `doc_type` and `status`) |
| `GET` | `/api/v1/documents/confirmed-details` | Aggregate confirmed facts across the citizen's vault |
| `GET` | `/api/v1/documents/{document_id}` | Get document metadata & extracted/confirmed fields |
| `GET` | `/api/v1/documents/{document_id}/download` | Stream original file bytes securely after ownership & SHA-256 check |
| `POST` | `/api/v1/documents/{document_id}/extract` | Run/re-run OCR extraction & cross-document checks |
| `POST` | `/api/v1/documents/{document_id}/confirm` | Confirm or correct extracted fields |
| `GET` | `/api/v1/documents/{document_id}/verify` | Return provenance & authenticity status |
| `DELETE` | `/api/v1/documents/{document_id}` | Authorized deletion from MinIO & MongoDB |
| `POST` | `/api/v1/documents/analyze` | Legacy stateless OCR preview endpoint |
| `POST` | `/api/v1/digilocker/start` | Initiate DigiLocker consent session |
| `GET` | `/api/v1/digilocker/status/{request_id}` | Check consent status (ownership-verified) |
| `GET` | `/api/v1/digilocker/documents/{request_id}` | Discover issued documents in session |
| `GET` | `/api/v1/digilocker/aadhaar/{request_id}` | Fetch Aadhaar into vault (`source="digilocker"`) |
| `POST` | `/api/v1/digilocker/fetch/{request_id}` | Fetch any consented document into vault |
| `POST` | `/api/v1/digilocker/revoke/{request_id}` | Revoke DigiLocker consent |

---

## 11. DigiLocker Integration

### Official DigiLocker Requester Flow & Production Requirements
Production DigiLocker integration (directly via NeGD/MeriPehchaan OAuth 2.0 PKCE or via an authorized aggregator such as Setu / API Setu) requires:
1. **Organizational Onboarding**: Entity registration, security audit/compliance approval, and issuance of `SETU_CLIENT_ID`, `SETU_CLIENT_SECRET`, and `SETU_PRODUCT_INSTANCE_ID` (or DigiLocker Requester `client_id` / `client_secret` and registered redirect URI allowlist).
2. **Explicit Citizen Consent**: Redirecting the citizen to the DigiLocker consent screen with scoped document types (`ADHAR`, `INCER`, `CASTE`, `DOMIC`, etc.) and declared purpose.
3. **Session Binding**: Binding `request_id` ↔ `citizen_id` in Redis (`dl:sess:{request_id}`) with TTL so another citizen cannot query or fetch the session.
4. **Document Discovery & Fetching**: Listing issuer URIs (`discover_documents`) and pulling signed XML/JSON/PDF artifacts (`fetch_document_payload`).
5. **Audit & Revocation**: Recording consent events in `digilocker_consents` and supporting DPDP consent revocation.

### Behavior When Credentials Are Unavailable
When `SetuSettings.is_configured` is `False` (missing or placeholder env vars), `DigiLockerAdapter` runs in **`mode = "mock"`**:
- Returns simulated consent sessions, document lists, and deterministic payloads.
- Explicitly sets `is_authenticity_verified = False` and attaches a `MOCK MODE` notice.
- Never claims real government verification or live UIDAI/DigiLocker authentication.

---

## 12. MCP Tool Interfaces

Defined in [`app/agents/document/tools.py`](../app/agents/document/tools.py) (`DocumentVaultTools` & `MCP_TOOL_DEFINITIONS`), backed directly by `DocumentService` (no unnecessary standalone MCP server is created):
- `upload_document`
- `fetch_document`
- `list_documents`
- `get_document_metadata`
- `extract_document_data`
- `confirm_document_data`
- `verify_document`
- `get_confirmed_citizen_details`

These methods can also be registered directly on Google ADK agents via `BaseAgent.register_tool()`.

---

## 13. Security and Privacy

- **Ownership Enforcement**: Every document and DigiLocker endpoint verifies `record.citizen_id == authenticated_citizen_id` (HTTP `403` on mismatch, `401` when unauthenticated).
- **Magic-Byte Validation**: Rejects disguised files whose content signature does not match PDF, JPEG, or PNG.
- **PII-Safe Logging**: `StructuredLoggerAdapter` in [`app/observability/logging.py`](../app/observability/logging.py) scrubs Aadhaar numbers, PANs, Bearer tokens, API keys, secrets, OTPs, and signed URL parameters (`X-Amz-Signature`, `AWSAccessKeyId`, etc.), and omits `raw_text` from API responses/logs.
- **Aadhaar Masking**: 12-digit Aadhaar numbers are masked (`XXXX-XXXX-<last4>`) before storing in `extracted_fields` or `confirmed_fields`.
- **No Exposed Storage Credentials or URLs**: Original documents are streamed via authenticated backend endpoints (`Cache-Control: no-store`); no MinIO credentials or presigned URLs are stored in MongoDB or returned to unauthorized callers.

---

## 14. Testing

Test suites covering Feature 1:
- `tests/unit/test_document_validation_and_ocr.py`: Upload validation (PDF/JPEG/PNG magic bytes, oversized/empty/disguised rejection), document classification across categories, structured field extraction, field-level confidence scoring, missing/unclear field detection, citizen confirmation, cross-document consistency checks, MinIO storage/retrieval/deletion, and PII log redaction.
- `tests/unit/test_digilocker_adapter.py`: Mock DigiLocker session initiation, ownership isolation, consent status/discovery/fetching, `source="digilocker"` separation, `is_authenticity_verified=False` in mock mode, and consent revocation.
- `tests/unit/test_document_tools.py`: All 8 `DocumentVaultTools` functions and `get_confirmed_citizen_details` aggregation.
- `tests/integration/test_document_vault_api.py`: End-to-end FastAPI `TestClient` tests for upload, reuse, list, metadata, download, extract, confirm, verify, delete, cross-citizen `403` isolation, unauthenticated `401` rejection, and DigiLocker endpoints.

---

## 15. Implemented Features

- Complete `DocumentType` support for all 9 required categories and existing types.
- Magic-byte, MIME, filename, and size validation (`10 MB` cap).
- SHA-256 deduplication and reuse of previously uploaded documents.
- Private MinIO storage integration with citizen-scoped keys, integrity verification, and safe deletion (plus offline in-memory fallback).
- MongoDB `citizen_documents` and `digilocker_consents` persistence (plus offline in-memory fallback).
- PyMuPDF + PaddleOCR provider (`PaddleOCRProvider`), OpenCV/Pillow image preprocessing, keyword classification, structured field extraction, field-level confidence scoring, missing/unclear field flagging, citizen confirmation, and cross-document consistency checks.
- Strict ownership checks (`401`/`403`) and PII-safe logging (`redact_message` / `redact_value`).
- Modular `DigiLockerAdapter` implementing `GovernmentDocumentProvider` with consent persistence and source tracking.
- Full REST endpoints and reusable `DocumentVaultTools` interfaces.

---

## 16. Mocked Features

- **DigiLocker Live Pulls (`mode="mock"`)**: Simulated when `SETU_CLIENT_ID`, `SETU_CLIENT_SECRET`, or `SETU_PRODUCT_INSTANCE_ID` are absent/placeholders; explicitly flagged as unverified mock data.
- **Offline Storage / DB Fallbacks**: `MinIOClient`, `MongoDBManager`, and `DigiLockerAdapter` session tracking automatically fall back to isolated in-memory stores when MinIO, MongoDB, or Redis services are not running locally.
- **PaddleOCR Model Execution**: `PaddleOCRProvider` uses real PyMuPDF text extraction for digital PDFs and invokes PaddleOCR when installed; in lightweight test environments without `paddleocr`/`paddlepaddle` installed, scanned-image OCR degrades gracefully with an explicit warning and can be tested with `MockOCRProvider` or mocked `OCRProvider`.

---

## 17. Future Improvements

1. **Automated TTL Sweeper**: Background worker using `storage.delete_after` to purge expired raw files from MinIO while retaining confirmed structured facts.
2. **Gemini Vision Structured Fallback**: Optional multimodal extraction fallback for severely skewed or handwritten regional-language certificates when PaddleOCR confidence is low.
3. **Antivirus Scanning Hook**: Pre-OCR ClamAV/ICAP scan before processing untrusted uploads.
4. **Live DigiLocker / API Setu Production Cutover**: Configure production Setu/MeriPehchaan credentials, JWKS signature verification for Supabase JWTs, and KMS-backed MinIO SSE.
