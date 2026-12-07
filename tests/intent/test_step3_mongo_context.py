"""
Step 3 Verification Suite — Isolated MongoDB Citizen Context Resolver & Session Store.

Covers:
  - Student readiness for `nsp-scholarship` (Aarav Patel has all 5 mandatory documents -> ready_to_autofill=True)
  - Student readiness for `nvsp-voter-id` (Aarav is 19 with Aadhaar + 12th Board Marksheet -> ready_to_autofill=True)
  - Student missing-document detection when applying to `pm-kisan` (missing Land Record 7/12 -> ready_to_autofill=False)
  - Pending applications tracking from MongoDB (`pending_applications_count`)
  - Guest / unknown user zero-data fallback (`user_found=False`, returns full required document checklist)
  - Multi-turn session memory (`last_scheme_id` preserved across turns)
  - PII-scrubbed audit logging in `intent_query_logs` (both mock & live MongoDB safe)
"""

from __future__ import annotations

import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.integrations.mongodb import MongoDBManager
from app.intent.constants import GuardrailCode, IntentType, TargetModule
from app.intent.mongo_context import IntentMongoContextStore
from app.intent.schemas import (
    DownstreamHandoffAction,
    GuardrailVerdict,
    IntentResolveResponse,
)


class _FastInMemoryMongo(MongoDBManager):
    """Instant in-memory MongoDBManager subclass for fast deterministic unit tests."""

    def _connect(self) -> None:
        self.client = None
        self.db = None
        self.using_mock = True


class TestStep3MongoContextStore(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_mongo = _FastInMemoryMongo()
        self.mock_mongo.seed_database()
        self.store = IntentMongoContextStore(mongo=self.mock_mongo)

    def test_student_readiness_for_scholarship_and_voter_id(self) -> None:
        nsp = self.store.get_scheme("nsp-scholarship")
        snap_nsp = self.store.build_citizen_readiness("user_teenage_student", nsp)
        self.assertTrue(snap_nsp.user_found)
        self.assertEqual(snap_nsp.citizen_name, "Aarav Patel")
        self.assertEqual(snap_nsp.missing_documents_for_target, [])
        self.assertTrue(snap_nsp.ready_to_autofill)

        voter = self.store.get_scheme("nvsp-voter-id")
        snap_voter = self.store.build_citizen_readiness("user_teenage_student", voter)
        self.assertEqual(snap_voter.missing_documents_for_target, [])
        self.assertTrue(snap_voter.ready_to_autofill)

    def test_missing_document_gap_detected_accurately(self) -> None:
        pm_kisan = self.store.get_scheme("pm-kisan")
        # Student does NOT have Land Record (7/12 Khasra Khatoni)
        snap = self.store.build_citizen_readiness("user_teenage_student", pm_kisan)
        self.assertTrue(snap.user_found)
        self.assertFalse(snap.ready_to_autofill)
        self.assertTrue(any("Land" in d for d in snap.missing_documents_for_target))

    def test_pending_applications_and_guest_zero_data_fallback(self) -> None:
        # Guest user with no user_id
        voter = self.store.get_scheme("nvsp-voter-id")
        guest_snap = self.store.build_citizen_readiness(None, voter)
        self.assertFalse(guest_snap.user_found)
        self.assertFalse(guest_snap.ready_to_autofill)
        self.assertEqual(len(guest_snap.missing_documents_for_target), 2)

        # Save a pending application for farmer and verify snapshot counts it
        self.mock_mongo.save_application(
            {
                "application_id": "APP-TEST-901",
                "user_id": "user_male_farmer",
                "scheme_id": "pm-kisan",
                "scheme_name": "PM-Kisan Samman Nidhi",
                "status": "UNDER_REVIEW",
            }
        )
        farmer_snap = self.store.build_citizen_readiness("user_male_farmer", None)
        self.assertEqual(farmer_snap.pending_applications_count, 1)
        self.assertEqual(farmer_snap.pending_applications[0]["application_id"], "APP-TEST-901")

    def test_session_memory_and_pii_scrubbed_audit_log(self) -> None:
        sess_id = f"sess-{uuid.uuid4().hex[:8]}"
        self.store.update_session(
            session_id=sess_id,
            user_id="user_male_farmer",
            intent="SCHEME_QNA",
            matched_scheme_id="nvsp-voter-id",
            redacted_query="Tell me about Voter ID",
        )
        # Turn 2 has matched_scheme_id=None ("Start with it") -> keeps nvsp-voter-id!
        self.store.update_session(
            session_id=sess_id,
            user_id="user_male_farmer",
            intent="START_APPLICATION",
            matched_scheme_id=None,
            redacted_query="Start with it",
        )
        sess = self.store.get_session(sess_id)
        self.assertEqual(sess["last_scheme_id"], "nvsp-voter-id")
        self.assertEqual(sess["turn_count"], 2)

        dummy_resp = IntentResolveResponse(
            query_id="q-101",
            session_id=sess_id,
            intent=IntentType.START_APPLICATION,
            confidence=0.92,
            guardrail=GuardrailVerdict(
                allowed=True,
                code=GuardrailCode.PASSED,
                redacted_query="Start Voter ID, Aadhaar XXXX-XXXX-7712",
            ),
            assistant_message="Starting your NVSP Voter ID draft.",
            handoff=DownstreamHandoffAction(
                target_module=TargetModule.FORM_AUTOFILL_ENGINE,
                matched_scheme_id="nvsp-voter-id",
            ),
        )
        self.store.record_intent_log(
            raw_query="Start Voter ID, Aadhaar 4821 9034 7712",
            user_id="user_male_farmer",
            response=dummy_resp,
        )
        history = self.store.get_user_intent_history("user_male_farmer")
        self.assertEqual(len(history), 1)
        self.assertNotIn("4821 9034 7712", history[0]["redacted_query"])
        self.assertIn("XXXX-XXXX-7712", history[0]["redacted_query"])


if __name__ == "__main__":
    unittest.main()
