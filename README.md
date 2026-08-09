# Citizen AI Engine

AI-Powered Multi-Agent Framework for Multimodal Public Welfare Scheme Discovery and Automated Application Orchestration.

## Overview

`citizen-ai-engine` is the core AI orchestration layer of the platform. It provides multimodal public welfare scheme discovery, document intelligence (OCR), eligibility reasoning, application draft preparation, and multi-agent coordination using Google ADK 2.x and Gemini models.

## Responsibility Boundary

- **AI Engine (This Repository)**: Multi-agent orchestration, LLM reasoning, RAG vector retrieval, OCR processing, eligibility reasoning, application draft creation.
- **Core Backend (Java/Spring Boot)**: Authentication, authorization, citizen account management, official database records, and government submission execution.
- **Frontend (Next.js/React)**: Citizen UI, forms, and human verification dialogs.

## Technology Stack

- **Python**: 3.12+
- **Framework**: FastAPI, Uvicorn, Pydantic v2, Pydantic Settings
- **AI / Agentic**: Google Agent Development Kit (google-adk 2.6+), Gemini models (gemini-3.5-flash / gemini-3.1-pro)
- **Vector DB**: Qdrant
- **OCR / NLP**: PaddleOCR, PyMuPDF, pdfplumber, Pillow
- **Databases & Cache**: PostgreSQL (asyncpg), Redis, MinIO

## Local Development Commands

### 1. Install Dependencies
```bash
pip install -e ".[dev]"
```

### 2. Start Local Infrastructure Services (Qdrant, Postgres, Redis, MinIO)
```bash
docker compose -f docker-compose.dev.yml up -d
```

### 3. Run FastAPI Development Server
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Open [http://localhost:8000/docs](http://localhost:8000/docs) for Swagger OpenAPI documentation.

### 4. Run Test Suite
```bash
pytest tests/ -v
```

### 5. Build Docker Image
```bash
docker build -t citizen-ai-engine:latest .
```

## Folder Structure

```
citizen-ai-engine/
├── app/
│   ├── api/             # FastAPI routers & deps
│   ├── agents/          # Google ADK multi-agent implementations
│   ├── config/          # Pydantic Settings
│   ├── integrations/    # Qdrant, Postgres, Redis, MinIO, Core Backend
│   ├── ocr/             # Preprocessing, PaddleOCR extraction, Validation
│   ├── observability/   # Structlog JSON logging, Metrics, Tracing
│   ├── providers/       # Gemini & Mock LLM/Embedding/OCR abstractions
│   ├── rag/             # Metadata schema, Embeddings, Retriever, Ingestion
│   ├── schemas/         # Inter-agent & REST API Pydantic models
│   ├── services/        # Business logic services
│   └── workflows/       # Workflow state machine & engine
├── docs/                # Architecture, Agents, API, RAG, OCR, Security docs
├── tests/               # Unit, Integration, and E2E tests
├── Dockerfile
├── docker-compose.dev.yml
├── pyproject.toml
└── README.md
```
