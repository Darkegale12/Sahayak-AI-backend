# Document Ingestion & OCR Pipeline

## 1. Dual Ingestion Paths

1. **Primary (Verified)**: **Setu DigiLocker** pulls cryptographically/officially issued Aadhaar and documents directly after citizen consent.
2. **Secondary (Uploaded Docs)**: For documents not yet fetched via DigiLocker (e.g., local income certificate, land record, college bonafide), citizens upload PDF/JPEG/PNG files to temporary Object Storage (MinIO / S3).

## 2. OCR Extraction & Confidence Policy

```
Uploaded File (Object Storage) ──► PDF/Image Preprocessing ──► OCR + Gemini Structured Extraction ──► Confidence Gate
```

- **Low-Confidence Gate (`< 0.75`)**: Any extracted field with confidence below `0.75` sets `needs_user_confirmation = true` and transitions the application to `REQUIRES_USER_ACTION` so the citizen can verify or correct the value before submission.
- **Retention**: Raw uploaded files are deleted from Object Storage after extraction and citizen confirmation (TTL-enforced).
