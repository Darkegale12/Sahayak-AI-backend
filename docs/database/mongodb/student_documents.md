# `student_documents` Collection

**Purpose:** Stores metadata, SHA-256 deduplication hashes, OCR confidence, and extracted fields for uploaded/fetched documents (`student_id` -> `student_profiles._id`).

## Fields

| Field | Type | Required | Validation / Notes |
|---|---|---|---|
| `_id` | `ObjectId` | Yes | Primary key |
| `student_id` | `string` (`ObjectId` hex) | Yes | References `student_profiles._id` |
| `doc_type` | `string` | Yes | 2–100 chars (e.g., `"Income Certificate"`, `"Domicile Certificate"`) |
| `storage_ref` | `string` | Yes | MinIO/object storage URI |
| `file_hash_sha256` | `string` | Yes | 64-char hex SHA-256 |
| `mime_type` | `string` | Yes | Default `"application/pdf"` |
| `verification_status` | `enum` | Yes | `"unverified" \| "pending_confirmation" \| "user_confirmed" \| "document_verified" \| "rejected"` |
| `ocr_confidence` | `float \| null` | No | `0.0..1.0` |
| `extracted_fields` | `dict` | Yes | Structured key/value pairs extracted via OCR |
| `issuing_authority` | `string \| null` | No | Max 160 chars |
| `valid_until` | `datetime \| null` | No | Expiry timestamp |
| `created_at` / `updated_at` | `datetime` | Yes | UTC timestamps |

## Indexes
- Unique compound index: `(student_id, doc_type, file_hash_sha256)`
