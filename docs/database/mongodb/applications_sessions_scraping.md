# Applications, Sessions & Scraping Collections

## 1. `applications` & `application_status_history`
- **`applications`:** Independent per-application record (`application_code` unique, `user_id`, `student_id`, `scheme_id`, `scheme_version_id`, `academic_year`, `status`, `submitted_profile_snapshot` [immutable copy at submission], embedded `field_values`, embedded `workflow_steps`, `attached_document_ids`, `submitted_at`). Unique index on `(student_id, scheme_id, academic_year)`.
- **`application_status_history`:** Append-only audit log (`application_id`, `previous_status`, `new_status`, `stage_actor`, `remarks`, `changed_at`). Index on `(application_id, changed_at)`.

## 2. `sessions`, `session_messages`, `extraction_logs` (Whisper & NLP Ready)
- **`sessions`:** `session_id` (unique), `user_id`, `channel` (`voice`/`text`), `language`, `active_scheme_id`, `status`, `expires_at` (TTL index).
- **`session_messages`:** `session_id`, `turn_index` (unique per session), `role` (`user`/`assistant`/`system`), `redacted_text`, `whisper_metadata` (`model_name`, `detected_language`, `audio_duration_seconds`, `avg_logprob`).
- **`extraction_logs`:** `session_id`, `message_id`, `user_id`, `canonical_field`, `extracted_value`, `source_type` (`user_voice`, `user_manual`, `document_extraction`, `approved_external_source`, `system_generated`), `confidence_score` (`0..1`), `verification_status`, `user_confirmed`.

## 3. `scraping_runs`, `source_snapshots`, `fallback_events`
- **`scraping_runs`:** `source_id`, `started_at`, `finished_at`, `status`, `pages_fetched`, `changes_detected`, `errors`.
- **`source_snapshots`:** `run_id`, `source_id`, `url`, `content_sha256`, `http_status`, `parsed_summary`, `retrieved_at`.
- **`fallback_events`:** `source_id`, `url`, `reason`, `fallback_used`, `occurred_at`.
