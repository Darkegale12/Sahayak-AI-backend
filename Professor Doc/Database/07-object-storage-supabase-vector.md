# 7. Object Storage, Supabase Auth, Vector Index

---

## 7.1 Object Storage (MinIO locally / S3-compatible in cloud)

### Simple
A warehouse for files. Documents and PDFs are big; databases are for data, not files.

### What goes in
| Bucket | Content | Kept |
| :--- | :--- | :--- |
| `sahayak-docs` | Uploaded certificates | ~7 days |
| `sahayak-packets` | Fallback PDF packets | 30 days |
| `sahayak-captcha` | CAPTCHA images to show the user | 15 min |

### Technical points
- **Why not store files in MongoDB?** Large binary data bloats the database, slows backups and queries. MongoDB keeps only a **reference** (`bucket` + `key`) and the extracted facts.
- **Key layout:** `{citizen_id}/{doc_type}/{date}-{id}.pdf` → easy to delete a whole citizen by prefix.
- **Private buckets + pre-signed URLs:** a URL valid for a few minutes grants one upload or download; the files are never public.
- **Lifecycle rules:** the storage deletes expired files automatically (retention/privacy).
- **S3 API:** MinIO (local), Cloudflare R2, AWS S3 and Supabase Storage all speak it → we can switch by changing configuration, not code.
- **Validation:** type allowlist, 10 MB limit, magic-byte check.

### Example flow
1. Citizen picks `income.pdf`.
2. Engine gives a pre-signed upload URL (valid 5 min, PDF only, max 10 MB).
3. Browser uploads directly to storage.
4. Engine runs OCR, writes extracted facts to `citizen_documents`, sets `delete_after`.
5. After confirmation + 7 days, file is auto-deleted; facts remain.

---

## 7.2 Supabase — Authentication Only

### Simple
The front desk that checks who you are. We **do not** build our own password system because mistakes there are dangerous.

### Technical
- Frontend logs in via Supabase (Google OAuth) and gets a **JWT**.
- The engine verifies the JWT (signature using Supabase's JWKS public key or the JWT secret, expiry, audience `authenticated`).
- `sub` claim = unique user id = our `citizen_id`.
- The engine **never writes** to Supabase's database; business data is in MongoDB.
- **Roles:** `app_metadata.role` (`citizen` / `admin`) — set only server-side; users can't edit it.

### What is a JWT? (be able to explain)
A signed token `header.payload.signature`. The payload carries claims (user id, expiry). The signature proves Supabase issued it and nobody tampered. The server verifies without calling Supabase each time (fast, stateless).

### Free-tier note
Free projects pause after inactivity; keep alive for demos or upgrade for production.

---

## 7.3 Vector Index (Phase 2 — future)

### Simple
Search by *meaning*. "Money for farmers" finds PM-Kisan even without the same words.

### Technical
- **Embedding:** a model turns text into a list of numbers (e.g., 768) such that similar meanings are close together.
- **Vector search:** find the nearest chunks using cosine similarity.
- **RAG (Retrieval-Augmented Generation):** retrieve relevant official text → give it to the LLM → the answer is **grounded in sources** and cites `source_url`.
- **Why it matters:** reduces hallucination; every answer is traceable to an official document.
- **Choice:** MongoDB Atlas Vector Search (same cluster, one less system) or Qdrant locally.
- **Important rule:** hard eligibility **never** depends on vector search. It only finds and explains candidates.
- **Build-later reasoning:** until the catalog is large, rules + text search are enough. We avoid adding complexity before it is needed.

