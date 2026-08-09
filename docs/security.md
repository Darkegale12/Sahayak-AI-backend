# Security Architecture & Data Handling

## Core Security Rules
1. **No Frontend Key Exposure**: `GEMINI_API_KEY` is strictly server-side.
2. **Log Redaction**: Structlog processor automatically scrubs Aadhaar, PAN, OTP, and API keys.
3. **No CAPTCHA/OTP Bypass**: The engine explicitly pauses for human verification.
4. **Temporary Document Retention**: Uploaded documents are stored in MinIO temporarily for OCR processing and scrubbed afterwards.
