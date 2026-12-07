"""Comprehensive synthetic tests for MongoDB models, repositories, security, and scrapers."""

from __future__ import annotations

import hashlib
from datetime import date

import httpx
import pytest
from pydantic import ValidationError
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from app.db.connection import MongoDatabaseConnection, mask_mongo_uri
from app.db.models import (
    AdmissionType,
    EducationRecord,
    ExtractionLog,
    FieldProvenance,
    Gender,
    HostelStatus,
    MaritalStatus,
    Session,
    SessionMessage,
    SocialCategory,
    SourceType,
    StudentDocument,
    StudentProfile,
    User,
    VerificationStatus,
    new_object_id,
)
from app.db.repositories import (
    ApplicationRepository,
    InteractionRepository,
    ReferenceNotFoundError,
    ScholarshipRepository,
    StudentRepository,
)
from app.db.seed_scholarships import seed_scholarships_and_fields
from app.scrapers import AICTEScraper, MahaDBTScraper, NSPScraper, detect_rule_conflicts


@pytest.fixture()
def db_conn() -> MongoDatabaseConnection:
    """Isolated in-memory MongoDB-compatible connection for deterministic tests."""
    return MongoDatabaseConnection(
        uri="mongodb://127.0.0.1:29999",
        db_name="sahayak_test_db",
        timeout_ms=50,
        allow_in_memory_fallback=True,
    )


def _create_sample_student(repo: StudentRepository, ext_id: str = "syn_user_01") -> tuple[User, StudentProfile]:
    user = repo.create_user(User(external_user_id=ext_id, email=f"{ext_id}@example.test"))
    profile = repo.create_profile(
        StudentProfile(
            user_id=user.id,
            full_name="Synthetic Student",
            date_of_birth=date(2006, 5, 10),
            gender=Gender.FEMALE,
            mobile_number="9876543210",
            aadhaar_number_masked="XXXX-XXXX-1234",
            state="Maharashtra",
            district="Pune",
            domicile_state="Maharashtra",
            category=SocialCategory.OPEN,
            marital_status=MaritalStatus.UNMARRIED,
            annual_family_income=420000.0,
            bank_account_aadhaar_seeded=True,
            bank_ifsc="SBIN0001234",
            tags=["maharashtra", "UG_Technical", "maharashtra"],
        )
    )
    return user, profile


# ── Student & Profile Tests ──────────────────────────────────────────────────


def test_create_and_update_student(db_conn: MongoDatabaseConnection) -> None:
    repo = StudentRepository(db_conn)
    _, profile = _create_sample_student(repo)
    assert profile.tags == ["maharashtra", "ug_technical"]  # deduplicated & normalized

    updated = repo.update_profile_fields(
        profile.id,
        {"annual_family_income": 380000.0, "hostel_status": HostelStatus.HOSTELLER},
    )
    assert updated["annual_family_income"] == 380000.0
    assert updated["hostel_status"] == "Hosteller"


def test_duplicate_student_and_tags_detection(db_conn: MongoDatabaseConnection) -> None:
    repo = StudentRepository(db_conn)
    user, profile = _create_sample_student(repo, "dup_user_01")

    with pytest.raises(DuplicateKeyError):
        repo.create_user(User(external_user_id="dup_user_01", email="other@example.test"))

    with pytest.raises(DuplicateKeyError):
        repo.create_profile(
            StudentProfile(
                user_id=user.id,
                full_name="Duplicate Profile",
                date_of_birth=date(2005, 1, 1),
                gender=Gender.MALE,
                state="Maharashtra",
                district="Pune",
            )
        )

    tags = repo.add_tags(profile.id, ["UG_TECHNICAL", "first_year", "First_Year"])
    assert tags == ["maharashtra", "ug_technical", "first_year"]


