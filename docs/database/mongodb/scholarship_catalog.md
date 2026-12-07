# Scholarship Catalog Collections (`scholarship_sources`, `scholarship_schemes`, `scheme_versions`, `field_definitions`, `scheme_field_requirements`)

## 1. `scholarship_sources`
Separates scheme owners, information sources, and actual application portals (`MAHADBT`, `NSP`, `AICTE`).
- **Fields:** `_id`, `source_code` (unique), `authority_name`, `portal_name`, `base_url`, `is_application_portal`, `scraping_allowed`, `notes`, `created_at`, `updated_at`.

## 2. `scholarship_schemes`
Master scheme record (`MAHADBT_RCSM_EBC`, `AICTE_PRAGATI_DEGREE`, `AICTE_SAKSHAM_DEGREE`).
- **Fields:** `_id`, `scheme_code` (unique), `name`, `short_name`, `owner_source_id`, `info_source_id`, `application_portal_id`, `category`, `level`, `state`, `benefit_summary`, `is_active`, `created_at`, `updated_at`.

## 3. `scheme_versions`
Academic-year-scoped rules, required documents, verification stages, and source verification metadata.
- **Fields:** `_id`, `scheme_id`, `academic_year` (`^\d{4}-\d{2}$`), `eligibility_rules`, `required_documents` (list of `{doc_type, mandatory, conditional_note, digilocker_fetchable}`), `verification_stages`, `source_url`, `page_title`, `retrieved_at`, `retrieval_method`, `verification_status`, `limitations`, `created_at`, `updated_at`.
- **Unique Index:** `(scheme_id, academic_year)`

## 4. `field_definitions`
Common canonical student field dictionary (22+ fields).
- **Fields:** `_id`, `canonical_name` (unique), `display_label`, `data_type`, `validation_rules`, `allowed_values`, `is_common`, `sensitive`, `created_at`, `updated_at`.

## 5. `scheme_field_requirements`
Maps canonical fields to a specific `scheme_version_id`.
- **Fields:** `_id`, `scheme_version_id`, `field_definition_id`, `canonical_name`, `portal_label`, `requirement_status` (`mandatory` | `optional` | `conditional`), `condition_expr`, `supporting_doc_type`, `publicly_verified`, `source_reference`, `created_at`, `updated_at`.
- **Unique Index:** `(scheme_version_id, field_definition_id)`
