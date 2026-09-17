# Sahayak AI Engine

AI-Powered Multi-Agent Framework for Public Welfare Scheme Discovery, Document Verification, and Benefit Matching.

---

## 🌟 Overview

`sahayak-ai-engine` is the core AI orchestration layer for **Sahayak**. It uses a **Two-Agent Communication Pipeline** built with Google Gemini API & Google ADK architecture:

1. **`DocumentProfileAgent` (Agent 1)**:
   - Reads citizen profiles and uploaded document metadata from MongoDB (`mongodb://localhost:27017`, DB: `BE_Project_Sahayak_AI_User_Information_DB`).
   - Normalizes and verifies citizen credentials, demographic facts, land holding, income class, and educational status.
   - Communicates verified citizen context to Agent 2.

2. **`SchemeEligibilityAgent` (Agent 2)**:
   - Receives verified context payload from Agent 1.
   - Evaluates central & state schemes (PM-Kisan, Ayushman Bharat, PM Awas Yojana, PM Vishwakarma, Mudra Loans, Sukanya Samriddhi, NSP Student Scholarships, Section 80C/80D Tax Exemptions, MGNREGA, PM Surya Ghar).
   - Computes eligibility match percentages, priority rank (HIGH/MEDIUM/LOW), and produces a concise summary of eligible benefits.

---

## 🗄️ MongoDB Configuration

- **Host & Port**: `mongodb://localhost:27017`
- **Database Name**: `BE_Project_Sahayak_AI_User_Information_DB`
- **Collection Name**: `user_profiles`

### Seed Profiles (3 Test Profiles Pre-Loaded):
1. **`user_male_farmer`**: Ramesh Kumar (42M, Farmer in UP, 2 Acres Land, ₹1.5L Income, OBC). Eligible for: PM-Kisan, Ayushman Bharat, PM Awas.
2. **`user_female_artisan`**: Sunita Sharma (35F, Weaver/Artisan in Rajasthan, ₹2.2L Income, EWS). Eligible for: PM Vishwakarma, Ayushman Bharat, PM Awas, Mudra Loans.
3. **`user_teenage_student`**: Aarav Patel (19M, B.Tech Engineering Student in Gujarat, ₹1.8L Income, SC). Eligible for: NSP Post-Matric Scholarship, PM Vidya Lakshmi Education Loan, Ayushman Bharat, PM Awas.

---

## 🚀 Quickstart & Setup

### 1. Create & Activate Virtual Environment
```bash
# In directory: c:\Users\Hp\Desktop\BE Project\citizen-ai-engine
python -m venv .venv

# On Windows PowerShell:
.\.venv\Scripts\Activate.ps1

# On Linux/macOS:
source .venv/bin/activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and add your Google Gemini API Key:
```bash
# Set your Gemini API key in .env
GEMINI_API_KEY=your_gemini_api_key_here
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=BE_Project_Sahayak_AI_User_Information_DB
```

---

## 🧪 Testing the 2-Agent Pipeline

### Option A: Standalone CLI Test Runner (Recommended)
Run the automated test runner script directly from your terminal:
```bash
python scripts/test_agents.py
```
This script will:
- Connect to MongoDB at `localhost:27017`.
- Seed the 3 citizen profiles into `BE_Project_Sahayak_AI_User_Information_DB`.
- Execute Agent 1 -> Agent 2 handoff for all 3 users.
- Output prioritized JSON eligibility summaries.

### Option B: FastAPI Development Server
Start the FastAPI server:
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Then test the endpoints in your browser or via `curl`:
- **Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Seed Database**: `POST /api/v1/sahayak/seed`
- **List Test Users**: `GET /api/v1/sahayak/users`
- **Evaluate User 1 (Farmer)**: `POST /api/v1/sahayak/evaluate/user_male_farmer`
- **Evaluate User 2 (Artisan)**: `POST /api/v1/sahayak/evaluate/user_female_artisan`
- **Evaluate User 3 (Student)**: `POST /api/v1/sahayak/evaluate/user_teenage_student`

---

## 📁 Repository Structure

```
citizen-ai-engine/
├── app/
│   ├── agents/
│   │   └── sahayak_agents.py     # 2-Agent Pipeline (DocumentProfileAgent & SchemeEligibilityAgent)
│   ├── api/v1/endpoints/
│   │   └── sahayak.py            # REST Endpoints for Seed, Users, and Evaluation
│   ├── config/
│   │   └── settings.py           # App & MongoDB Settings
│   ├── integrations/
│   │   └── mongodb.py            # MongoDB Client & 3 Seed User Profiles
│   └── main.py                   # FastAPI Entry Point
├── scripts/
│   └── test_agents.py            # Standalone CLI test runner
├── .env.example                  # Environment template
├── requirements.txt              # Core python dependencies
├── pyproject.toml                # Project configuration
└── README.md                     # Documentation
```
