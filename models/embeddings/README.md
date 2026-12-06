# Local Offline Embedding Models Drop-In Folder

Paste any HuggingFace / SentenceTransformers embedding model directory inside this folder (for example, `bge-small-en-v1.5/` or `paraphrase-multilingual-MiniLM-L12-v2/`).

## Expected Structure Example
```text
models/embeddings/
└── bge-small-en-v1.5/
    ├── config.json
    ├── modules.json
    ├── model.safetensors   (or pytorch_model.bin)
    └── tokenizer.json
```

## How `SemanticSchemeMatcher` Uses It Automatically
1. On startup/first query, `app/intent/embedding_matcher.py` scans `models/embeddings/` (or reads `LOCAL_EMBEDDING_MODEL_PATH` from `.env`).
2. If a model directory with `config.json` / `modules.json` is present and `sentence-transformers` is installed, it automatically switches `active_backend` to **`local_embedding:<folder_name>`** with L2-normalized offline cosine similarity.
3. If no weights are pasted yet, it seamlessly uses the built-in **`indic_tfidf`** character n-gram + Indic synonym cosine matcher so offline tests and API calls never fail.

> **Git safety (verified via `.gitignore`):** All heavyweight model weights (`*.safetensors`, `*.bin`, `*.onnx`, `*.onnx_data`, `*.pt`, `*.pth`, `*.gguf`, `*.ckpt`, `*.h5`, `*.pb`, `*.tflite`) and everything inside `models/embeddings/*` (except this `README.md`) are explicitly ignored in `.gitignore` so Git pushes stay lightweight and never hit GitHub's 100 MB file limit.
