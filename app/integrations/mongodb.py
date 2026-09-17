"""
Sahayak AI Engine — MongoDB Integration & User Information Repository.

Database: BE Project Sahayak AI User Information DB
URI: mongodb://localhost:27017 (default)

Responsibility:
    Connects to local MongoDB instance, seeds 3 initial citizen profiles,
    and provides queries for citizen profile data & uploaded document metadata.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

from app.config import get_settings

logger = logging.getLogger(__name__)


# ── Sample Seed Profiles ────────────────────────────────────────

SAMPLE_PROFILES: List[Dict[str, Any]] = [
    {
        "user_id": "user_male_farmer",
        "name": "Ramesh Kumar",
        "gender": "Male",
        "age": 42,
        "occupation": "Farmer / Agriculture",
        "location": {
            "state": "Uttar Pradesh",
            "district": "Varanasi",
            "area_type": "Rural",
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
                "extracted_info": {"land_area_acres": 2.0, "survey_no": "45/A"},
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
                "extracted_info": {"bank_name": "State Bank of India", "ifsc": "SBIN0001234"},
            },
        ],
    },
    {
        "user_id": "user_female_artisan",
        "name": "Sunita Sharma",
        "gender": "Female",
        "age": 35,
        "occupation": "Self-Employed Weaver & Artisan",
        "location": {
            "state": "Rajasthan",
            "district": "Jaipur",
            "area_type": "Semi-Urban",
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
                "extracted_info": {"artisan_id": "ART-RJ-8831", "trade": "Handloom Textile"},
            },
            {
                "doc_id": "DOC-104",
                "doc_type": "Bank Account Passbook",
                "verified": True,
                "extracted_info": {"bank_name": "Bank of Baroda", "ifsc": "BARB0JAIPUR"},
            },
        ],
    },
    {
        "user_id": "user_teenage_student",
        "name": "Aarav Patel",
        "gender": "Male",
        "age": 19,
        "occupation": "Undergraduate B.Tech Student",
        "location": {
            "state": "Gujarat",
            "district": "Ahmedabad",
            "area_type": "Urban",
        },
        "financials": {
            "annual_income": 180000,  # Family income
            "category": "SC",
            "land_holding_acres": 0.0,
            "tax_filer": False,
            "bpl_card_holder": False,
        },
        "education": {
            "highest_qualification": "12th Board (88%)",
            "current_enrollment": "B.Tech Engineering (2nd Year)",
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
                "extracted_info": {"percentage": 88.4, "board": "GSEB"},
            },
            {
                "doc_id": "DOC-203",
                "doc_type": "College Enrollment ID",
                "verified": True,
                "extracted_info": {"college": "Gujarat Technological University", "year": "2nd Year"},
            },
            {
                "doc_id": "DOC-204",
                "doc_type": "Caste Certificate",
                "verified": True,
                "extracted_info": {"caste_category": "SC", "cert_no": "CAST-GJ-2023-99"},
            },
            {
                "doc_id": "DOC-205",
                "doc_type": "Family Income Certificate",
                "verified": True,
                "extracted_info": {"family_annual_income": 180000},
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
        self._in_memory_store: Dict[str, Dict[str, Any]] = {}
        self.using_mock = False
        self._connect()

    def _connect(self) -> None:
        """Attempt connection to MongoDB; fallback gracefully to in-memory store if offline."""
        try:
            self.client = MongoClient(self.uri, serverSelectionTimeoutMS=2000)
            # Test connection
            self.client.admin.command("ping")
            self.db = self.client[self.db_name]
            self.collection = self.db["user_profiles"]
            logger.info("Connected to MongoDB at %s (DB: %s)", self.uri, self.db_name)
        except (ConnectionFailure, ServerSelectionTimeoutError) as exc:
            logger.warning(
                "MongoDB at %s is not reachable (%s). Falling back to in-memory store for execution.",
                self.uri,
                exc,
            )
            self.using_mock = True

    def seed_database(self) -> Dict[str, Any]:
        """Seed the 3 test user profiles into MongoDB / store."""
        inserted_ids = []
        for profile in SAMPLE_PROFILES:
            uid = profile["user_id"]
            if not self.using_mock and self.collection is not None:
                self.collection.update_one({"user_id": uid}, {"$set": profile}, upsert=True)
            else:
                self._in_memory_store[uid] = profile
            inserted_ids.append(uid)

        return {
            "status": "success",
            "message": f"Successfully seeded {len(inserted_ids)} user profiles into '{self.db_name}'",
            "seeded_user_ids": inserted_ids,
            "mock_mode": self.using_mock,
        }

    def get_user_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch citizen user profile from MongoDB or memory store."""
        if not self.using_mock and self.collection is not None:
            profile = self.collection.find_one({"user_id": user_id}, {"_id": 0})
            if profile:
                return profile
        
        # Check mock / fallback
        if user_id in self._in_memory_store:
            return self._in_memory_store[user_id]
        
        # Fallback check against SAMPLE_PROFILES
        for sample in SAMPLE_PROFILES:
            if sample["user_id"] == user_id:
                return sample
        return None

    def get_all_users(self) -> List[Dict[str, Any]]:
        """List all available user profiles."""
        if not self.using_mock and self.collection is not None:
            users = list(self.collection.find({}, {"_id": 0}))
            if users:
                return users
        
        if self._in_memory_store:
            return list(self._in_memory_store.values())

        return SAMPLE_PROFILES


# Singleton instance helper
_mongo_manager_instance: Optional[MongoDBManager] = None


def get_mongo_manager() -> MongoDBManager:
    """Return singleton MongoDBManager instance."""
    global _mongo_manager_instance
    if _mongo_manager_instance is None:
        _mongo_manager_instance = MongoDBManager()
    return _mongo_manager_instance
