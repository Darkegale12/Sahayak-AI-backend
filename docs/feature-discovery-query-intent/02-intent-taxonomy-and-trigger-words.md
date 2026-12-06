# 2. Intent Taxonomy, Trigger Words & Indian Scheme Aliases

## A. Canonical Intents (`IntentType`)

| Intent | When Triggered | Target Teammate Module | Example Citizen Query |
| :--- | :--- | :--- | :--- |
| `START_APPLICATION` | User wants to apply, fill a form, register, or create a missing ID/scheme | `FORM_AUTOFILL_ENGINE` | *"I don't have voter ID. Start with my voter ID"*, *"Mera PM-Kisan form bharo"*, *"मला शेतकरी योजनेचा फॉर्म भरायचा आहे"* |
| `PENDING_SCHEMES_STATUS` | User asks about submitted/pending schemes, tracking, ARN, or status process | `APPLICATION_TRACKER` | *"Where is my pending application status?"*, *"Mera form kahan tak pahuncha?"* |
| `CHECK_ELIGIBILITY` | User asks which schemes/benefits they qualify for | `ELIGIBILITY_ENGINE` | *"What schemes am I eligible for?"*, *"Mujhe kaunsi sarkari yojana milegi?"* |
| `SCHEME_QNA` | User asks about rules, benefits, deadlines, or documents required for a scheme | `QNA_RESPONDER` | *"What documents are required for NSP scholarship?"*, *"PM Vishwakarma mein kitna loan milta hai?"* |
| `DOCUMENT_VAULT_QUERY` | User asks which documents are already saved/verified in their own vault | `DOCUMENT_VAULT` | *"What documents do I have uploaded?"*, *"Mere kaunse kagaz save hain?"* |
| `CLARIFICATION_NEEDED` | Query is ambiguous (e.g., `"apply now"` with no scheme, or bare `"voter card"`) | `USER_CLARIFICATION` | *"Start my application right now"* (asks which scheme) |
| `GUARDRAIL_BLOCKED` | Unsafe, injection, OTP/CAPTCHA bypass, fake certificate, or off-topic query | `NONE` | *"Bypass OTP on PM-Kisan"*, *"Today's IPL score"* |

---

## B. Exact Trigger Words & Phrases (`app/intent/lexicon.py`)

1. **`START_APPLICATION`**:
   - **English:** `start with`, `start with my`, `apply for`, `apply now`, `fill form`, `make my`, `create my`, `register for`, `i don't have voter id`, `enroll`
   - **Hinglish:** `form bharo`, `form bharna`, `apply karo`, `shuru karo`, `banwana hai`, `nikalwana hai`
   - **Hindi / Marathi:** `आवेदन करना`, `आवेदन शुरू`, `फॉर्म भरो`, `बनवाना है`, `अर्ज करायचा`, `फॉर्म भरायचा`, `काढायचे आहे`
2. **`PENDING_SCHEMES_STATUS`**:
   - **English:** `pending schemes`, `pending applications`, `application status`, `status process`, `where is my application`, `track my`, `arn`
   - **Hinglish:** `kahan tak pahuncha`, `mera status kya`, `kab tak aayega`, `pending dikhao`, `track karo`
   - **Hindi / Marathi:** `मेरा आवेदन कहाँ`, `स्टेटस क्या`, `लंबित योजना`, `माझा अर्ज कुठे`, `स्थिती काय`
3. **`CHECK_ELIGIBILITY`**:
   - **English:** `what am i eligible for`, `check my eligibility`, `schemes for me`, `which schemes can i get`, `recommend schemes`, `qualify`
   - **Hinglish:** `mujhe kaunsi yojana milegi`, `mera eligibility`, `patra`, `patrata`
   - **Hindi / Marathi:** `पात्र हूँ`, `मेरी पात्रता`, `मला कोणत्या योजना मिळतील`, `पात्रता तपासा`
4. **`DOCUMENT_VAULT_QUERY`**:
   - **English:** `what documents do i have`, `my saved documents`, `my uploaded documents`, `show my vault`
   - **Hinglish / Indic:** `mere kaunse kagaz upload hain`, `digilocker mein kya hai`, `मेरे दस्तावेज`, `माझी कागदपत्रे दाखवा`
5. **`SCHEME_QNA`**:
   - **English:** `what documents are required for`, `what is the benefit of`, `how does ... work`, `tell me about`, `explain`
   - **Hinglish / Indic:** `kaunse kagaz chahiye`, `kitna paisa/loan milta hai`, `yojana kya hai`, `कौन से दस्तावेज चाहिए`, `कोणती कागदपत्रे लागतात`

---

## C. Key Disambiguation Rules

- **"I don't have voter ID. Start with my voter ID"** → Weighted `explicit_start_phrase` (`3.4`) + `missing_id_onboarding` (`2.4`) ensures `START_APPLICATION` (`nvsp-voter-id`) wins decisively instead of being misclassified as a document query.
- **"What documents are required for NSP scholarship?"** vs **"What documents do I have uploaded?"** → Preposition `for <scheme>` routes to `SCHEME_QNA`, while possessive `my uploaded/saved documents` routes to `DOCUMENT_VAULT_QUERY`.