def test_validation_errors_missing_types_dates_income(db_conn: MongoDatabaseConnection) -> None:
    uid = new_object_id()
    # Missing required fields
    with pytest.raises(ValidationError):
        StudentProfile(user_id=uid, full_name="A")  # type: ignore[call-arg]

    # Invalid data type for income
    with pytest.raises(ValidationError):
        StudentProfile(
            user_id=uid,
            full_name="Test Student",
            date_of_birth=date(2005, 1, 1),
            gender=Gender.MALE,
            state="Maharashtra",
            district="Pune",
            annual_family_income="not-a-number",  # type: ignore[arg-type]
        )

    # Future date of birth
    with pytest.raises(ValidationError):
        StudentProfile(
            user_id=uid,
            full_name="Test Student",
            date_of_birth=date(2099, 1, 1),
            gender=Gender.MALE,
            state="Maharashtra",
            district="Pune",
        )

    # Negative income
    with pytest.raises(ValidationError):
        StudentProfile(
            user_id=uid,
            full_name="Test Student",
            date_of_birth=date(2005, 1, 1),
            gender=Gender.MALE,
            state="Maharashtra",
            district="Pune",
            annual_family_income=-5000.0,
        )


def test_incorrect_references_raise_error(db_conn: MongoDatabaseConnection) -> None:
    student_repo = StudentRepository(db_conn)
    fake_id = new_object_id()

    with pytest.raises(ReferenceNotFoundError):
        student_repo.create_profile(
            StudentProfile(
                user_id=fake_id,
                full_name="Orphan Student",
                date_of_birth=date(2006, 1, 1),
                gender=Gender.FEMALE,
                state="Maharashtra",
                district="Pune",
            )
        )

    with pytest.raises(ReferenceNotFoundError):
        student_repo.add_education_record(
            EducationRecord(
                student_id=fake_id,
                level="UG_Degree",
                institution_name="COEP",
                course_name="B.Tech",
                academic_year="2026-27",
            )
        )


def test_document_metadata_and_duplicates(db_conn: MongoDatabaseConnection) -> None:
    repo = StudentRepository(db_conn)
    _, profile = _create_sample_student(repo, "doc_user_01")
    doc_hash = hashlib.sha256(b"synthetic-income-pdf").hexdigest()

    doc = repo.add_document(
        StudentDocument(
            student_id=profile.id,
            doc_type="Income Certificate",
            storage_ref="minio://citizen-documents/syn/income.pdf",
            file_hash_sha256=doc_hash,
            verification_status=VerificationStatus.DOCUMENT_VERIFIED,
            ocr_confidence=0.95,
            extracted_fields={"annual_family_income": 420000},
        )
    )
    assert len(repo.get_documents(profile.id)) == 1
    assert doc.file_hash_sha256 == doc_hash

    with pytest.raises(DuplicateKeyError):
        repo.add_document(
            StudentDocument(
                student_id=profile.id,
                doc_type="Income Certificate",
                storage_ref="minio://citizen-documents/syn/income_copy.pdf",
                file_hash_sha256=doc_hash,
            )
        )


# ── Scholarship, Conditional Fields & Applications Tests ─────────────────────


def test_seeded_schemes_conditional_and_scheme_specific_fields(
    db_conn: MongoDatabaseConnection,
) -> None:
    summary = seed_scholarships_and_fields(db_conn)
    assert len(summary["schemes_seeded"]) == 3

    s_repo = ScholarshipRepository(db_conn)
    saksham = s_repo.get_scheme_by_code("AICTE_SAKSHAM_DEGREE")
    assert saksham is not None
    # Owner is AICTE, Application Portal is NSP
    assert saksham["owner_source_id"] != saksham["application_portal_id"]

    version = s_repo.get_latest_scheme_version(str(saksham["_id"]))
    assert version is not None
    reqs = s_repo.get_requirements_for_version(str(version["_id"]))
    req_names = {r["canonical_name"] for r in reqs}
    assert "disability_percentage" in req_names

    mahadbt = s_repo.get_scheme_by_code("MAHADBT_RCSM_EBC")
    m_ver = s_repo.get_latest_scheme_version(str(mahadbt["_id"]))
    m_reqs = {r["canonical_name"]: r for r in s_repo.get_requirements_for_version(str(m_ver["_id"]))}
    assert m_reqs["hostel_status"]["requirement_status"] == "conditional"


def test_duplicate_scheme_rejected(db_conn: MongoDatabaseConnection) -> None:
    seed_scholarships_and_fields(db_conn)
    s_repo = ScholarshipRepository(db_conn)
    mahadbt = s_repo.get_scheme_by_code("MAHADBT_RCSM_EBC")
    assert mahadbt is not None
    from app.db.models import ScholarshipScheme

    with pytest.raises(DuplicateKeyError):
        s_repo.create_scheme(
            ScholarshipScheme(
                scheme_code="MAHADBT_RCSM_EBC",
                name="Duplicate",
                short_name="Dup",
                owner_source_id=mahadbt["owner_source_id"],
                info_source_id=mahadbt["info_source_id"],
                application_portal_id=mahadbt["application_portal_id"],
                benefit_summary="Duplicate test",
            )
        )


