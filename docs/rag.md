# RAG Architecture & Scheme Vector Retrieval

## Pipeline Topology

`Authoritative Circular PDF` ──► `Cleaning & Chunking` ──► `Gemini Embedding` ──► `Qdrant Vector DB` ──► `Scheme Retriever`

## Source Provenance Rule
Every scheme chunk ingested into Qdrant stores `source_url`, `effective_date`, and `department`. Recommendations always retain source traceability.
