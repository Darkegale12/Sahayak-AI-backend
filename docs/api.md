# REST API Specification

## Key Endpoints

### 1. Natural Language Chat
- **POST** `/api/v1/ai/chat`
- Request: `{"message": "I need solar panel scheme"}`
- Response: `{"session_id": "...", "message": "...", "status": "completed", "data": {...}}`

### 2. Scheme Search & Recommendation
- **POST** `/api/v1/schemes/search`
- Request: `{"query": "rooftop solar scheme"}`

### 3. Document Analysis (OCR)
- **POST** `/api/v1/documents/analyze`
- Request: Multipart file upload

### 4. Eligibility Evaluation
- **POST** `/api/v1/eligibility/evaluate`
- Request: `{"scheme_id": "S1", "citizen_data": {...}}`