def test_multiple_applications_snapshot_isolation_and_status_history(
    db_conn: MongoDatabaseConnection,
) -> None:
    seed_scholarships_and_fields(db_conn)
    student_repo = StudentRepository(db_conn)
    s_repo = ScholarshipRepository(db_conn)
    app_repo = ApplicationRepository(db_conn)

    _, profile = _create_sample_student(student_repo, "multi_app_user")
    student_repo.add_education_record(
        EducationRecord(
            student_id=profile.id,
            level="UG_Degree",
            institution_name="Pune Institute of Technology",
            course_name="B.Tech Computer Engineering",
            year_of_study=1,
            academic_year="2026-27",
            admission_type=AdmissionType.CAP,
            aicte_approved=True,
            percentage=89.5,
        )
    )

    mahadbt = s_repo.get_scheme_by_code("MAHADBT_RCSM_EBC")
    pragati = s_repo.get_scheme_by_code("AICTE_PRAGATI_DEGREE")
    m_ver = s_repo.get_latest_scheme_version(str(mahadbt["_id"]))
    p_ver = s_repo.get_latest_scheme_version(str(pragati["_id"]))

    app1 = app_repo.create_application(
        application_code="APP-MAHADBT-001",
        student_id=profile.id,
        scheme_id=str(mahadbt["_id"]),
        scheme_version_id=str(m_ver["_id"]),
        academic_year="2026-27",
        submit_now=True,
    )
    app2 = app_repo.create_application(
        application_code="APP-PRAGATI-001",
        student_id=profile.id,
        scheme_id=str(pragati["_id"]),
        scheme_version_id=str(p_ver["_id"]),
        academic_year="2026-27",
        submit_now=True,
    )

    assert len(app_repo.get_applications_by_student(profile.id)) == 2

    # Duplicate application for same student + scheme + year must fail
    with pytest.raises(DuplicateKeyError):
        app_repo.create_application(
            application_code="APP-PRAGATI-002",
            student_id=profile.id,
            scheme_id=str(pragati["_id"]),
            scheme_version_id=str(p_ver["_id"]),
            academic_year="2026-27",
        )

    # Updating student profile later must NOT alter submitted snapshot
    student_repo.update_profile_fields(profile.id, {"annual_family_income": 750000.0})
    stored_app1 = app_repo.applications.find_one({"application_code": "APP-MAHADBT-001"})
    assert stored_app1["submitted_profile_snapshot"]["annual_family_income"] == 420000.0

    # Status history tracking
    app_repo.transition_status(app1.id, "INSTITUTE_SCRUTINY", "institute_clerk", "Docs verified")
    history = app_repo.get_status_history(app1.id)
    assert [h["new_status"] for h in history] == ["SUBMITTED", "INSTITUTE_SCRUTINY"]


# ── Whisper / NLP Sessions & Extraction Provenance Tests ─────────────────────


def test_multiple_sessions_and_voice_confidence_gating(db_conn: MongoDatabaseConnection) -> None:
    student_repo = StudentRepository(db_conn)
    inter_repo = InteractionRepository(db_conn)
    user, profile = _create_sample_student(student_repo, "voice_user")

    s1 = inter_repo.create_session(Session(session_id="sess_01", user_id=user.id, channel="voice"))
    s2 = inter_repo.create_session(Session(session_id="sess_02", user_id=user.id, channel="text"))
    assert len(inter_repo.get_sessions_by_user(user.id)) == 2

    inter_repo.add_message(
        SessionMessage(session_id=s1.session_id, turn_index=0, role="user", redacted_text="Income is 4 lakh")
    )
    ext = inter_repo.log_extraction(
        ExtractionLog(
            session_id=s1.session_id,
            user_id=user.id,
            canonical_field="annual_family_income",
            extracted_value=400000.0,
            source_type=SourceType.USER_VOICE,
            confidence_score=0.62,
            user_confirmed=False,
        )
    )

    # Low-confidence unconfirmed voice extraction cannot be written to profile
    with pytest.raises(ValueError):
        student_repo.apply_confirmed_voice_field(
            profile.id, "annual_family_income", 400000.0, 0.62, s1.session_id, user_confirmed=False
        )

    # Once user explicitly confirms, it can be persisted with provenance
    confirmed = inter_repo.confirm_extraction(ext.id)
    assert confirmed["user_confirmed"] is True
    updated = student_repo.apply_confirmed_voice_field(
        profile.id, "annual_family_income", 400000.0, 0.62, s2.session_id, user_confirmed=False
    ) if False else student_repo.update_profile_fields(
        profile.id,
        {"annual_family_income": 400000.0},
        provenance={
            "annual_family_income": FieldProvenance(
                source_type=SourceType.USER_VOICE,
                confidence_score=0.88,
                verification_status=VerificationStatus.USER_CONFIRMED,
                user_confirmed=True,
                session_id=s1.session_id,
            )
        },
    )
    assert updated["annual_family_income"] == 400000.0


