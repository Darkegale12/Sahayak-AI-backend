# 1. The Problem and the Data We Must Keep

## The problem (simple)
Millions of eligible Indians never receive welfare benefits because:
1. They don't know which schemes fit them.
2. Forms and documents are confusing.
3. Portals ask for OTPs/CAPTCHAs and break midway.
4. Nobody tracks what happened after applying.

**Sahayak's answer:** log in once → we know your details → we suggest the best 2–3 schemes → our agents fill the application → we pause for the human at OTP/CAPTCHA → we track and notify → if automation fails we give a ready-made packet.

## What data does this require? (technical)

| Need | Example | Key property |
| :--- | :--- | :--- |
| Who the citizen is | age 42, farmer, UP, OBC | Nested, changes over time, some facts verified and some not |
| Facts from documents | income ₹1.5L from an income certificate | Different documents have different fields (variable shape) |
| Scheme rules and forms | "land > 0 acres", form with 12 fields | Rules and forms differ per scheme; thousands of schemes |
| Application progress | `REQUIRES_HUMAN_REVIEW` | Strict state changes; must never duplicate or lose a step |
| History/audit | "OTP requested at 00:30" | Append-only, trustworthy |
| Temporary secrets/state | "this OTP-pause token valid 10 min" | Must **auto-expire**, must be fast |
| Files | scanned income certificate PDF | Large, temporary |
| Login identity | "this is user b1f0…" | Security-critical, should not be hand-built |
| Search by meaning | "money for farmers" ⇒ PM-Kisan | Needs embeddings (later phase) |

## Why one database cannot do everything well
Each row of that table has a different best tool. Using one tool for all causes problems:
- Storing files in a database makes it slow and huge.
- Storing temporary tokens in a database needs manual cleanup jobs.
- Building our own login system is risky for security.

So we use **the right store for each job**, but keep the number of stores **as small as possible** (to stay simple, free and deployable).

