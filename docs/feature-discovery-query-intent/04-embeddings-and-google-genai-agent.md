# 4. Pluggable Embeddings & Google GenAI Agent Setup

## A. Dropping In Your Local Embedding Model (`models/embeddings/`)

You do not need to change any Python code when pasting an offline embedding model:

1. Paste your model directory (for example `bge-small-en-v1.5/` containing `config.json`, `modules.json`, `model.safetensors`, `tokenizer.json`) inside:
   ```text
   citizen-ai-engine/models/embeddings/bge-small-en-v1.5/
   ```
   *(Or set `LOCAL_EMBEDDING_MODEL_PATH=D:\path\to\model` in `.env`.)*
2. Make sure `sentence-transformers` is installed in the virtual environment (`pip install sentence-transformers`).
3. `SemanticSchemeMatcher` (`app/intent/embedding_matcher.py`) automatically detects the model folder, encodes MongoDB scheme passages into unit-L2 normalized dense vectors, and switches `embedding_backend` from `"indic_tfidf"` to `"local_embedding:bge-small-en-v1.5"`.
4. **Offline Resilience:** Even before weights are pasted, the built-in `indic_tfidf` character 3/4-gram + Indic synonym cosine matcher handles English, Hindi, Marathi, and misspelled Hinglish (`"votar card"`, `"skolarship"`, `"vishwakrma"`) with `< 2 ms` latency.
5. **Heavyweight Models in `.gitignore`:** All binary/heavyweight model files (`*.safetensors`, `*.bin`, `*.onnx`, `*.onnx_data`, `*.pt`, `*.pth`, `*.gguf`, `*.ckpt`, `*.h5`, `*.pb`, `*.tflite`) and everything inside `models/embeddings/*` (except `README.md`) are explicitly `.gitignore`d so GitHub pushes stay lightweight and never fail the 100 MB limit.

### Recommended Models to Paste (Pick One)
- **Fast English + Hinglish (Recommended if already on disk):** `BAAI/bge-small-en-v1.5` (~130 MB, 384-dim, CPU-fast).
- **Native Multilingual (English + Devanagari Hindi + Marathi):** `intfloat/multilingual-e5-small` (~470 MB, 384-dim) or `paraphrase-multilingual-MiniLM-L12-v2` (~470 MB, 384-dim).
- **Not Needed to Paste:** Cloud LLM (`gemini-3.5-flash-lite` via `GEMINI_API_KEY` in `.env`) and local Ollama (`qwen3:8b`) are already configured externally.

---

## B. Google GenAI (`google-genai`) Intent Orchestration Agent

Implemented in `app/intent/intent_agent.py` (`SahayakIntentAgent`):

- **Environment Variables Used (`.env`):**
  ```env
  GEMINI_API_KEY=your_gemini_api_key
  DEFAULT_MODEL=gemini-2.5-flash
  MONGODB_URI=mongodb://localhost:27017/
  MONGODB_DB_NAME=BE_Project_Sahayak_AI_User_Information_DB
  ```
- **How It Works:**
  - Uses `google.genai.Client` with `temperature=0.1`, `response_mime_type="application/json"`, and `response_schema=LLMIntentDecision`.
  - Receives the citizen's live MongoDB readiness (`verified_documents`, `pending_applications`, `missing_documents_for_target`), session memory (`last_scheme_id`), and compact MongoDB scheme catalog.
  - **Zero-Downtime Fallback:** If `GEMINI_API_KEY` hits quota/network timeout, `DiscoveryIntentService` automatically falls back to `_build_deterministic_message()` (`resolution_engine = "deterministic_fallback"`) so the frontend never receives an HTTP 500 error.
