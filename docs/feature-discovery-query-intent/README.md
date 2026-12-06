# Branch Documentation — `feature/discovery-query-intent`

## 1. What This Branch Does (Simple Overview)

When a citizen opens Sahayak's search bar or assistant and types **anything** in English, Hindi, Marathi, or Hinglish—such as:
- *"Where is my pending scholarship application?"*
- *"What schemes am I eligible for?"*
- *"What documents are needed for PM-Kisan?"*
- *"I don't have a Voter ID. Start with my Voter ID."*

This module **validates safety guardrails**, **identifies the exact intent**, **matches the right government scheme** (using multilingual aliases + pluggable semantic embeddings), **checks the citizen's live MongoDB profile/documents/pending applications**, and returns a **structured handoff payload** telling the Frontend and our teammates' modules (Eligibility Engine, Form Auto-Fill, Document Vault, Application Tracker) what to execute next.

---

## 2. Architecture & Zero-Merge-Conflict File Layout

To ensure zero Git merge conflicts with teammates working on **Document Vault/MCPs**, **Domain Scraping & Form-Filling**, and **Eligibility Scoring**, 100% of this feature lives in isolated files:

```text
app/
├── intent/                              # Isolated Intent & Guardrail Package
│   ├── constants.py                     # IntentType, TargetModule, GuardrailCode, thresholds
│   ├── schemas.py                       # Request/Response & Teammate Handoff Pydantic schemas
│   ├── guardrails.py                    # 5-layer Indian civic guardrail & PII redactor
│   ├── lexicon.py                       # Multilingual trigger words (EN / HI / MR / Hinglish) & aliases
│   ├── embedding_matcher.py             # 3-tier semantic matcher (local pasted model + Indic TF-IDF)
│   ├── mongo_context.py                 # Read-only citizen readiness + isolated `intent_query_logs`
│   ├── intent_agent.py                  # Compact Google GenAI (`google-genai`) structured agent
│   ├── main_orchestrator_agent.py       # Google ADK `MainOrchestratorAgent` (3 standard Indian schemes)
│   └── service.py                       # Master `DiscoveryIntentService` 6-stage pipeline
├── api/v1/endpoints/
│   └── discovery_intent.py              # REST endpoints (`/api/v1/intent/*`)
models/
└── embeddings/README.md                 # Drop-in folder for offline embedding models (`bge-small-en-v1.5`)
scripts/
└── test_15_indian_intent_cases.py       # 15 vivid Indian-market & edge-case PowerShell test runner
tests/
└── intent/                              # 5 step-by-step verification suites (24 Indian test cases)
```

Only 2 lines were added to `app/api/v1/router.py` to mount `/api/v1/intent`.

---

## 3. End-to-End Request Pipeline

```mermaid
flowchart LR
    U["Frontend TypeScript Omnibox"] --> G["Stage 1: 5-Layer Guardrail & PII Scrub"]
    G -- Blocked --> B["Return GUARDRAIL_BLOCKED (0 LLM Cost)"]
    G -- Passed --> M["Stage 2: Lexicon + 3-Tier Embedding Matcher + Session Pronoun Memory"]
    M --> C["Stage 3: MongoDB Citizen Context & Missing-Doc Gap Check"]
    C --> A["Stage 4: Google GenAI Agent + Post-LLM Anti-Hallucination Check"]
    A --> H["Stage 5: Teammate Handoff Payload + MongoDB Audit Log"]
```

---

## 4. Docs Index in This Folder

1. [01-five-step-plan-and-verification.md](01-five-step-plan-and-verification.md) — Step-by-step build breakdown & test matrix.
2. [02-intent-taxonomy-and-trigger-words.md](02-intent-taxonomy-and-trigger-words.md) — Canonical intents, trigger words, and Indian scheme aliases.
3. [03-guardrails-and-pii-safety.md](03-guardrails-and-pii-safety.md) — All 5 guardrail shields & Aadhaar/PAN/OTP redaction rules.
4. [04-embeddings-and-google-genai-agent.md](04-embeddings-and-google-genai-agent.md) — How to paste offline embedding models & configure `GEMINI_API_KEY`.
5. [05-teammate-and-frontend-contracts.md](05-teammate-and-frontend-contracts.md) — Exact JSON & TypeScript contracts for Frontend and Backend teammates.
