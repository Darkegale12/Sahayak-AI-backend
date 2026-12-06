# Sahayak AI Backend — Core Functionalities & Unique Differentiators

> **Format:** Concise, functionality-first specification (1–2 line technical description + 1–2 line concrete example per feature).

---

## Part 1: 12 Core Functionalities (100% Required)

### 1. Multi-Mode Citizen Identity & Persona Profile Sync
- **Description:** Builds a unified, provenance-tagged citizen profile across multiple entry modes—**DigiLocker KYC**, **Google/Mobile OTP (Supabase JWT)**, **Guest/Zero-Login Instant Mode**, **CSC Kiosk Assist**, and **Archetype Profiles** (*Farmer, Artisan, Student, Senior Citizen, Woman Entrepreneur, Differently-Abled, MSME/Worker*).
- **Example:** Ramesh signs in via DigiLocker (Farmer persona) and instantly gets verified `age`, `gender`, `state`, and `masked Aadhaar (XXXX-4821)` synced into MongoDB without typing a single field.

### 2. Smart Document Vault & Multimodal OCR Extraction
- **Description:** Stores and extracts structured facts from **Aadhaar, PAN, Voter ID, Income Certificate, Caste/EWS Certificate, 7/12 Land Record, Ration Card, Bank Passbook, College Bonafide, and Disability Certificate** using Setu DigiLocker XML/JSON + MinIO presigned uploads + PyMuPDF/OCR + Gemini Vision (`< 0.75` confidence triggers human confirmation; raw files auto-purge on TTL).
- **Example:** Uploading a scanned Tehsildar Income Certificate extracts `annual_income_inr = 150000` (`0.94` confidence) into the vault and flags a blurry `issue_date` (`0.62`) for 1-tap user confirmation.

### 3. Context-Aware Scheme Search & Zero-Data Fallback Engine
- **Description:** Hybrid search engine that matches schemes using existing vault/profile facts first, with a **zero-information fallback**—if a citizen has uploaded no documents yet, it extracts intent from their query, asks only 2–3 targeted questions, or surfaces universal schemes.
- **Example:** A new user with an empty vault types *"need help for rooftop solar"*; the fallback asks only *state + electricity consumer status* and immediately surfaces **PM Surya Ghar Muft Bijli Yojana**.

### 4. Deterministic Eligibility & Top-Benefit Recommendation Engine
- **Description:** Converts vault/profile facts into one ranked recommendation output: a deterministic JSON rule-tree evaluator checks hard legal criteria (`age, income, caste, land, state`), and Gemini ranks the **top 2–3 highest-rupee-value schemes** with plain-language rationale and missing-doc gaps.
- **Example:** From Aarav's Bonafide + SC Caste Certificate, the engine outputs **#1 NSP Post-Matric Scholarship (₹50,000/yr, 97% match)** and flags *Bank Passbook* as the single missing document.

### 5. Agentic Form Auto-Fill & Source-Pinned Review
- **Description:** Maps verified profile and OCR/DigiLocker document fields directly onto a scheme's dynamic `form_schema`, tagging every filled input with its exact source document + confidence score so the citizen simply reviews and edits highlighted gaps before applying.
- **Example:** Clicking *Apply* on PM-Kisan pre-fills 14/15 fields (`Land = 2.0 acres ← 7/12 Extract`, `Name ← DigiLocker`) and highlights only `IFSC Code` for quick user review.

### 6. Human-in-the-Loop (HITL) Gate Controller (OTP / CAPTCHA / Consent)
- **Description:** Pauses live portal automation in `REQUIRES_HUMAN_REVIEW` the instant an **OTP, CAPTCHA, or legal declaration** appears, issues a hashed single-use Redis pause token (10-min TTL), passes the citizen's live input straight to the session without ever storing or bypassing it, and resumes.
- **Example:** Portal sends an OTP to `******9800` → Sahayak pauses and prompts Ramesh → Ramesh enters `482910` → engine submits it in-memory and moves to `SUBMITTED`.

### 7. End-to-End Application Tracking & Guided Fallback Packet Engine
- **Description:** Tracks every application state (`DRAFT → SUBMITTED → UNDER_REVIEW → APPROVED/REJECTED`) via ACID audit events, and if a portal is down or lacks an API, auto-generates a **Pre-Filled Fallback PDF/Copy Packet + official link + ARN receipt upload** so tracking never breaks.
- **Example:** State scholarship portal times out → circuit breaker opens → Sahayak gives Aarav a ready-to-copy pre-filled PDF packet, and once he pastes his manual ARN, live status tracking resumes.

### 8. Real-Time Multi-Channel Notification Engine
- **Description:** Dispatches deduplicated, event-driven alerts (*OTP action needed, submitted, document expiring, status changed, fallback ready*) simultaneously via live **SSE browser stream** (with `seq` reconnect replay), MongoDB inbox, and **SMS/Email/WhatsApp** adapter hooks.
- **Example:** Even on a patchy 4G connection, Sunita gets an instant SSE banner + SMS alert the second her PM Vishwakarma application hits an OTP checkpoint or changes status.

### 9. Fluent Multilingual & Voice-First Assistant (STT → Agent → TTS)
- **Description:** Lets citizens speak or chat naturally in **Hindi, Marathi, English, and regional languages** right from the home screen or inside a form—converting speech to intent, answering questions, filling missing profile slots live, and replying with fluent spoken audio.
- **Example:** Citizen speaks in Marathi, *"मला शेतकरी योजनेचा फॉर्म भरायचा आहे"* → Sahayak replies in spoken Marathi, confirms her 7/12 land record from the vault, and opens the pre-filled PM-Kisan review screen.

