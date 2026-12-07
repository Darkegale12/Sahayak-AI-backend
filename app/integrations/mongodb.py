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
from pymongo.collection import Collection
from pymongo.database import Database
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
        "benefit": {
            "summary": "Official Digital e-EPIC Voter Identity Card & Voting Rights",
            "estimated_annual_value_inr": 0,
            "type": "civic_identity",
        },
        "source_url": "https://voters.eci.gov.in",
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
        "rules": {
            "all": [
                {"rule_id": "nvsp_age_min", "field": "age", "op": "gte", "value": 18, "label": "Age >= 18 years"},
                {"rule_id": "nvsp_age_max", "field": "age", "op": "lte", "value": 120, "label": "Age <= 120 years"},
                {"rule_id": "nvsp_citizenship", "field": "citizenship", "op": "eq", "value": "Indian", "label": "Indian citizenship"},
                {"rule_id": "nvsp_resident", "field": "must_be_resident", "op": "eq", "value": True, "label": "Indian residential address verified"},
            ]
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
        "benefit": {
            "summary": "Up to Rs. 50,000/year tuition reimbursement and maintenance stipend",
            "estimated_annual_value_inr": 50000,
            "type": "cash_transfer",
        },
        "source_url": "https://scholarships.gov.in",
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
        "rules": {
            "all": [
                {"rule_id": "nsp_age_min", "field": "age", "op": "gte", "value": 16, "label": "Age >= 16 years"},
                {"rule_id": "nsp_age_max", "field": "age", "op": "lte", "value": 28, "label": "Age <= 28 years"},
                {"rule_id": "nsp_student", "field": "is_student", "op": "eq", "value": True, "label": "Enrolled student status"},
                {"rule_id": "nsp_income", "field": "annual_income_inr", "op": "lte", "value": 250000, "label": "Family annual income <= Rs. 2,50,000"},
                {"rule_id": "nsp_category", "field": "category", "op": "in", "value": ["SC", "ST", "OBC", "EWS"], "label": "Social category in SC/ST/OBC/EWS"},
            ]
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "12th Board Marksheet", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "College Enrollment ID", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Caste Certificate", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Family Income Certificate", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Bank Passbook", "mandatory": True, "digilocker_fetchable": False},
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
        "benefit": {
            "summary": "Rs. 6,000 per year in three equal 4-monthly installments",
            "estimated_annual_value_inr": 6000,
            "type": "cash_transfer",
        },
        "source_url": "https://pmkisan.gov.in",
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
        "rules": {
            "all": [
                {"rule_id": "pmk_age_min", "field": "age", "op": "gte", "value": 18, "label": "Age >= 18 years"},
                {"rule_id": "pmk_age_max", "field": "age", "op": "lte", "value": 100, "label": "Age <= 100 years"},
                {"rule_id": "pmk_land", "field": "land_holding_acres", "op": "gt", "value": 0, "label": "Cultivable agricultural land > 0 acres"},
                {"rule_id": "pmk_income", "field": "annual_income_inr", "op": "lte", "value": 600000, "label": "Annual income <= Rs. 6,00,000"},
                {"not": {"rule_id": "pmk_non_taxpayer", "field": "tax_filer", "op": "eq", "value": True, "label": "Not an income-tax payer"}},
            ]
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
        "official_steps": [
          {"step_number": 1, "title": "Farmer Aadhaar e-KYC", "action": "Validate farmer's identity and active mobile number against UIDAI database."},
          {"step_number": 2, "title": "State Revenue Land Record Linkage", "action": "Match farmer name with state land records (Khasra/Khatauni/Jamabandi)."},
          {"step_number": 3, "title": "Land Holding Area Verification", "action": "Record land parcel survey number, mutation date, and area in hectares."},
          {"step_number": 4, "title": "Exclusion Criteria Screening", "action": "Verify applicant is not an income-tax payer, government pensioner, or constitutional post-holder."},
          {"step_number": 5, "title": "NPCI Aadhaar Payment Bridge Mapping", "action": "Confirm bank account is linked to NPCI mapper for Direct Benefit Transfer."},
          {"step_number": 6, "title": "District Revenue Officer Scrutiny", "action": "Submit record to Block/District Agriculture Officer verification queue."},
          {"step_number": 7, "title": "Beneficiary ID Generation", "action": "Issue PM-KISAN Farmer Registration ID (PMK-AGR-YYYY-XXXXX) and activate installment schedule."}
        ],
    },
    {
        "scheme_id": "pm-vishwakarma",
        "name": "PM Vishwakarma Kaushal Samman Yojana",
        "short_name": "PM Vishwakarma",
        "department": "Ministry of Micro, Small and Medium Enterprises",
        "ministry": "Ministry of MSME",
        "category": "Artisan & MSME",
        "level": "Central",
        "state": "All India",
        "benefit_type": "Toolkit Grant, Skill Training & Subsidized Credit",
        "benefit": {
            "summary": "Rs. 15,000 toolkit e-voucher + up to Rs. 3,00,000 collateral-free credit at 5% interest",
            "estimated_annual_value_inr": 15000,
            "type": "grant_and_credit",
        },
        "source_url": "https://pmvishwakarma.gov.in",
        "description": "End-to-end holistic support for traditional artisans and craftspeople (weavers, carpenters, tailors, potters, blacksmiths) including recognition certificate, toolkit grant, and collateral-free enterprise credit.",
        "benefits": [
            "Rs. 15,000 modern toolkit incentive grant",
            "Collateral-free enterprise credit up to Rs. 3,00,000 in two tranches at 5% interest",
            "Skill upgradation training with Rs. 500/day stipend",
        ],
        "eligibility_rules": {
            "min_age": 18,
            "has_craft_id": True,
            "tax_filer_allowed": False,
        },
        "rules": {
            "all": [
                {"rule_id": "pmv_age_min", "field": "age", "op": "gte", "value": 18, "label": "Age >= 18 years"},
                {"rule_id": "pmv_craft", "field": "has_craft_id", "op": "eq", "value": True, "label": "Verified artisan / traditional trade credential"},
                {"not": {"rule_id": "pmv_non_taxpayer", "field": "tax_filer", "op": "eq", "value": True, "label": "Not an income-tax payer"}},
            ]
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Artisan Craft ID Card", "mandatory": True, "digilocker_fetchable": False},
            {"doc_type": "Bank Passbook", "mandatory": True, "digilocker_fetchable": False},
        ],
        "form_schema": {
            "title": "PM Vishwakarma Artisan Registration",
            "fields": [
                {"name": "artisan_name", "label": "Artisan Full Name", "type": "text", "auto_fill_from": "profile.name", "required": True},
                {"name": "trade", "label": "Traditional Trade", "type": "text", "auto_fill_from": "documents.craft.trade", "required": True},
                {"name": "artisan_id", "label": "Craft ID Number", "type": "text", "auto_fill_from": "documents.craft.artisan_id", "required": True},
                {"name": "aadhaar_number", "label": "Aadhaar Number", "type": "text", "auto_fill_from": "documents.aadhaar.aadhaar_number", "required": True},
                {"name": "bank_account_number", "label": "Bank Account Number", "type": "text", "auto_fill_from": "documents.bank.account_number", "required": True},
                {"name": "bank_ifsc", "label": "Bank IFSC Code", "type": "text", "auto_fill_from": "documents.bank.ifsc", "required": True},
            ],
        },
    },
    {
        "scheme_id": "ayushman-bharat",
        "name": "Ayushman Bharat Pradhan Mantri Jan Arogya Yojana (AB-PMJAY)",
        "short_name": "Ayushman Bharat",
        "department": "National Health Authority",
        "ministry": "Ministry of Health and Family Welfare",
        "category": "Healthcare",
        "level": "Central",
        "state": "All India",
        "benefit_type": "Cashless Health Insurance Cover",
        "benefit": {
            "summary": "Rs. 5,00,000 per family per year cashless secondary and tertiary hospitalization cover",
            "estimated_annual_value_inr": 500000,
            "type": "health_insurance",
        },
        "source_url": "https://pmjay.gov.in",
        "description": "Cashless health assurance cover of up to Rs. 5,00,000 per family per year across empanelled public and private hospitals for economically vulnerable BPL/SECC households.",
        "benefits": [
            "Rs. 5,00,000 annual cashless hospitalization coverage per family",
            "Pre- and post-hospitalization medicine and diagnostics cover",
            "Portability across empanelled hospitals nationwide",
        ],
        "eligibility_rules": {
            "requires_bpl": True,
            "max_annual_income": 250000,
        },
        "rules": {
            "all": [
                {"rule_id": "pmjay_bpl", "field": "bpl_card_holder", "op": "eq", "value": True, "label": "BPL / SECC priority household eligibility"},
                {"rule_id": "pmjay_income", "field": "annual_income_inr", "op": "lte", "value": 250000, "label": "Annual family income <= Rs. 2,50,000"},
            ]
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Ration Card / BPL Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Annual Income Certificate", "mandatory": False, "digilocker_fetchable": True},
        ],
        "form_schema": {
            "title": "AB-PMJAY Ayushman Card Verification",
            "fields": [
                {"name": "beneficiary_name", "label": "Beneficiary Full Name", "type": "text", "auto_fill_from": "profile.name", "required": True},
                {"name": "state", "label": "State", "type": "select", "auto_fill_from": "profile.state", "required": True},
                {"name": "aadhaar_number", "label": "Aadhaar Number", "type": "text", "auto_fill_from": "documents.aadhaar.aadhaar_number", "required": True},
            ],
        },
    },
    {
        "scheme_id": "pm-surya-ghar",
        "name": "PM Surya Ghar: Muft Bijli Yojana",
        "short_name": "PM Surya Ghar",
        "department": "Ministry of New and Renewable Energy",
        "ministry": "Ministry of New and Renewable Energy",
        "category": "Energy & Housing",
        "level": "Central",
        "state": "All India",
        "benefit_type": "Rooftop Solar Capital Subsidy",
        "benefit": {
            "summary": "Up to Rs. 78,000 direct rooftop solar subsidy + 300 units/month free electricity",
            "estimated_annual_value_inr": 78000,
            "type": "capital_subsidy",
        },
        "source_url": "https://pmsuryaghar.gov.in",
        "description": "Central financial assistance for residential households installing rooftop solar panels (Rs. 30,000/kW up to 2 kW and Rs. 18,000 for 3rd kW, capped at Rs. 78,000).",
        "benefits": [
            "Direct subsidy up to Rs. 78,000 credited to consumer bank account",
            "Up to 300 units of free residential electricity per month",
        ],
        "eligibility_rules": {
            "min_age": 18,
            "citizenship": "Indian",
            "requires_electricity_connection": True,
        },
        "rules": {
            "all": [
                {"rule_id": "surya_age", "field": "age", "op": "gte", "value": 18, "label": "Applicant age >= 18 years"},
                {"rule_id": "surya_citizen", "field": "citizenship", "op": "eq", "value": "Indian", "label": "Indian citizen"},
                {"rule_id": "surya_elec", "field": "has_electricity_connection", "op": "eq", "value": True, "label": "Active residential electricity consumer connection"},
            ]
        },
        "required_documents": [
            {"doc_type": "Aadhaar Card", "mandatory": True, "digilocker_fetchable": True},
            {"doc_type": "Electricity Bill", "mandatory": True, "digilocker_fetchable": False},
            {"doc_type": "Bank Passbook", "mandatory": True, "digilocker_fetchable": False},
        ],
        "form_schema": {
            "title": "PM Surya Ghar National Portal Registration",
            "fields": [
                {"name": "consumer_name", "label": "Consumer Full Name", "type": "text", "auto_fill_from": "profile.name", "required": True},
                {"name": "state", "label": "State", "type": "select", "auto_fill_from": "profile.state", "required": True},
                {"name": "bank_account_number", "label": "Bank Account Number", "type": "text", "auto_fill_from": "documents.bank.account_number", "required": True},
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
        self.client: Optional[MongoClient[Dict[str, Any]]] = None
        self.db: Optional[Database[Dict[str, Any]]] = None
        self.user_collection: Optional[Collection[Dict[str, Any]]] = None
        self.schemes_collection: Optional[Collection[Dict[str, Any]]] = None
        self.applications_collection: Optional[Collection[Dict[str, Any]]] = None
        self.documents_collection: Optional[Collection[Dict[str, Any]]] = None
        self.digilocker_consents_collection: Optional[Collection[Dict[str, Any]]] = None
        self._in_memory_profiles: Dict[str, Dict[str, Any]] = {}
        self._in_memory_schemes: Dict[str, Dict[str, Any]] = {}
        self._in_memory_applications: Dict[str, Dict[str, Any]] = {}
        self._in_memory_documents: Dict[str, Dict[str, Any]] = {}
        self._in_memory_consents: Dict[str, Dict[str, Any]] = {}
        self._in_memory_recommendations: List[Dict[str, Any]] = []
        self.recommendations_collection: Optional[Collection[Dict[str, Any]]] = None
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
            self.documents_collection = self.db["citizen_documents"]
            self.digilocker_consents_collection = self.db["digilocker_consents"]
            self.recommendations_collection = self.db["recommendations"]
            self._ensure_document_indexes()
            logger.info("Connected to MongoDB at %s (DB: %s)", self.uri, self.db_name)
        except (ConnectionFailure, ServerSelectionTimeoutError) as exc:
            logger.warning(
                "MongoDB at %s is not reachable (%s). Falling back to in-memory store for execution.",
                self.uri,
                exc,
            )
            self.using_mock = True

    def _ensure_document_indexes(self) -> None:
        """Create indexes on citizen_documents and digilocker_consents collections."""
        try:
            if self.documents_collection is not None:
                self.documents_collection.create_index("document_id", unique=True)
                self.documents_collection.create_index([("citizen_id", 1), ("doc_type", 1), ("created_at", -1)])
                self.documents_collection.create_index([("citizen_id", 1), ("storage.sha256", 1)])
            if self.digilocker_consents_collection is not None:
                self.digilocker_consents_collection.create_index("setu_request_id", unique=True)
                self.digilocker_consents_collection.create_index([("citizen_id", 1), ("created_at", -1)])
        except Exception as exc:
            logger.warning("Failed to ensure MongoDB document vault indexes: %s", exc)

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
        app_id = str(application_data.get("application_id") or "")
        if not app_id:
            raise ValueError("application_data must include a non-empty 'application_id'.")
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

    # ── Citizen Document Vault Methods (`citizen_documents`) ─────

    def upsert_citizen_document(self, doc_record: Dict[str, Any]) -> Dict[str, Any]:
        """Insert or update a citizen document metadata record."""
        document_id = doc_record["document_id"]
        record = dict(doc_record)
        record["updated_at"] = datetime.now(timezone.utc).isoformat()

        if not self.using_mock and self.documents_collection is not None:
            self.documents_collection.update_one(
                {"document_id": document_id},
                {"$set": record},
                upsert=True,
            )
        else:
            self._in_memory_documents[document_id] = record
        return record

    def get_citizen_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single citizen document metadata record by document_id."""
        if not self.using_mock and self.documents_collection is not None:
            return self.documents_collection.find_one({"document_id": document_id}, {"_id": 0})
        return self._in_memory_documents.get(document_id)

    def list_citizen_documents(
        self,
        citizen_id: str,
        doc_type: Optional[str] = None,
        status: Optional[str] = None,
        include_deleted: bool = False,
    ) -> List[Dict[str, Any]]:
        """List all documents owned by a specific citizen."""
        if not self.using_mock and self.documents_collection is not None:
            query: Dict[str, Any] = {"citizen_id": citizen_id}
            if doc_type:
                query["doc_type"] = doc_type
            if status:
                query["status"] = status
            elif not include_deleted:
                query["status"] = {"$ne": "deleted"}
            return list(self.documents_collection.find(query, {"_id": 0}).sort("created_at", -1))

        docs = [
            d for d in self._in_memory_documents.values()
            if d.get("citizen_id") == citizen_id
            and (doc_type is None or d.get("doc_type") == doc_type)
            and (
                (status is not None and d.get("status") == status)
                or (status is None and (include_deleted or d.get("status") != "deleted"))
            )
        ]
        docs.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
        return docs

    def find_document_by_sha256(
        self, citizen_id: str, sha256: str, doc_type: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Find an existing non-deleted document with the same SHA-256 hash for reuse."""
        if not self.using_mock and self.documents_collection is not None:
            query: Dict[str, Any] = {
                "citizen_id": citizen_id,
                "storage.sha256": sha256,
                "status": {"$ne": "deleted"},
            }
            if doc_type:
                query["doc_type"] = doc_type
            return self.documents_collection.find_one(query, {"_id": 0}, sort=[("created_at", -1)])

        for doc in self.list_citizen_documents(citizen_id, doc_type=doc_type):
            storage = doc.get("storage") or {}
            if storage.get("sha256") == sha256:
                return doc
        return None

    def delete_citizen_document(self, document_id: str, citizen_id: str) -> bool:
        """Delete a document record belonging to citizen_id."""
        if not self.using_mock and self.documents_collection is not None:
            res = self.documents_collection.delete_one({"document_id": document_id, "citizen_id": citizen_id})
            return bool(res.deleted_count)

        existing = self._in_memory_documents.get(document_id)
        if existing and existing.get("citizen_id") == citizen_id:
            self._in_memory_documents.pop(document_id, None)
            return True
        return False

    # ── DigiLocker Consent Audit Methods (`digilocker_consents`) ─

    def upsert_digilocker_consent(self, consent_record: Dict[str, Any]) -> Dict[str, Any]:
        """Store or update a DigiLocker consent audit record."""
        req_id = consent_record["setu_request_id"]
        record = dict(consent_record)
        record["updated_at"] = datetime.now(timezone.utc).isoformat()

        if not self.using_mock and self.digilocker_consents_collection is not None:
            self.digilocker_consents_collection.update_one(
                {"setu_request_id": req_id},
                {"$set": record},
                upsert=True,
            )
        else:
            self._in_memory_consents[req_id] = record
        return record

    def get_digilocker_consent(self, setu_request_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a DigiLocker consent record by request ID."""
        if not self.using_mock and self.digilocker_consents_collection is not None:
            return self.digilocker_consents_collection.find_one(
                {"setu_request_id": setu_request_id}, {"_id": 0}
            )
        return self._in_memory_consents.get(setu_request_id)

    def sync_confirmed_document_to_profile(
        self, citizen_id: str, doc_summary: Dict[str, Any]
    ) -> None:
        """Attach/update confirmed document summary inside user_profiles and bump profile_version."""
        profile = self.get_user_profile(citizen_id)
        if not profile:
            return
        updated_profile = dict(profile)
        docs = [d for d in updated_profile.get("documents", []) if d.get("doc_id") != doc_summary.get("doc_id")]
        docs.append(doc_summary)
        new_version = int(updated_profile.get("profile_version", 1) or 1) + 1
        updated_profile["documents"] = docs
        updated_profile["profile_version"] = new_version
        if not self.using_mock and self.user_collection is not None:
            self.user_collection.update_one(
                {"user_id": citizen_id},
                {"$set": {"documents": docs, "profile_version": new_version}},
            )
        else:
            self._in_memory_profiles[citizen_id] = updated_profile

    def remove_document_from_profile(self, citizen_id: str, doc_id: str) -> None:
        """Remove a deleted document summary from user_profiles and bump profile_version."""
        profile = self.get_user_profile(citizen_id)
        if not profile:
            return
        updated_profile = dict(profile)
        existing_docs = updated_profile.get("documents", [])
        docs = [d for d in existing_docs if d.get("doc_id") != doc_id]
        if len(docs) == len(existing_docs):
            return
        new_version = int(updated_profile.get("profile_version", 1) or 1) + 1
        updated_profile["documents"] = docs
        updated_profile["profile_version"] = new_version
        if not self.using_mock and self.user_collection is not None:
            self.user_collection.update_one(
                {"user_id": citizen_id},
                {"$set": {"documents": docs, "profile_version": new_version}},
            )
        else:
            self._in_memory_profiles[citizen_id] = updated_profile

    # ── Recommendations Cache & History Methods ───────────────────

    def save_recommendation(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Persist an eligibility recommendation report card keyed by `(user_id, profile_version)`."""
        rec_id = report_data.get("recommendation_id")
        if not self.using_mock and self.recommendations_collection is not None:
            self.recommendations_collection.update_one(
                {"recommendation_id": rec_id},
                {"$set": report_data},
                upsert=True,
            )
        else:
            self._in_memory_recommendations.append(dict(report_data))
        return report_data

    def get_latest_recommendation(
        self,
        user_id: str,
        profile_version: int,
        preferred_language: str | None = None,
        include_partial_matches: bool | None = None,
    ) -> Optional[Dict[str, Any]]:
        """Fetch cached recommendation matching `(user_id, profile_version)` and query options."""
        query: Dict[str, Any] = {"user_id": user_id, "profile_version": profile_version}
        if preferred_language is not None:
            query["preferred_language"] = preferred_language
        if include_partial_matches is not None:
            query["include_partial_matches"] = include_partial_matches

        if not self.using_mock and self.recommendations_collection is not None:
            return self.recommendations_collection.find_one(
                query,
                {"_id": 0},
                sort=[("generated_at", -1)],
            )
        for row in reversed(self._in_memory_recommendations):
            if row.get("user_id") != user_id or row.get("profile_version") != profile_version:
                continue
            if preferred_language is not None and row.get("preferred_language") != preferred_language:
                continue
            if (
                include_partial_matches is not None
                and row.get("include_partial_matches") != include_partial_matches
            ):
                continue
            return dict(row)
        return None

    def get_recommendation_history(self, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """List saved recommendation report cards for `user_id`, newest first."""
        if not self.using_mock and self.recommendations_collection is not None:
            return list(
                self.recommendations_collection.find({"user_id": user_id}, {"_id": 0})
                .sort("generated_at", -1)
                .limit(limit)
            )
        rows = [dict(r) for r in self._in_memory_recommendations if r.get("user_id") == user_id]
        return list(reversed(rows))[:limit]


# Singleton instance helper
_mongo_manager_instance: Optional[MongoDBManager] = None


def get_mongo_manager() -> MongoDBManager:
    """Return singleton MongoDBManager instance."""
    global _mongo_manager_instance
    if _mongo_manager_instance is None:
        _mongo_manager_instance = MongoDBManager()
    return _mongo_manager_instance