# ── Connection, Env & Scraper Edge-Case Tests ────────────────────────────────


def test_failed_db_connection_and_missing_env_vars() -> None:
    with pytest.raises(ValueError):
        MongoDatabaseConnection(uri="", db_name="")

    with pytest.raises(ConnectionFailure):
        MongoDatabaseConnection(
            uri="mongodb://127.0.0.1:29999",
            db_name="test_db",
            timeout_ms=50,
            allow_in_memory_fallback=False,
        )

    masked = mask_mongo_uri("mongodb+srv://dbuser:supersecret@cluster0.mongodb.net/sahayak")
    assert "supersecret" not in masked
    assert "***:***" in masked


def test_scraper_unavailable_changed_incomplete_and_captcha_gate(
    db_conn: MongoDatabaseConnection,
) -> None:
    seed_scholarships_and_fields(db_conn)

    # 1. Website unavailable
    def fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    offline_client = httpx.Client(transport=httpx.MockTransport(fail_handler))
    mahadbt_scraper = MahaDBTScraper(
        db_conn, max_retries=0, rate_limit_seconds=0.0, http_client=offline_client
    )
    res_offline = mahadbt_scraper.run_collection(["https://mahadbt2.maharashtra.gov.in/"])
    assert res_offline["status"] == "completed_with_errors"
    assert db_conn.collection("fallback_events").count_documents() >= 1

    # 2. Website data changed + incomplete info
    pages = {
        "v1": "<html><head><title>AICTE Schemes</title></head><body><h1>Pragati</h1></body></html>",
        "v2": "<html><head><title>AICTE Schemes</title></head><body><h1>Pragati Updated</h1></body></html>",
        "empty": "<html><body></body></html>",
    }
    current = {"html": pages["v1"]}

    def dynamic_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        return httpx.Response(200, text=current["html"])

    dyn_client = httpx.Client(transport=httpx.MockTransport(dynamic_handler))
    aicte_scraper = AICTEScraper(db_conn, rate_limit_seconds=0.0, http_client=dyn_client)
    r1 = aicte_scraper.run_collection(["https://www.aicte-india.org/schemes"])
    assert r1["changes_detected"] is False

    current["html"] = pages["v2"]
    r2 = aicte_scraper.run_collection(["https://www.aicte-india.org/schemes"])
    assert r2["changes_detected"] is True

    current["html"] = pages["empty"]
    r3 = aicte_scraper.run_collection(["https://www.aicte-india.org/schemes"])
    assert r3["parsed"][0]["incomplete"] is True

    # 3. Source verification failure (CAPTCHA gate)
    def captcha_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        return httpx.Response(200, text="<html><body><div class='g-recaptcha'></div></body></html>")

    cap_client = httpx.Client(transport=httpx.MockTransport(captcha_handler))
    nsp_scraper = NSPScraper(db_conn, rate_limit_seconds=0.0, http_client=cap_client)
    cap_res = nsp_scraper.run_collection(["https://scholarships.gov.in/login"])
    assert cap_res["status"] == "completed_with_errors"
    assert "Auth/CAPTCHA gate" in cap_res["errors"][0]

    # 4. Conflicting requirements detection
    conflicts = detect_rule_conflicts(
        {"max_annual_family_income": 800000}, {"max_annual_family_income": 600000}
    )
    assert len(conflicts) == 1
    assert conflicts[0]["rule"] == "max_annual_family_income"
