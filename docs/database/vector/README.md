# Vector Index (Phase 2)

## Purpose
**Simple:** A smart search that finds text by *meaning*. "Money for farmers" finds PM-Kisan even if those exact words are absent.
**Technical:** Embedding index for scheme circulars (F8 RAG) and optional chat memory (F7). It is derived data and can always be rebuilt from `schemes` and source documents.

## Recommended Choice
**MongoDB Atlas Vector Search** on the existing cluster (one fewer system). If we self-host Mongo locally, use **Qdrant** in Docker for dev. The code accesses it through a small `VectorStore` interface so either works.

## Index: `scheme_chunks`
| Field | Type | Notes |
| :--- | :--- | :--- |
| `chunk_id` | string | `{scheme_id}:{doc_id}:{n}` |
| `scheme_id` | string | Filter |
| `text` | string | 300–800 tokens |
| `embedding` | float[768] | Gemini embedding model |
| `lang` | string | `en`, `hi`, `mr` |
| `source_url` | string | **Required** for citations |
| `effective_date` | date | **Required** |
| `department` | string | |
| `embedding_model` | string | Re-embed when it changes |

## Example
```json
{
  "chunk_id": "pm_kisan:circular_2024:3",
  "scheme_id": "pm_kisan",
  "text": "Eligible farmer families are those owning cultivable land...",
  "lang": "en",
  "source_url": "https://pmkisan.gov.in/...",
  "effective_date": "2024-06-01",
  "department": "Agriculture",
  "embedding_model": "text-embedding-004"
}
```

## Rules
- Answers must carry `source_url`; chunks missing it are not indexed.
- Hard eligibility never relies on vector results. Retrieval only explains or finds candidates.
- Citizen deletion removes any chat-memory vectors keyed by `citizen_id`.
- Build only when the catalog or circular volume justifies it. Until then, rules plus text search are enough.

