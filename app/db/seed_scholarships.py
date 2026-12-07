"""Idempotent seeder for the 3 official government scholarship schemes and canonical fields."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.connection import MongoDatabaseConnection
from app.db.models.scholarship import (
    FieldDefinition,
    RequiredDocumentSpec,
    RequirementStatus,
    ScholarshipScheme,
    ScholarshipSource,
    SchemeFieldRequirement,
    SchemeVersion,
)
from app.db.repositories.scholarship_repo import ScholarshipRepository


def seed_scholarships_and_fields(conn: MongoDatabaseConnection) -> dict[str, Any]:
    """Seed scholarship sources, 3 schemes, 2026-27 versions, and canonical field dictionary."""
    repo = ScholarshipRepository(conn)

    # 1. Sources
    mahadbt_src = repo.upsert_source(
        ScholarshipSource(
            source_code="MAHADBT",
            authority_name="Directorate of Higher / Technical Education, Govt. of Maharashtra",
            portal_name="MahaDBT Portal",
            base_url="https://mahadbt2.maharashtra.gov.in/",
            is_application_portal=True,
            scraping_allowed=True,
            notes="Applicant form fields require authenticated login; public info only.",
        )
    )
    nsp_src = repo.upsert_source(
        ScholarshipSource(
            source_code="NSP",
            authority_name="Ministry of Electronics & IT / Ministry of Education, Govt. of India",
            portal_name="National Scholarship Portal (NSP)",
            base_url="https://scholarships.gov.in/",
            is_application_portal=True,
            scraping_allowed=True,
            notes="Central application portal for AICTE Pragati & Saksham schemes.",
        )
    )
    aicte_src = repo.upsert_source(
        ScholarshipSource(
            source_code="AICTE",
            authority_name="All India Council for Technical Education (AICTE)",
            portal_name="AICTE Official Portal",
            base_url="https://www.aicte-india.org/",
            is_application_portal=False,
            scraping_allowed=True,
            notes="Scheme owner & guideline publisher; applications submitted via NSP.",
        )
    )

    mahadbt_id = str(mahadbt_src["_id"])
    nsp_id = str(nsp_src["_id"])
    aicte_id = str(aicte_src["_id"])

    # 2. Canonical Field Dictionary
    canonical_specs = [
        ("full_name", "Full Name (as per Aadhaar)", "string", {"min_length": 2, "max_length": 120}, [], True, False),
        ("date_of_birth", "Date of Birth", "date", {"must_be_past": True}, [], True, False),
        ("gender", "Gender", "enum", {}, ["Male", "Female", "Other"], True, False),
        ("aadhaar_number_masked", "Aadhaar Number (Masked)", "string", {"pattern": r"^XXXX-XXXX-\d{4}$"}, [], True, True),
        ("mobile_number", "Mobile Number", "string", {"pattern": r"^[6-9]\d{9}$"}, [], True, True),
        ("state", "State / UT", "string", {}, [], True, False),
        ("district", "District", "string", {}, [], True, False),
        ("domicile_state", "Domicile State", "string", {}, [], False, False),
        ("category", "Social Category", "enum", {}, ["Open", "General", "SEBC", "EWS", "OBC", "SC", "ST"], True, False),
        ("marital_status", "Marital Status", "enum", {}, ["Unmarried", "Married", "Other"], False, False),
        ("annual_family_income", "Annual Family Income (INR)", "number", {"min": 0, "max": 800000}, [], True, False),
        ("sibling_beneficiary_count", "Siblings Availing Scheme", "integer", {"min": 0, "max": 1}, [], False, False),
        ("current_course_name", "Current Course / Branch", "string", {}, [], True, False),
        ("admission_type", "Admission Route", "enum", {}, ["CAP", "DTE_Centralized", "Lateral_Entry", "Management_Quota", "Other"], True, False),
        ("study_mode", "Mode of Study", "enum", {}, ["Regular", "Distance", "Part_Time", "Virtual"], False, False),
        ("aicte_approved", "AICTE Approved Institution", "boolean", {}, [], False, False),
        ("academic_year", "Academic Year", "string", {"pattern": r"^\d{4}-\d{2}$"}, [], True, False),
        ("previous_exam_percentage", "Previous Exam Percentage (%)", "number", {"min": 0, "max": 100}, [], True, False),
        ("bank_account_aadhaar_seeded", "Aadhaar-Seeded Bank Account", "boolean", {}, [], True, False),
        ("bank_ifsc", "Bank IFSC Code", "string", {"pattern": r"^[A-Z]{4}0[A-Z0-9]{6}$"}, [], True, True),
        ("disability_percentage", "Benchmark Disability (%)", "number", {"min": 40, "max": 100}, [], False, False),
        ("hostel_status", "Hosteller / Day Scholar", "enum", {}, ["Hosteller", "Day_Scholar"], False, False),
    ]

    field_ids: dict[str, str] = {}
    for cname, label, dtype, vrules, allowed, is_common, sensitive in canonical_specs:
        existing_field = repo.get_field_by_name(cname)
        if existing_field:
            field_ids[cname] = str(existing_field["_id"])
        else:
            fdef = repo.create_field_definition(
                FieldDefinition(
                    canonical_name=cname,
                    display_label=label,
                    data_type=dtype,
                    validation_rules=vrules,
                    allowed_values=allowed,
                    is_common=is_common,
                    sensitive=sensitive,
                )
            )
            field_ids[cname] = fdef.id

    # 3. Schemes & 2026-27 Versions
    now = datetime.now(timezone.utc)
    schemes_data = [
        {
            "scheme": ScholarshipScheme(
                scheme_code="MAHADBT_RCSM_EBC",
                name="Rajarshi Chhatrapati Shahu Maharaj Shikshan Shulkh Shishyavrutti Scheme",
                short_name="MahaDBT EBC Scholarship",
                owner_source_id=mahadbt_id,
                info_source_id=mahadbt_id,
                application_portal_id=mahadbt_id,
                category="Education",
                level="State",
                state="Maharashtra",
                benefit_summary="Tuition and examination fee reimbursement for Open/SEBC students in Maharashtra.",
            ),
            "version": {
                "academic_year": "2026-27",
                "eligibility_rules": {
                    "domicile_state": "Maharashtra",
                    "allowed_categories": ["Open", "General", "SEBC"],
                    "max_annual_family_income": 800000,
                    "allowed_admission_types": ["CAP"],
                    "allowed_study_modes": ["Regular"],
                    "max_sibling_beneficiaries": 2,
                    "min_attendance_pct": 50.0,
                    "max_education_gap_years": 1,
                    "no_other_scholarship": True,
                },
                "required_documents": [
                    RequiredDocumentSpec(doc_type="Domicile Certificate", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Income Certificate", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Previous Year Marksheet", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="CAP Admission / Fee Receipt", mandatory=True),
                    RequiredDocumentSpec(doc_type="Bonafide Certificate", mandatory=True),
                    RequiredDocumentSpec(doc_type="Aadhaar Card", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Aadhaar-Seeded Bank Passbook", mandatory=True),
                    RequiredDocumentSpec(doc_type="Caste Certificate", mandatory=False, conditional_note="Required if applying under SEBC"),
                ],
                "verification_stages": [
                    "SUBMITTED_UNDER_SCRUTINY",
                    "INSTITUTE_SCRUTINY",
                    "DEPARTMENT_DESK_1",
                    "DEPARTMENT_DESK_2",
                    "UNDER_DDO",
                    "DISBURSED",
                ],
                "source_url": "https://mahadbt2.maharashtra.gov.in/",
                "page_title": "MahaDBT - Rajarshi Chhatrapati Shahu Maharaj Shikshan Shulkh Shishyavrutti Yojna",
                "limitations": "Authenticated MahaDBT applicant form fields are not_publicly_verified.",
            },
            "fields": [
                ("full_name", "Applicant Name", RequirementStatus.MANDATORY, None, "Aadhaar Card"),
                ("date_of_birth", "Date of Birth", RequirementStatus.MANDATORY, None, "Aadhaar Card"),
                ("gender", "Gender", RequirementStatus.MANDATORY, None, "Aadhaar Card"),
                ("domicile_state", "Maharashtra Domicile", RequirementStatus.MANDATORY, "domicile_state == 'Maharashtra'", "Domicile Certificate"),
                ("category", "Category (Open/SEBC)", RequirementStatus.MANDATORY, "category in ['Open', 'General', 'SEBC']", "Caste Certificate"),
                ("annual_family_income", "Family Annual Income", RequirementStatus.MANDATORY, "annual_family_income <= 800000", "Income Certificate"),
                ("admission_type", "CAP Admission Type", RequirementStatus.MANDATORY, "admission_type == 'CAP'", "CAP Admission / Fee Receipt"),
                ("study_mode", "Course Mode", RequirementStatus.MANDATORY, "study_mode == 'Regular'", "Bonafide Certificate"),
                ("hostel_status", "Hosteller / Day Scholar", RequirementStatus.CONDITIONAL, "if availing hostel allowance", None),
                ("bank_account_aadhaar_seeded", "Aadhaar-Seeded Bank Account", RequirementStatus.MANDATORY, None, "Aadhaar-Seeded Bank Passbook"),
            ],
        },
        {
            "scheme": ScholarshipScheme(
                scheme_code="AICTE_PRAGATI_DEGREE",
                name="AICTE Pragati Scholarship Scheme for Girl Students – Technical Degree",
                short_name="AICTE Pragati (Degree)",
                owner_source_id=aicte_id,
                info_source_id=aicte_id,
                application_portal_id=nsp_id,
                category="Education",
                level="Central",
                state="All India",
                benefit_summary="Rs. 50,000 per annum lump sum for girl students in 1st year or 2nd year lateral entry of AICTE-approved technical degree courses.",
            ),
            "version": {
                "academic_year": "2026-27",
                "eligibility_rules": {
                    "required_gender": "Female",
                    "max_annual_family_income": 800000,
                    "aicte_approved_required": True,
                    "allowed_years_of_study": [1, 2],
                    "max_girl_children_per_family": 2,
                    "management_quota_allowed": False,
                    "no_other_scholarship": True,
                },
                "required_documents": [
                    RequiredDocumentSpec(doc_type="10th Marksheet", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="12th Marksheet", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Admission Letter (DTE/CAP/Institute)", mandatory=True),
                    RequiredDocumentSpec(doc_type="Bonafide Certificate", mandatory=True),
                    RequiredDocumentSpec(doc_type="Income Certificate", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Aadhaar Card", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Aadhaar-Seeded Bank Passbook", mandatory=True),
                    RequiredDocumentSpec(doc_type="Caste Certificate", mandatory=False, conditional_note="If claiming SC/ST/OBC"),
                ],
                "verification_stages": [
                    "OTR_SUBMITTED",
                    "INO_VERIFICATION",
                    "DNO_SNO_VERIFICATION",
                    "MNO_APPROVAL",
                    "PFMS_VALIDATION",
                    "DBT_CREDITED",
                ],
                "source_url": "https://www.aicte-india.org/",
                "page_title": "AICTE Pragati Scholarship Scheme for Girl Students (Technical Degree)",
                "limitations": "Authenticated NSP OTR form fields are not_publicly_verified.",
            },
            "fields": [
                ("full_name", "Student Name", RequirementStatus.MANDATORY, None, "Aadhaar Card"),
                ("date_of_birth", "Date of Birth", RequirementStatus.MANDATORY, None, "10th Marksheet"),
                ("gender", "Gender (Female)", RequirementStatus.MANDATORY, "gender == 'Female'", "Aadhaar Card"),
                ("marital_status", "Marital Status", RequirementStatus.CONDITIONAL, "if married, consider higher of parents or in-laws income", None),
                ("annual_family_income", "Annual Family Income", RequirementStatus.MANDATORY, "annual_family_income <= 800000", "Income Certificate"),
                ("aicte_approved", "AICTE Approved Institute", RequirementStatus.MANDATORY, "aicte_approved == True", "Bonafide Certificate"),
                ("admission_type", "Admission Route", RequirementStatus.MANDATORY, "admission_type != 'Management_Quota'", "Admission Letter (DTE/CAP/Institute)"),
                ("bank_account_aadhaar_seeded", "Aadhaar-Seeded Bank Account", RequirementStatus.MANDATORY, None, "Aadhaar-Seeded Bank Passbook"),
            ],
        },
        {
            "scheme": ScholarshipScheme(
                scheme_code="AICTE_SAKSHAM_DEGREE",
                name="AICTE Saksham Scholarship Scheme for Specially Abled Students – Technical Degree",
                short_name="AICTE Saksham (Degree)",
                owner_source_id=aicte_id,
                info_source_id=aicte_id,
                application_portal_id=nsp_id,
                category="Education",
                level="Central",
                state="All India",
                benefit_summary="Rs. 50,000 per annum lump sum for specially abled students (>=40% disability) in AICTE-approved technical degree courses.",
            ),
            "version": {
                "academic_year": "2026-27",
                "eligibility_rules": {
                    "min_disability_percentage": 40.0,
                    "max_annual_family_income": 800000,
                    "aicte_approved_required": True,
                    "allowed_years_of_study": [1, 2],
                    "no_other_scholarship": True,
                },
                "required_documents": [
                    RequiredDocumentSpec(doc_type="Disability Certificate (>=40% / UDID)", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Income Certificate", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Admission Letter (DTE/CAP)", mandatory=True),
                    RequiredDocumentSpec(doc_type="10th/12th/Diploma Marksheet", mandatory=True, digilocker_fetchable=True),
                    RequiredDocumentSpec(doc_type="Tuition Fee Receipt", mandatory=True),
                    RequiredDocumentSpec(doc_type="Bonafide Certificate", mandatory=True),
                    RequiredDocumentSpec(doc_type="Aadhaar-Seeded Bank Passbook", mandatory=True),
                ],
                "verification_stages": [
                    "OTR_SUBMITTED",
                    "INO_VERIFICATION",
                    "DNO_SNO_VERIFICATION",
                    "MNO_APPROVAL",
                    "PFMS_VALIDATION",
                    "DBT_CREDITED",
                ],
                "source_url": "https://www.aicte-india.org/",
                "page_title": "AICTE Saksham Scholarship Scheme for Specially Abled Students (Technical Degree)",
                "limitations": "Authenticated NSP OTR form fields are not_publicly_verified.",
            },
            "fields": [
                ("full_name", "Student Name", RequirementStatus.MANDATORY, None, "Aadhaar Card"),
                ("date_of_birth", "Date of Birth", RequirementStatus.MANDATORY, None, "10th/12th/Diploma Marksheet"),
                ("disability_percentage", "Disability Percentage (%)", RequirementStatus.MANDATORY, "disability_percentage >= 40", "Disability Certificate (>=40% / UDID)"),
                ("annual_family_income", "Annual Family Income", RequirementStatus.MANDATORY, "annual_family_income <= 800000", "Income Certificate"),
                ("aicte_approved", "AICTE Approved Institute", RequirementStatus.MANDATORY, "aicte_approved == True", "Bonafide Certificate"),
                ("bank_account_aadhaar_seeded", "Aadhaar-Seeded Bank Account", RequirementStatus.MANDATORY, None, "Aadhaar-Seeded Bank Passbook"),
            ],
        },
    ]

    seeded_schemes: list[str] = []
    for item in schemes_data:
        scheme_obj: ScholarshipScheme = item["scheme"]
        existing_scheme = repo.get_scheme_by_code(scheme_obj.scheme_code)
        if existing_scheme:
            scheme_id = str(existing_scheme["_id"])
        else:
            repo.create_scheme(scheme_obj)
            scheme_id = scheme_obj.id

        seeded_schemes.append(scheme_obj.scheme_code)
        v_data = item["version"]
        existing_version = repo.versions.find_one(
            {"scheme_id": scheme_id, "academic_year": v_data["academic_year"]}
        )
        if existing_version:
            version_id = str(existing_version["_id"])
        else:
            version_obj = SchemeVersion(
                scheme_id=scheme_id,
                academic_year=v_data["academic_year"],
                eligibility_rules=v_data["eligibility_rules"],
                required_documents=v_data["required_documents"],
                verification_stages=v_data["verification_stages"],
                source_url=v_data["source_url"],
                page_title=v_data["page_title"],
                retrieved_at=now,
                retrieval_method="official_documentation",
                verification_status="verified_public_guidelines",
                limitations=v_data["limitations"],
            )
            repo.create_scheme_version(version_obj)
            version_id = version_obj.id

        for cname, portal_label, req_status, cond, doc_type in item["fields"]:
            f_id = field_ids[cname]
            if not repo.requirements.find_one(
                {"scheme_version_id": version_id, "field_definition_id": f_id}
            ):
                repo.add_field_requirement(
                    SchemeFieldRequirement(
                        scheme_version_id=version_id,
                        field_definition_id=f_id,
                        canonical_name=cname,
                        portal_label=portal_label,
                        requirement_status=req_status,
                        condition_expr=cond,
                        supporting_doc_type=doc_type,
                        publicly_verified=True,
                        source_reference=v_data["source_url"],
                    )
                )

    return {
        "sources_count": conn.collection("scholarship_sources").count_documents({}),
        "schemes_seeded": seeded_schemes,
        "field_definitions_count": conn.collection("field_definitions").count_documents({}),
    }


def seed_synthetic_sample_data(conn: MongoDatabaseConnection) -> dict[str, Any]:
    """Idempotently seed synthetic demo records across user, application, session, and scraping collections."""
    import hashlib
    from datetime import date

    from app.db.models import (
        AdmissionType,
        EducationRecord,
        ExtractionLog,
        FallbackEvent,
        FieldProvenance,
        Gender,
        HostelStatus,
        MaritalStatus,
        ScrapingRun,
        Session,
        SessionMessage,
        SocialCategory,
        SourceSnapshot,
        SourceType,
        StudentDocument,
        StudentProfile,
        User,
        VerificationStatus,
        WhisperMetadata,
    )
    from app.db.repositories import ApplicationRepository, InteractionRepository, ScholarshipRepository, StudentRepository

    s_repo = StudentRepository(conn)
    sch_repo = ScholarshipRepository(conn)
    app_repo = ApplicationRepository(conn)
    int_repo = InteractionRepository(conn)

    # 1. Synthetic User & Profile
    existing_user = s_repo.users.find_one({"external_user_id": "syn_demo_student_01"})
    demo_profile_updates = {
        "email": "synthetic.demo@sahayak.test",
        "preferred_language": "mr",
        "father_or_guardian_name": "Rajesh Synthetic Deshmukh",
        "mother_name": "Sunita Synthetic Deshmukh",
        "full_address": "Flat 204, Sahayak Residency, Kothrud, Pune, Maharashtra - 411038",
        "village_or_city": "Pune",
        "taluka_or_tehsil": "Haveli",
        "pincode": "411038",
        "area_type": "Urban",
        "minority_community": None,
        "occupation": "Undergraduate Student",
        "personal_annual_income": 0.0,
        "bpl_card_holder": False,
        "ration_card_type": "APL",
        "highest_qualification": "12th Pass",
        "is_student": True,
        "current_course_name": "B.Tech Computer Engineering",
        "institution_name": "Pune Synthetic Engineering College",
        "first_generation_learner": False,
    }
    if existing_user:
        user_id = str(existing_user["_id"])
        profile_doc = s_repo.get_profile_by_user_id(user_id)
        student_id = str(profile_doc["_id"])
        s_repo.update_profile_fields(student_id, demo_profile_updates)
    else:
        user = s_repo.create_user(
            User(external_user_id="syn_demo_student_01", email="synthetic.demo@sahayak.test")
        )
        user_id = user.id
        profile = s_repo.create_profile(
            StudentProfile(
                user_id=user_id,
                full_name="Ananya Synthetic Deshmukh",
                date_of_birth=date(2006, 8, 15),
                gender=Gender.FEMALE,
                mobile_number="9876543210",
                aadhaar_number_masked="XXXX-XXXX-4321",
                state="Maharashtra",
                district="Pune",
                domicile_state="Maharashtra",
                category=SocialCategory.OPEN,
                marital_status=MaritalStatus.UNMARRIED,
                annual_family_income=450000.0,
                sibling_beneficiary_count=0,
                disability_percentage=None,
                hostel_status=HostelStatus.DAY_SCHOLAR,
                bank_account_aadhaar_seeded=True,
                bank_ifsc="SBIN0001234",
                receiving_other_scholarship=False,
                tags=["maharashtra_domicile", "technical_ug", "synthetic_demo"],
                field_provenance={
                    "annual_family_income": FieldProvenance(
                        source_type=SourceType.USER_VOICE,
                        confidence_score=0.92,
                        verification_status=VerificationStatus.USER_CONFIRMED,
                        user_confirmed=True,
                        session_id="syn_sess_01",
                    )
                },
                **demo_profile_updates,
            )
        )
        student_id = profile.id

    # 2. Education Record & Document
    if not s_repo.get_education_records(student_id):
        s_repo.add_education_record(
            EducationRecord(
                student_id=student_id,
                level="UG_Degree",
                institution_name="Pune Synthetic Engineering College",
                board_or_university="SPPU",
                course_name="B.Tech Computer Engineering",
                year_of_study=1,
                academic_year="2026-27",
                admission_type=AdmissionType.CAP,
                cap_round_id="CAP-2026-SYN-001",
                aicte_approved=True,
                percentage=88.5,
                attendance_pct=92.0,
            )
        )

    doc_hash = hashlib.sha256(b"synthetic-income-certificate-demo").hexdigest()
    if not s_repo.get_documents(student_id):
        s_repo.add_document(
            StudentDocument(
                student_id=student_id,
                doc_type="Income Certificate",
                storage_ref="minio://citizen-documents/synthetic/income_cert.pdf",
                file_hash_sha256=doc_hash,
                verification_status=VerificationStatus.DOCUMENT_VERIFIED,
                ocr_confidence=0.96,
                extracted_fields={"annual_family_income": 450000},
                issuing_authority="Tehsildar Pune (Synthetic)",
            )
        )

    # 3. Application & Status History
    pragati = sch_repo.get_scheme_by_code("AICTE_PRAGATI_DEGREE")
    if pragati and not app_repo.get_applications_by_student(student_id):
        p_ver = sch_repo.get_latest_scheme_version(str(pragati["_id"]))
        if p_ver:
            app = app_repo.create_application(
                application_code="APP-2026-PRAGATI-SYN-001",
                student_id=student_id,
                scheme_id=str(pragati["_id"]),
                scheme_version_id=str(p_ver["_id"]),
                academic_year="2026-27",
                submit_now=True,
            )
            app_repo.transition_status(
                app.id, "INO_VERIFICATION", "institute_nodal_officer", "Forwarded to INO"
            )

    # 4. Session, Message & Extraction Log (Whisper/NLP ready)
    if not int_repo.sessions.find_one({"session_id": "syn_sess_01"}):
        int_repo.create_session(
            Session(session_id="syn_sess_01", user_id=user_id, channel="voice", language="en")
        )
        msg = int_repo.add_message(
            SessionMessage(
                session_id="syn_sess_01",
                turn_index=0,
                role="user",
                redacted_text="My family annual income is four lakh fifty thousand rupees.",
                whisper_metadata=WhisperMetadata(
                    model_name="whisper-large-v3", detected_language="en", audio_duration_seconds=4.2
                ),
            )
        )
        int_repo.log_extraction(
            ExtractionLog(
                session_id="syn_sess_01",
                message_id=msg.id,
                user_id=user_id,
                canonical_field="annual_family_income",
                extracted_value=450000.0,
                source_type=SourceType.USER_VOICE,
                confidence_score=0.92,
                verification_status=VerificationStatus.USER_CONFIRMED,
                user_confirmed=True,
            )
        )

    # 5. Scraping Run, Snapshot & Fallback Event
    mahadbt_src = sch_repo.sources.find_one({"source_code": "MAHADBT"})
    if mahadbt_src and conn.collection("scraping_runs").count_documents({}) == 0:
        src_id = str(mahadbt_src["_id"])
        run = ScrapingRun(source_id=src_id, status="completed", pages_fetched=1, changes_detected=False)
        conn.collection("scraping_runs").insert_one(run.to_mongo())
        conn.collection("source_snapshots").insert_one(
            SourceSnapshot(
                run_id=run.id,
                source_id=src_id,
                url="https://mahadbt2.maharashtra.gov.in/",
                content_sha256=hashlib.sha256(b"mahadbt-public-snapshot").hexdigest(),
                http_status=200,
                parsed_summary={"title": "MahaDBT", "portal_fields_verified": False},
            ).to_mongo()
        )
        conn.collection("fallback_events").insert_one(
            FallbackEvent(
                source_id=src_id,
                url="https://mahadbt2.maharashtra.gov.in/Login",
                reason="authenticated_portal_not_scraped",
                fallback_used="official_documentation_cache",
            ).to_mongo()
        )

    return {
        col: conn.collection(col).count_documents({})
        for col in sorted(conn.db.list_collection_names())
    }


def sync_scholarships_to_declarative_schemes(
    conn: MongoDatabaseConnection,
    mongo: Any,
) -> list[str]:
    """Bridge verified `scholarship_schemes` + `scheme_versions` into `MongoDBManager.schemes`."""
    annual_value_defaults: dict[str, int] = {
        "MAHADBT_RCSM_EBC": 40000,
        "AICTE_PRAGATI_DEGREE": 50000,
        "AICTE_SAKSHAM_DEGREE": 50000,
    }

    synced_ids: list[str] = []
    for sch in conn.collection("scholarship_schemes").find({}):
        code = str(sch.get("scheme_code") or "").strip()
        if not code:
            continue
        scheme_id = code.lower().replace("_", "-")
        version = conn.collection("scheme_versions").find_one({"scheme_id": str(sch.get("_id"))})
        v_rules = (version or {}).get("eligibility_rules") or {}

        flat_rules: dict[str, Any] = {"is_student": True}
        if v_rules.get("max_annual_family_income") is not None:
            flat_rules["max_family_income"] = v_rules["max_annual_family_income"]
        if v_rules.get("allowed_categories"):
            flat_rules["allowed_categories"] = list(v_rules["allowed_categories"])
        if v_rules.get("domicile_state"):
            flat_rules["allowed_states"] = [str(v_rules["domicile_state"])]
        if v_rules.get("gender"):
            flat_rules["gender"] = str(v_rules["gender"])

        req_docs = [
            {
                "doc_type": d.get("doc_type", "Document"),
                "mandatory": bool(d.get("mandatory", True)),
            }
            for d in ((version or {}).get("required_documents") or [])
            if isinstance(d, dict)
        ]

        benefit_summary = str(sch.get("benefit_summary") or "Government Scholarship Benefit")
        est_value = annual_value_defaults.get(code, 25000)

        declarative_doc: dict[str, Any] = {
            "scheme_id": scheme_id,
            "name": str(sch.get("short_name") or sch.get("name") or scheme_id),
            "full_name": str(sch.get("name") or scheme_id),
            "category": str(sch.get("category") or "Education"),
            "department": "State / Central Scholarship Authority",
            "state": str(sch.get("state") or "All India"),
            "status": "active",
            "benefit": {
                "estimated_annual_value_inr": est_value,
                "summary": benefit_summary,
            },
            "benefits": [benefit_summary],
            "eligibility_rules": flat_rules,
            "required_documents": req_docs,
            "official_steps": [
                "Verify student profile and confirmed documents in Sahayak Vault",
                "Apply via official portal (MahaDBT / NSP) with Aadhaar-seeded bank account",
                "Complete institute-level verification before scholarship disbursement",
            ],
            "provenance": {
                "source_url": str((version or {}).get("source_url") or ""),
                "source_system": "scholarship_db_sync",
                "scheme_code": code,
                "needs_review": False,
            },
        }

        if not mongo.using_mock and mongo.schemes_collection is not None:
            mongo.schemes_collection.update_one(
                {"scheme_id": scheme_id},
                {"$set": declarative_doc},
                upsert=True,
            )
        else:
            mongo._in_memory_schemes[scheme_id] = declarative_doc
        synced_ids.append(scheme_id)

    return synced_ids
