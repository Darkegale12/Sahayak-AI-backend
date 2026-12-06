# Sahayak — Database & Data Store Guide

> **Maintenance rule:** every schema or index change **must** update the matching `.md` file in this folder in the same commit. If a store, collection or key pattern is added, also update this index.

## 1. The Big Picture (simple)

Think of the data stores as rooms in a building:

| Room | Store | Holds | Lifetime |
| :--- | :--- | :--- | :--- |
| Filing cabinet | **MongoDB** | Profiles, documents' facts, schemes, applications, history | Long-lived |
| Sticky notes | **Redis** | Pause tokens, sessions, caches, rate limits, queues | Seconds to hours (auto-expire) |
| Warehouse | **Object storage** (MinIO locally / S3-compatible in cloud) | Uploaded files, fallback PDFs | Temporary (TTL) |
| Front desk | **Supabase Auth** | Who is logged in (JWT) | Managed by Supabase |
| Library index | **Vector index** (phase 2) | Searchable meaning of scheme circulars and chat memory | Rebuildable |

## 2. Do We Need PostgreSQL?

**Decision: No standalone PostgreSQL for the MVP.** (Supabase uses Postgres internally for Auth; we do not write to it.)

| Question | Answer |
| :--- | :--- |
| Is our data relational? | Mostly nested documents (forms, extracted facts). Mongo fits. |
| Do we need multi-row ACID transactions? | Application state changes touch one `applications` doc plus an append-only event. Mongo single-document atomicity plus a transaction on a replica set covers it. |
| Would two databases hurt? | Yes: two backups, two migrations, two sets of credentials for a small team. |
| When would we revisit? | If we need heavy cross-table reporting/BI, financial-grade ledgers, or Supabase Row-Level Security for a direct-from-frontend read path. Then add Postgres (Supabase) as a **reporting replica** fed from Mongo, not as a second source of truth. |

> **Technical note:** Mongo transactions require a replica set. Local dev runs a single-node replica set (`--replSet rs0`); Atlas M0 is already a replica set.

## 3. Free-Tier / Local / Deploy Matrix

| Store | Local dev | Free cloud option | Notes |
| :--- | :--- | :--- | :--- |
| MongoDB | Docker `mongo:7` single-node replica set | Atlas M0 (512 MB) | Enough for MVP; plan migration to M10+ for production |
| Redis | Docker `redis:7` | Upstash free tier | Free tiers may limit commands/day; keep keys small |
| Object storage | Docker MinIO | Cloudflare R2 / Supabase Storage free tier | S3 API, so code is portable |
| Auth | Supabase cloud project (free) | same | Free projects pause after inactivity |
| Vector | Atlas Vector Search (same cluster) or Qdrant Docker | Qdrant Cloud free | Phase 2 only |

## 4. Folder Layout

```
docs/database/
├── README.md                 ← you are here
├── mongodb/                  ← one .md per collection (+ README with conventions)
├── redis/                    ← key patterns and TTLs
├── object-storage/           ← buckets, paths, lifecycle
├── supabase/                 ← auth usage, JWT claims
├── vector/                   ← phase 2 index design
└── postgres/                 ← decision record (not used in MVP)
```

## 5. Feature → Store Map

| Feature | Mongo collections | Redis | Files | Vector |
| :--- | :--- | :--- | :--- | :--- |
| F1 Login/Profile | `citizen_profiles`, `digilocker_consents` | `digilocker:session` | — | — |
| F2 Document Vault | `citizen_documents` | — | `sahayak-docs` | — |
| F3 Eligibility | `schemes`, `recommendations` | `elig:cache` | — | — |
| F4 Auto-Fill | `applications` | — | — | — |
| F5 HITL | `hitl_checkpoints` | `hitl:token` | — | — |
| F6 Track/Notify/Fallback | `application_events`, `notifications`, `fallback_packets` | `sse:*` pub/sub | `sahayak-packets` | — |
| F7 Chat | `chat_sessions` | `chat:ctx` | — | chat memory (optional) |
| F8 RAG | `schemes` | — | — | `scheme_chunks` |
| F9/F15 Reminders | `reminders` | job queue | — | — |
| F10 Family | `dependents` | — | — | — |
| F12 Admin / F19 Change detection | `portal_adapters`, `schemes` | — | — | — |
| F18 Cost guard | `application_events.meta` | `llm:budget` | — | — |