### 10. Deadline, Certificate Expiry & Renewal Autopilot
- **Description:** Background scheduler monitors scheme closing dates, document `valid_until` timestamps (e.g., 1-year income certificates), and annual benefit renewals (scholarships, PM-Kisan eKYC), triggering proactive reminders and pre-drafted renewals.
- **Example:** 10 days before Ramesh's Income Certificate expires—or 7 days before NSP scholarship closes—Sahayak alerts him to upload a fresh certificate so his renewal isn't rejected.

### 11. Household & Dependent Family Graph
- **Description:** Links child, spouse, and senior-parent sub-profiles (`dependents`) under one citizen account with guardian/family consent, keeping each member's documents isolated while running eligibility and applications for the whole household.
- **Example:** From one phone, Ramesh applies for **PM-Kisan** for himself, **Sukanya Samriddhi** for his 8-year-old daughter, and **Indira Gandhi Old Age Pension** for his 68-year-old father.

### 12. Grounded Scheme Circular Knowledge Search (RAG)
- **Description:** Vector + keyword search over chunked official government GRs, gazettes, and scheme guideline PDFs that answers tricky rule edge-cases with zero hallucination, always pinning responses to `source_url`, `department`, and `effective_date`.
- **Example:** User asks *"Can a tenant farmer without land title get PM-Kisan?"* → engine retrieves the exact operational guideline clause and cites the official ministry circular link.

---

## Part 2: 8 Mind-Blowing & Unique Differentiators (Standout Features)

### 13. Counterfactual "1-Step Unlock" Benefit Simulator
- **Description:** Calculates "near-miss" schemes where a citizen satisfies 80–90% of rules and ranks which **single missing document or registration** unlocks the biggest rupee payout.
- **Example:** *"You qualify for 4/5 criteria of ₹3,00,000 PM Vishwakarma support — register your Artisan e-Shram card to unlock ₹15,000 toolkit grant + loan."*

### 14. Cross-Scheme Conflict & Legal Stackability Graph
- **Description:** Models mutual-exclusion rules across central and state schemes so citizens never accidentally apply to two incompatible benefits that trigger automatic government disqualification—while maximizing legally stackable combos.
- **Example:** Warns a student that holding **Central Sector Scholarship** disqualifies a duplicate state tuition claim, while confirming **PM Vidya Lakshmi Education Loan** stacks safely with it.

### 15. Portal Rejection Decoder & Auto-Fix / Pivot Engine
- **Description:** Reads cryptic portal rejection codes or remarks (OCR/text), translates the root cause into plain Hindi/English fix steps, and either queues a corrected re-application or auto-pivots to the next-best scheme.
- **Example:** Decodes `REJECTED: DBT_NPCI_INACTIVE` into *"Your bank account isn't Aadhaar-NPCI seeded; visit your branch with this pre-filled NPCI linking form, then tap Re-Verify."*

### 16. Pre-Submission Document Mismatch & Tamper Sanity Checker
- **Description:** Cross-verifies extracted fields *across* a citizen's own documents before applying (e.g., spelling/DOB mismatch between Aadhaar, Caste Certificate, and Bank Passbook)—stopping the #1 real-world cause of welfare rejections upfront.
- **Example:** Flags `"Ramesh Kr."` on Bank Passbook vs. `"Ramesh Kumar"` on Aadhaar before submission, preventing a 3-month DBT payment hold.

### 17. Zero-PII-Leak CSC / Kiosk One-Time Assist Code
- **Description:** Generates a 15-minute, 6-digit delegated session code so a local cyber-cafe/CSC operator or literate neighbor can help fill/review forms without ever seeing masked IDs or receiving the citizen's phone OTP.
- **Example:** An elderly widow gives code `731-904` to a village CSC operator to attach her scanned pension docs; final OTP consent still rings only on her keypad phone.

### 18. Life-Event & Geo-Calamity Proactive Scheme Trigger
- **Description:** Automatically re-evaluates citizens and pre-builds drafts when life milestones occur (turning 18, class 10/12 graduation) or when district-level crop/weather relief notifications match their geo-pinned profile.
- **Example:** On turning 18, Aarav automatically wakes up to a ready-to-submit **NVSP Voter ID** draft; during a Meerut hailstorm advisory, farmers there get **PMFBY Crop Insurance** claim prompts.

### 19. WhatsApp / Low-Bandwidth Voice-Note Micro-Channel
- **Description:** Exposes the same Intent + Vault + Tracking engine over lightweight webhook payloads so rural users on 2G/WhatsApp can forward a photo of a certificate or send a 10-second voice note without opening a heavy web app.
- **Example:** Farmer sends a WhatsApp voice note *"Mera PM-Kisan status kya hai?"* or snaps a photo of his land record → backend updates his vault and replies with spoken audio + status card.

### 20. Official Circular Drift Watcher & DPDP Citizen Privacy Vault
- **Description:** Nightly hash/diff watcher flags when government portals silently change income caps or deadlines (`needs_review`), paired with a 1-click **DPDP Act Privacy Center** (consent ledger, JSON export, cascading data/file erasure).
- **Example:** When a state raises a scholarship income ceiling from ₹2.5L to ₹8L, Sahayak detects the circular update and automatically notifies previously excluded students who now qualify!
