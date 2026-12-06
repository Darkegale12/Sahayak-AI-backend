# 1. Five-Step Implementation Plan & Verification Matrix

Each step was built modularly and verified with dedicated unit, integration, and Indian-market edge-case tests before moving to the next step.

| Step | Deliverable Files | Core Capability | Test File | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Step 1** | `constants.py`, `schemas.py`, `guardrails.py` | Canonical `IntentType` taxonomy, Pydantic contracts, 5-layer guardrail (prompt/NoSQL injection, OTP/CAPTCHA bypass block, off-topic deflection), and Aadhaar/PAN/OTP redactor | `tests/intent/test_step1_guardrails.py` | ✅ Verified |
| **Step 2** | `lexicon.py`, `embedding_matcher.py`, `models/embeddings/README.md` | English/Hinglish/Hindi/Marathi intent pattern scorer, colloquial scheme aliases, and 3-tier semantic scheme matcher (auto-discovers pasted local embeddings + offline Indic n-gram cosine fallback) | `tests/intent/test_step2_embeddings_and_matching.py` | ✅ Verified |
| **Step 3** | `mongo_context.py` | Zero-conflict MongoDB citizen readiness resolver (`user_profiles`, `schemes`, `applications`), mandatory-doc gap detector, guest zero-data fallback, `intent_sessions` pronoun memory, and `intent_query_logs` | `tests/intent/test_step3_mongo_context.py` | ✅ Verified |
| **Step 4** | `intent_agent.py`, `service.py` | Compact Google `genai` SDK structured agent (`temperature=0.1`, JSON schema), post-LLM anti-hallucination firewall, deterministic offline fallback, and teammate handoff builder | `tests/intent/test_step4_intent_orchestrator.py` | ✅ Verified |
| **Step 5** | `discovery_intent.py`, `router.py`, branch docs | FastAPI `/api/v1/intent/resolve`, `/history/{uid}`, `/catalog-meta` routes + live MongoDB roundtrip E2E tests + teammate documentation | `tests/intent/test_step5_api_e2e.py` | ✅ Verified |

## Running the Complete Verification Suite

```powershell
cd "c:\Users\Hp\Desktop\BE Project\citizen-ai-engine"
python -m unittest discover -s tests\intent -p "test_step*.py" -v
```

## Running the 15 Vivid Indian-Market Use Cases (with Google ADK `MainOrchestratorAgent`)

```powershell
# In-process (tests local bge-small-en-v1.5 + MongoDB + Google ADK MainOrchestratorAgent)
python scripts/test_15_indian_intent_cases.py

# Or against your live FastAPI server (`uvicorn app.main:app --port 8000`)
python scripts/test_15_indian_intent_cases.py --api-url http://localhost:8000
```
