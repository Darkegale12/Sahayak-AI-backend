# 2. Why These Databases (and Why Not Others)

## The decision table

| Store | Role | Analogy | Why chosen |
| :--- | :--- | :--- | :--- |
| **MongoDB** | System of record | Filing cabinet | Flexible document shape, nested data, easy local/free (Atlas M0), already used in the prototype |
| **Redis** | Short-term memory | Sticky notes | Very fast; keys **expire automatically** (TTL); perfect for tokens, caches, rate limits, queues |
| **Object Storage** (MinIO / S3) | File warehouse | Warehouse | Files don't belong in a DB; cheap, lifecycle auto-delete, S3 API is portable |
| **Supabase Auth** | Identity | Front desk / ID check | Secure login (Google OAuth) without us building password handling |
| **Vector index** (Phase 2) | Semantic search | Library index | Find schemes by meaning for the assistant/RAG |
| **PostgreSQL** | *Not used in MVP* | — | Would duplicate MongoDB's role |

## Why MongoDB (technical)
- **Document model** = our natural shape. A scheme's `rules` and `form_schema` are trees; in SQL they would need many joined tables.
- **Schema flexibility** with safety: we still enforce structure using `$jsonSchema` validators, so it is *flexible but not messy*.
- **Indexes we need exist:** unique, partial, sparse, TTL, text, compound, and vector search (Atlas).
- **Transactions** (on a replica set) give atomic "update application + add event".
- **Free and deployable:** local Docker, or Atlas M0 free cluster.

## Why Redis (technical)
- In-memory ⇒ microsecond reads, good for rate limiting and caching.
- **TTL per key** ⇒ a pause token for an OTP step vanishes in 10 minutes without any cleanup code.
- Atomic operations (`SET NX EX`, `INCR`, `GETDEL`) ⇒ safe locks and counters.
- Streams / pub-sub ⇒ job queues and live notifications (SSE).
- **Safety design:** Redis is allowed to lose data. Nothing there is the *only* copy of something important.

## Why not PostgreSQL (the question a teacher will ask)
| Teacher's question | Answer |
| :--- | :--- |
| "Isn't SQL more reliable?" | Reliability comes from design (transactions, idempotency, validation), not only SQL. MongoDB provides multi-document ACID transactions on a replica set. |
| "Do you have relational data?" | Some relationships exist (citizen → applications), but mostly as references. They are not join-heavy reports. |
| "Why not both?" | Two databases = two backups, two migrations, two failure modes, and a risk of the copies disagreeing. Not worth it for the MVP. |
| "When would you add it?" | For SQL reporting dashboards or a financial ledger; then as a **read-only copy** of Mongo, never a second source of truth. |

## Why free-tier / local matters
| Store | Local | Free cloud |
| :--- | :--- | :--- |
| MongoDB | Docker `mongo:7` (replica set) | Atlas M0 |
| Redis | Docker `redis:7` | Upstash free |
| Object storage | Docker MinIO | Cloudflare R2 / Supabase Storage |
| Auth | — | Supabase free |

Everything runs on a laptop for the demo and deploys to free tiers for the cloud. Because of the S3 API and a `VectorStore` interface, providers can be swapped by configuration.

## Single source of truth principle
- **MongoDB** = truth for business data.
- **Redis, vector index, cached fields** = *derived or temporary*; can be rebuilt or lost safely.

