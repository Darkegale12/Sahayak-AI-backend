"""
Sahayak AI Engine — MongoDB Integration & Repository Layer.

Database: BE_Project_Sahayak_AI_User_Information_DB
URI: mongodb://localhost:27017 (default)

Collections:
- user_profiles: Citizen profiles, demographics, verified documents & facts
- schemes: Declarative scheme catalogs, eligibility rules, and dynamic form schemas (scales to 5,200+)
- applications: Citizen scheme applications, auto-filled fields, verification status, and timeline
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

from app.config import get_settings

logger = logging.getLogger(__name__)


# ── Declarative Schemes Catalog (Scalable to 5,200+) ────────────

DECLARATIVE_SCHEMES: List[Dict[str, Any]] = [
    {
        "scheme_id": "nvsp-voter-id",
        "name": "NVSP Form 6 — New Voter ID Card Registration",
        "short_name": "Voter ID Card",
        "department": "Election Commission of India (ECI)",
        "ministry": "Ministry of Law and Justice",
        "category": "Civic & Identity",
        "level": "Central",
        "state": "All India",
        "benefit_type": "Official Identity & Voting Rights",
        "description": "Form 6 for registration of new voters who have attained 18 years of age. Automatically issues digital e-EPIC and physical Voter ID Card.",
        "benefits": [
            "Official constitutional right to vote in national & state elections",
            "Official Government photo identity card (e-EPIC)",
            "Valid identity and address proof across all public & private services",
        ],
        "eligibility_rules": {
            "min_age": 18,
            "max_age": 120,
            "citizenship": "Indian",
            "must_be_resident": True,
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "10th Board Marksheet (Age Proof)", "mandatory": True, "digilocker_fetchable": True},
        ],
        "form_schema": {
            "title": "Election Commission of India — Form 6",
            "fields": [
                {"name": "applicant_name", "label": "Applicant Full Name", "type": "text", "auto_fill_from": "profile.name", "required": True},
                {"name": "gender", "label": "Gender", "type": "select", "options": ["Male", "Female", "Other"], "auto_fill_from": "profile.gender", "required": True},
                {"name": "date_of_birth", "label": "Date of Birth", "type": "date", "auto_fill_from": "documents.aadhaar.dob", "required": True},
                {"name": "age", "label": "Age (as on qualifying date)", "type": "number", "auto_fill_from": "profile.age", "required": True},
                {"name": "relative_name", "label": "Father's / Guardian's Full Name", "type": "text", "auto_fill_from": "profile.relative_name", "required": True},
                {"name": "relative_relation", "label": "Relationship with Relative", "type": "select", "options": ["Father", "Mother", "Spouse", "Legal Guardian"], "auto_fill_from": "profile.relative_relation", "required": True},
                {"name": "state", "label": "State / UT", "type": "select", "auto_fill_from": "profile.state", "required": True},
                {"name": "district", "label": "District", "type": "select", "auto_fill_from": "profile.district", "required": True},
                {"name": "assembly_constituency", "label": "Assembly / Parliamentary Constituency", "type": "text", "auto_fill_from": "profile.constituency", "required": True},
                {"name": "permanent_address", "label": "Full Residential Address", "type": "textarea", "auto_fill_from": "profile.full_address", "required": True},
                {"name": "aadhaar_number", "label": "Aadhaar Number", "type": "text", "auto_fill_from": "documents.aadhaar.aadhaar_number", "required": True},
                {"name": "mobile_number", "label": "Mobile Number", "type": "tel", "auto_fill_from": "profile.mobile", "required": True},
            ],
        },
    },
    {
        "scheme_id": "nsp-scholarship",
        "name": "National Scholarship Portal — Post-Matric Technical Higher Education",
        "short_name": "NSP Student Scholarship",
        "department": "Ministry of Education / Social Justice",
        "ministry": "Ministry of Education",
        "category": "Education",
        "level": "Central",
        "state": "All India",
        "benefit_type": "Direct Tuition Reimbursement & Stipend",
        "description": "Financial scholarship support for undergraduate, engineering (B.Tech), and diploma students from SC/ST/OBC/EWS families.",
        "benefits": [
            "100% tuition and institutional exam fee waiver",
            "Annual maintenance allowance of up to Rs. 50,000 directly credited to bank account",
            "Book grant and technical device support subsidy",
        ],
        "eligibility_rules": {
            "min_age": 16,
            "max_age": 28,
            "is_student": True,
            "max_family_income": 250000,
            "allowed_categories": ["SC", "ST", "OBC", "EWS"],
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "12th Board Marksheet", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "College Enrollment ID", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Caste Certificate", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Family Income Certificate", "mandatory": True, "digilocker_fetchable": True},
        ],
        "form_schema": {
            "title": "National Scholarship Portal (NSP) Application",
            "fields": [
                {"name": "student_name", "label": "Student Full Name", "type": "text", "auto_fill_from": "profile.name", "required": True},
                {"name": "dob", "label": "Date of Birth", "type": "date", "auto_fill_from": "documents.aadhaar.dob", "required": True},
                {"name": "category", "label": "Social Category", "type": "select", "options": ["SC", "ST", "OBC", "EWS", "General"], "auto_fill_from": "profile.category", "required": True},
                {"name": "caste_certificate_no", "label": "Caste Certificate Registration No.", "type": "text", "auto_fill_from": "documents.caste.cert_no", "required": True},
                {"name": "institution_name", "label": "College / University Name", "type": "text", "auto_fill_from": "documents.college.college", "required": True},
                {"name": "current_course", "label": "Current Course / Degree", "type": "text", "auto_fill_from": "profile.current_course", "required": True},
                {"name": "previous_exam_percentage", "label": "12th Board Marks Percentage (%)", "type": "number", "auto_fill_from": "documents.marksheet.percentage", "required": True},
                {"name": "family_annual_income", "label": "Family Annual Income (INR)", "type": "number", "auto_fill_from": "documents.income.family_annual_income", "required": True},
                {"name": "bank_account_number", "label": "Bank Account Number (Aadhaar Seeded)", "type": "text", "auto_fill_from": "documents.bank.account_number", "required": True},
                {"name": "bank_ifsc", "label": "Bank IFSC Code", "type": "text", "auto_fill_from": "documents.bank.ifsc", "required": True},
            ],
        },
    },
    {
        "scheme_id": "pm-kisan",
        "name": "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)",
        "short_name": "PM-Kisan",
        "department": "Department of Agriculture and Farmers Welfare",
        "ministry": "Ministry of Agriculture",
        "category": "Agriculture",
        "level": "Central",
        "state": "All India",
        "benefit_type": "Direct Benefit Transfer (DBT)",
        "description": "Direct income support of Rs. 6,000 per year in three equal 4-monthly installments of Rs. 2,000 each for small and marginal landholding farmer families.",
        "benefits": [
            "Rs. 6,000 direct bank transfer per year",
            "Zero middleman DBT straight to Aadhaar-linked bank account",
            "Priority coverage for Kisan Credit Card (KCC) loans",
        ],
        "eligibility_rules": {
            "min_age": 18,
            "max_age": 100,
            "land_holding_required": True,
            "max_annual_income": 600000,
            "tax_filer_allowed": False,
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Land Record (7/12 Khasra Khatoni)", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Bank Passbook", "mandatory": True, "digilocker_fetchable": False},
        ],
        "form_schema": {
            "title": "PM-KISAN Beneficiary Enrollment Form",
            "fields": [
                {"name": "farmer_name", "label": "Farmer Full Name", "type": "text", "auto_fill_from": "profile.name", "required": True},
                {"name": "gender", "label": "Gender", "type": "select", "options": ["Male", "Female", "Other"], "auto_fill_from": "profile.gender", "required": True},
                {"name": "state", "label": "State", "type": "select", "auto_fill_from": "profile.state", "required": True},
                {"name": "district", "label": "District", "type": "select", "auto_fill_from": "profile.district", "required": True},
                {"name": "khasra_survey_number", "label": "Land Survey / Khasra No.", "type": "text", "auto_fill_from": "documents.land_record.survey_no", "required": True},
                {"name": "land_area_acres", "label": "Arable Land Holding (Acres)", "type": "number", "auto_fill_from": "profile.land_holding_acres", "required": True},
                {"name": "aadhaar_number", "label": "Aadhaar Number", "type": "text", "auto_fill_from": "documents.aadhaar.aadhaar_number", "required": True},
                {"name": "bank_account_number", "label": "Bank Account Number", "type": "text", "auto_fill_from": "documents.bank.account_number", "required": True},
                {"name": "bank_ifsc", "label": "Bank IFSC Code", "type": "text", "auto_fill_from": "documents.bank.ifsc", "required": True},
            ],
        },
    },
    {
        "scheme_id": "pm-vishwakarma",
        "name": "PM Vishwakarma Yojana",
        "short_name": "PM Vishwakarma",
        "department": "Ministry of Micro, Small & Medium Enterprises",
        "ministry": "Ministry of MSME",
        "category": "Artisan & MSME",
        "level": "Central",
        "state": "All India",
        "benefit_type": "Collateral-Free Credit & Skilling",
        "description": "Comprehensive institutional support for traditional artisans and craftspersons with collateral-free enterprise credit up to Rs. 3 Lakh at 5% interest and Rs. 15,000 tool grant.",
        "benefits": [
            "Collateral-free credit: Tranche 1 up to Rs. 1,00,000, Tranche 2 up to Rs. 2,00,000 at concessional 5% interest",
            "Modern Toolkit incentive of Rs. 15,000 grant",
            "Daily stipend of Rs. 500 during skill upgrade training",
            "Official PM Vishwakarma Certificate and Artisan ID Card",
        ],
        "eligibility_rules": {
            "min_age": 18,
            "max_age": 75,
            "is_artisan": True,
            "has_craft_id": True,
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Artisan Craft ID Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Bank Account Passbook", "mandatory": True, "digilocker_fetchable": False},
        ],
        "form_schema": {
            "title": "PM Vishwakarma Artisan Registration",
            "fields": [
                {"name": "artisan_name", "label": "Artisan Full Name", "type": "text", "auto_fill_from": "profile.name", "required": True},
                {"name": "trade_name", "label": "Traditional Trade / Craft", "type": "select", "options": ["Weaver", "Carpenter", "Blacksmith", "Potter", "Sculptor", "Cobbler", "Mason", "Basket Maker", "Tailor", "Barber"], "auto_fill_from": "documents.craft.trade", "required": True},
                {"name": "artisan_card_number", "label": "Craft / Artisan ID No.", "type": "text", "auto_fill_from": "documents.craft.artisan_id", "required": True},
                {"name": "state", "label": "State", "type": "select", "auto_fill_from": "profile.state", "required": True},
                {"name": "district", "label": "District", "type": "select", "auto_fill_from": "profile.district", "required": True},
                {"name": "aadhaar_number", "label": "Aadhaar Number", "type": "text", "auto_fill_from": "documents.aadhaar.aadhaar_number", "required": True},
                {"name": "bank_account_number", "label": "Bank Account Number", "type": "text", "auto_fill_from": "documents.bank.account_number", "required": True},
                {"name": "bank_ifsc", "label": "Bank IFSC Code", "type": "text", "auto_fill_from": "documents.bank.ifsc", "required": True},
                {"name": "toolkit_grant_opt_in", "label": "Opt-in for Rs. 15,000 Modern Toolkit Grant", "type": "checkbox", "default": True, "required": True},
            ],
        },
    },
]


# ── Sample Seed Profiles ────────────────────────────────────────

SAMPLE_PROFILES: List[Dict[str, Any]] = [
    {
        "user_id": "user_male_farmer",
        "name": "Ramesh Kumar",
        "gender": "Male",
        "age": 42,
        "mobile": "+91 98765 11022",
        "occupation": "Farmer / Agriculture",
        "relative_name": "Shivcharan Kumar",
        "relative_relation": "Father",
        "constituency": "Varanasi Cantonment",
        "full_address": "House No 142, Rampur Village, Post Shivpur, Varanasi, Uttar Pradesh - 221003",
        "location": {
            "state": "Uttar Pradesh",
            "district": "Varanasi",
            "area_type": "Rural",
            "pincode": "221003",
        },
        "financials": {
            "annual_income": 150000,
            "category": "OBC",
            "land_holding_acres": 2.0,
            "tax_filer": False,
            "bpl_card_holder": True,
        },
        "education": {
            "highest_qualification": "10th Pass",
            "is_student": False,
        },
        "documents": [
            {
                "doc_id": "DOC-001",
                "doc_type": "Aadhaar Card",
                "verified": True,
                "extracted_info": {"aadhaar_number": "XXXX-XXXX-8921", "dob": "1984-05-12"},
            },
            {
                "doc_id": "DOC-002",
                "doc_type": "Land Record (7/12 Khasra Khatoni)",
                "verified": True,
                "extracted_info": {"land_area_acres": 2.0, "survey_no": "45/A-Khasra"},
            },
            {
                "doc_id": "DOC-003",
                "doc_type": "Annual Income Certificate",
                "verified": True,
                "extracted_info": {"certified_income": 150000, "issuing_authority": "Tehsildar Varanasi"},
            },
            {
                "doc_id": "DOC-004",
                "doc_type": "Bank Passbook",
                "verified": True,
                "extracted_info": {
                    "account_number": "310482910481",
                    "bank_name": "State Bank of India",
                    "ifsc": "SBIN0001234",
                },
            },
        ],
    },
    {
        "user_id": "user_female_artisan",
        "name": "Sunita Sharma",
        "gender": "Female",
        "age": 35,
        "mobile": "+91 98220 54192",
        "occupation": "Self-Employed Weaver & Artisan",
        "relative_name": "Radheshyam Sharma",
        "relative_relation": "Spouse",
        "constituency": "Jaipur City",
        "full_address": "Plot 18, Sanganer Handloom Cluster, Jaipur, Rajasthan - 302029",
        "location": {
            "state": "Rajasthan",
            "district": "Jaipur",
            "area_type": "Semi-Urban",
            "pincode": "302029",
        },
        "financials": {
            "annual_income": 220000,
            "category": "General (EWS)",
            "land_holding_acres": 0.0,
            "tax_filer": False,
            "bpl_card_holder": False,
            "has_craft_id": True,
        },
        "education": {
            "highest_qualification": "12th Pass",
            "is_student": False,
        },
        "documents": [
            {
                "doc_id": "DOC-101",
                "doc_type": "Aadhaar Card",
                "verified": True,
                "extracted_info": {"aadhaar_number": "XXXX-XXXX-4412", "dob": "1991-11-20"},
            },
            {
                "doc_id": "DOC-102",
                "doc_type": "Income & EWS Certificate",
                "verified": True,
                "extracted_info": {"certified_income": 220000, "category": "EWS"},
            },
            {
                "doc_id": "DOC-103",
                "doc_type": "Artisan Craft ID Card",
                "verified": True,
                "extracted_info": {"artisan_id": "ART-RJ-8831", "trade": "Weaver"},
            },
            {
                "doc_id": "DOC-104",
                "doc_type": "Bank Account Passbook",
                "verified": True,
                "extracted_info": {
                    "account_number": "042901849102",
                    "bank_name": "Bank of Baroda",
                    "ifsc": "BARB0JAIPUR",
                },
            },
        ],
    },
    {
        "user_id": "user_teenage_student",
        "name": "Aarav Patel",
        "gender": "Male",
        "age": 19,
        "mobile": "+91 99041 88312",
        "occupation": "Undergraduate B.Tech Student",
        "relative_name": "Maheshbhai Patel",
        "relative_relation": "Father",
        "constituency": "Ahmedabad North (Vatva)",
        "full_address": "B-402, Shivam Residency, Narol-Vatva Road, Ahmedabad, Gujarat - 382405",
        "location": {
            "state": "Gujarat",
            "district": "Ahmedabad",
            "area_type": "Urban",
            "pincode": "382405",
        },
        "financials": {
            "annual_income": 180000,
            "category": "SC",
            "land_holding_acres": 0.0,
            "tax_filer": False,
            "bpl_card_holder": False,
        },
        "education": {
            "highest_qualification": "12th Board",
            "current_course": "B.Tech Computer Engineering (2nd Year)",
            "is_student": True,
        },
        "documents": [
            {
                "doc_id": "DOC-201",
                "doc_type": "Aadhaar Card",
                "verified": True,
                "extracted_info": {"aadhaar_number": "XXXX-XXXX-7109", "dob": "2007-02-14"},
            },
            {
                "doc_id": "DOC-202",
                "doc_type": "12th Board Marksheet",
                "verified": True,
                "extracted_info": {"percentage": 88.4, "board": "GSEB", "passing_year": 2024},
            },
            {
                "doc_id": "DOC-203",
                "doc_type": "College Enrollment ID",
                "verified": True,
                "extracted_info": {"college": "Gujarat Technological University", "enrollment_no": "240120119022", "year": "2nd Year"},
            },
            {
                "doc_id": "DOC-204",
                "doc_type": "Caste Certificate",
                "verified": True,
                "extracted_info": {"caste_category": "SC", "cert_no": "CAST-GJ-2023-99120"},
            },
            {
                "doc_id": "DOC-205",
                "doc_type": "Family Income Certificate",
                "verified": True,
                "extracted_info": {"family_annual_income": 180000, "cert_no": "INC-GJ-2024-5109"},
            },
            {
                "doc_id": "DOC-206",
                "doc_type": "Bank Passbook",
                "verified": True,
                "extracted_info": {
                    "account_number": "5010049182910",
                    "bank_name": "HDFC Bank",
                    "ifsc": "HDFC0001049",
                },
            },
        ],
    },
]


class MongoDBManager:
    """Manager class for MongoDB database operations."""

    def __init__(self, uri: Optional[str] = None, db_name: Optional[str] = None) -> None:
        settings = get_settings()
        self.uri = uri or settings.mongo.uri
        self.db_name = db_name or settings.mongo.database_name
        self.client: Optional[MongoClient] = None
        self._in_memory_profiles: Dict[str, Dict[str, Any]] = {}
        self._in_memory_schemes: Dict[str, Dict[str, Any]] = {}
        self._in_memory_applications: Dict[str, Dict[str, Any]] = {}
        self.using_mock = False
        self._connect()

    def _connect(self) -> None:
        """Attempt connection to MongoDB; fallback gracefully to in-memory store if offline."""
        try:
            self.client = MongoClient(self.uri, serverSelectionTimeoutMS=2000)
            self.client.admin.command("ping")
            self.db = self.client[self.db_name]
            self.user_collection = self.db["user_profiles"]
            self.schemes_collection = self.db["schemes"]
            self.applications_collection = self.db["applications"]
            logger.info("Connected to MongoDB at %s (DB: %s)", self.uri, self.db_name)
        except (ConnectionFailure, ServerSelectionTimeoutError) as exc:
            logger.warning(
                "MongoDB at %s is not reachable (%s). Falling back to in-memory store for execution.",
                self.uri,
                exc,
            )
            self.using_mock = True

    def seed_database(self) -> Dict[str, Any]:
        """Seed both user profiles and declarative schemes into MongoDB."""
        seeded_users = []
        for profile in SAMPLE_PROFILES:
            uid = profile["user_id"]
            if not self.using_mock and self.user_collection is not None:
                self.user_collection.update_one({"user_id": uid}, {"$set": profile}, upsert=True)
            else:
                self._in_memory_profiles[uid] = profile
            seeded_users.append(uid)

        seeded_schemes = []
        for scheme in DECLARATIVE_SCHEMES:
            sid = scheme["scheme_id"]
            if not self.using_mock and self.schemes_collection is not None:
                self.schemes_collection.update_one({"scheme_id": sid}, {"$set": scheme}, upsert=True)
            else:
                self._in_memory_schemes[sid] = scheme
            seeded_schemes.append(sid)

        return {
            "status": "success",
            "message": f"Successfully seeded {len(seeded_users)} users and {len(seeded_schemes)} schemes into '{self.db_name}'",
            "seeded_user_ids": seeded_users,
            "seeded_scheme_ids": seeded_schemes,
            "mock_mode": self.using_mock,
        }

    # ── User Profile Methods ────────────────────────────────────

    def get_user_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch citizen user profile."""
        if not self.using_mock and self.user_collection is not None:
            profile = self.user_collection.find_one({"user_id": user_id}, {"_id": 0})
            if profile:
                return profile

        if user_id in self._in_memory_profiles:
            return self._in_memory_profiles[user_id]

        for sample in SAMPLE_PROFILES:
            if sample["user_id"] == user_id:
                return sample
        return None

    def get_all_users(self) -> List[Dict[str, Any]]:
        """List all available user profiles."""
        if not self.using_mock and self.user_collection is not None:
            users = list(self.user_collection.find({}, {"_id": 0}))
            if users:
                return users

        if self._in_memory_profiles:
            return list(self._in_memory_profiles.values())

        return SAMPLE_PROFILES

    # ── Schemes Catalog Methods (Scalable to 5,200+) ────────────

    def get_all_schemes(self) -> List[Dict[str, Any]]:
        """Fetch all declarative schemes."""
        if not self.using_mock and self.schemes_collection is not None:
            schemes = list(self.schemes_collection.find({}, {"_id": 0}))
            if schemes:
                return schemes

        if self._in_memory_schemes:
            return list(self._in_memory_schemes.values())

        return DECLARATIVE_SCHEMES

    def get_scheme_by_id(self, scheme_id: str) -> Optional[Dict[str, Any]]:
        """Fetch single scheme by ID."""
        if not self.using_mock and self.schemes_collection is not None:
            scheme = self.schemes_collection.find_one({"scheme_id": scheme_id}, {"_id": 0})
            if scheme:
                return scheme

        if scheme_id in self._in_memory_schemes:
            return self._in_memory_schemes[scheme_id]

        for s in DECLARATIVE_SCHEMES:
            if s["scheme_id"] == scheme_id:
                return s
        return None

    # ── Application Lifecycle Methods ───────────────────────────

    def save_application(self, application_data: Dict[str, Any]) -> Dict[str, Any]:
        """Save a new application submission."""
        app_id = application_data.get("application_id")
        application_data["updated_at"] = datetime.now(timezone.utc).isoformat()

        if not self.using_mock and self.applications_collection is not None:
            self.applications_collection.update_one(
                {"application_id": app_id},
                {"$set": application_data},
                upsert=True,
            )
        else:
            self._in_memory_applications[app_id] = application_data

        return application_data

    def get_user_applications(self, user_id: str) -> List[Dict[str, Any]]:
        """Fetch all applications submitted by a user."""
        if not self.using_mock and self.applications_collection is not None:
            apps = list(self.applications_collection.find({"user_id": user_id}, {"_id": 0}))
            return apps

        return [
            app for app in self._in_memory_applications.values()
            if app.get("user_id") == user_id
        ]

    def get_application_by_id(self, application_id: str) -> Optional[Dict[str, Any]]:
        """Fetch specific application by ID."""
        if not self.using_mock and self.applications_collection is not None:
            return self.applications_collection.find_one({"application_id": application_id}, {"_id": 0})

        return self._in_memory_applications.get(application_id)


# Singleton instance helper
_mongo_manager_instance: Optional[MongoDBManager] = None


def get_mongo_manager() -> MongoDBManager:
    """Return singleton MongoDBManager instance."""
    global _mongo_manager_instance
    if _mongo_manager_instance is None:
        _mongo_manager_instance = MongoDBManager()
    return _mongo_manager_instance
