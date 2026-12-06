# Scheme Catalog & Knowledge Retrieval

## 1. Declarative Scheme Catalog (MongoDB)

Schemes are stored in MongoDB (`schemes` collection) as structured declarative documents containing:
- `scheme_id`, `name`, `ministry_or_state`, `category`, `benefit_summary`
- `eligibility_rules`: Structured criteria (age range, income ceiling, category, occupation, state, student/landholding flags)
- `required_documents`: Canonical document types (`aadhaar`, `income_certificate`, `caste_certificate`, `land_record`, `bonafide_certificate`, etc.)
- `form_schema`: Declarative field definitions for 100% agent auto-fill
- `portal_url`, `source_url`, `effective_date` (provenance metadata)

## 2. Optional Semantic Retrieval (Future Phase)

If the catalog grows beyond structured filtering (e.g., 5,000+ schemes with unstructured government circulars), a vector index (Qdrant or MongoDB Atlas Vector Search) can be layered in front of `SchemeEligibilityAgent` while preserving `source_url` and `effective_date` provenance.
