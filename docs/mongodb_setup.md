# Sahayak AI — MongoDB Database & Scholarship Setup Guide

## 1. Virtual Environment Setup

From `Sahayak-AI-backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2. Environment Configuration (`.env`)

Copy `.env.example` to `.env` and fill in your local values (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Required MongoDB variables in `.env`:
- `MONGODB_URI`: Local (`mongodb://localhost:27017`) or MongoDB Atlas (`mongodb+srv://...`)
- `MONGODB_DB_NAME`: `BE_Project_Sahayak_AI_User_Information_DB`
- `MONGODB_TLS`: `true` for Atlas/production, `false` for localhost
- `APP_SECRET_KEY` & `JWT_SECRET`: Local random secret strings

## 3. Verify MongoDB Connectivity & Seed Scholarships

```powershell
.\.venv\Scripts\python.exe -c "from app.db.connection import MongoDatabaseConnection; from app.db.seed_scholarships import seed_scholarships_and_fields; conn = MongoDatabaseConnection(); print('Mock mode:', conn.using_mock); print(seed_scholarships_and_fields(conn))"
```

## 4. Start the Backend

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## 5. Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/db/test_database_and_scrapers.py tests/unit/test_config.py tests/unit/test_schemas.py
```
