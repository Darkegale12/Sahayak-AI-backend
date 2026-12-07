# `education_records` Collection

**Purpose:** Stores 1-to-many academic qualifications and current college enrollments per student (`student_id` -> `student_profiles._id`).

## Fields

| Field | Type | Required | Validation / Notes |
|---|---|---|---|
| `_id` | `ObjectId` | Yes | Primary key |
| `student_id` | `string` (`ObjectId` hex) | Yes | References `student_profiles._id` |
| `level` | `string` | Yes | e.g., `"10th"`, `"12th"`, `"Diploma"`, `"UG_Degree"`, `"PG_Degree"` |
| `institution_name` | `string` | Yes | 2–200 chars |
| `board_or_university` | `string \| null` | No | Max 200 chars |
| `course_name` | `string` | Yes | 2–160 chars |
| `year_of_study` | `int \| null` | No | `1..6` |
| `academic_year` | `string` | Yes | Pattern `^\d{4}-\d{2}$` |
| `admission_type` | `enum \| null` | No | `"CAP" \| "DTE_Centralized" \| "Lateral_Entry" \| "Management_Quota" \| "Other"` |
| `cap_round_id` | `string \| null` | No | Max 64 chars |
| `study_mode` | `enum` | Yes | `"Regular" \| "Distance" \| "Part_Time" \| "Virtual"` |
| `aicte_approved` | `bool \| null` | No | Required `true` for Pragati/Saksham |
| `percentage` | `float \| null` | No | `0.0..100.0` |
| `attendance_pct` | `float \| null` | No | `0.0..100.0` |
| `education_gap_years` | `int` | Yes | `0..20`, default `0` |
| `is_current` | `bool` | Yes | Default `true` |
| `created_at` / `updated_at` | `datetime` | Yes | UTC timestamps |

## Indexes
- Compound index: `(student_id, is_current)`
