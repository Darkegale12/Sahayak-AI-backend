# `student_profiles` Collection

**Purpose:** Stores one reusable citizen/student profile per user (`user_id` -> `users._id`), separating personal/profile data from individual scholarship applications.

## Fields

| Field | Type | Required | Validation / Notes |
|---|---|---|---|
| `_id` | `ObjectId` | Yes | Primary key |
| `user_id` | `string` (`ObjectId` hex) | Yes | Unique index; references `users._id` |
| `full_name` | `string` | Yes | 2–120 chars |
| `date_of_birth` | `datetime` (BSON Date) | Yes | Must be in the past (`year >= 1950`) |
| `age` | `int \| null` | No | `0..120`; auto-calculated from `date_of_birth` if omitted |
| `gender` | `enum` | Yes | `"Male" \| "Female" \| "Other"` |
| `mobile_number` | `string \| null` | No | Validated 10-digit Indian mobile (`^[6-9]\d{9}$`) |
| `email` | `string \| null` | No | Max 254 chars |
| `preferred_language` | `string` | Yes | Default `"en"` (supports Whisper/multilingual flows) |
| `aadhaar_number_masked` | `string \| null` | No | Must match `^XXXX-XXXX-\d{4}$` |
| `father_or_guardian_name` | `string \| null` | No | Max 120 chars |
| `mother_name` | `string \| null` | No | Max 120 chars |
| `full_address` | `string \| null` | No | Max 400 chars |
| `village_or_city` | `string \| null` | No | Max 100 chars |
| `taluka_or_tehsil` | `string \| null` | No | Max 100 chars |
| `district` | `string` | Yes | 2–80 chars |
| `state` | `string` | Yes | 2–80 chars |
| `pincode` | `string \| null` | No | 6-digit Indian PIN (`^[1-9]\d{5}$`) |
| `area_type` | `string \| null` | No | e.g., `"Urban"`, `"Semi-Urban"`, `"Rural"` |
| `domicile_state` | `string \| null` | No | Max 80 chars |
| `category` | `enum \| null` | No | `"Open" \| "General" \| "SEBC" \| "EWS" \| "OBC" \| "SC" \| "ST"` |
| `minority_community` | `string \| null` | No | Max 64 chars |
| `marital_status` | `enum \| null` | No | `"Unmarried" \| "Married" \| "Other"` |
| `occupation` | `string \| null` | No | Max 120 chars |
| `personal_annual_income` | `float \| null` | No | `>= 0.0` |
| `annual_family_income` | `float \| null` | No | `>= 0.0` |
| `bpl_card_holder` | `bool \| null` | No | Below Poverty Line flag |
| `ration_card_type` | `string \| null` | No | e.g., `"APL"`, `"BPL"`, `"AAY"` |
| `highest_qualification` | `string \| null` | No | Max 100 chars |
| `is_student` | `bool` | Yes | Default `true` |
| `current_course_name` | `string \| null` | No | Max 160 chars |
| `institution_name` | `string \| null` | No | Max 200 chars |
| `first_generation_learner` | `bool \| null` | No | Optional |
| `sibling_beneficiary_count` | `int \| null` | No | `0..10` |
| `disability_percentage` | `float \| null` | No | `0.0..100.0` (Saksham requires `>= 40`) |
| `udid_number` | `string \| null` | No | Max 64 chars |
| `hostel_status` | `enum \| null` | No | `"Hosteller" \| "Day_Scholar"` |
| `bank_account_aadhaar_seeded` | `bool \| null` | No | Required for DBT |
| `bank_ifsc` | `string \| null` | No | `^[A-Z]{4}0[A-Z0-9]{6}$` |
| `receiving_other_scholarship` | `bool \| null` | No | Must be `false` for all 3 target schemes |
| `tags` | `list[string]` | Yes | Normalized & deduplicated |
| `field_provenance` | `dict[str, FieldProvenance]` | Yes | Source type, confidence score, confirmation status, session ID |
| `created_at` | `datetime` | Yes | UTC timestamp |
| `updated_at` | `datetime` | Yes | UTC timestamp |

## Indexes & Validation
- Unique index: `user_id`
- `$jsonSchema` validator enforces required fields, `gender` enum, `annual_family_income >= 0`, `disability_percentage` in `0..100`.
