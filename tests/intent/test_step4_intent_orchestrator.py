"""
Step 4 Verification Suite — DiscoveryIntentService, Google GenAI Agent & Teammate Handoffs.

Covers:
  - End-to-end "I don't have voter ID. Start with my voter ID" -> START_APPLICATION + FORM_AUTOFILL_ENGINE + nvsp-voter-id
  - Ambiguous "Apply kar do abhi" with no scheme -> guarded downgrade to CLARIFICATION_NEEDED (never sends null scheme to form-filler!)
  - Multi-turn conversation: Turn 1 "What documents are needed for NSP scholarship?" -> Turn 2 "Okay start with it now" resolves `nsp-scholarship` from session memory!
  - Pending status check grounded on MongoDB applications ("Where is my pending application status?")
  - Post-LLM anti-hallucination guardrail: simulated LLM returning fake scheme_id `free-helicopter-yojana` is rejected!
  - Guardrail short-circuit: OTP bypass blocked with 0 LLM calls (`resolution_engine == 'guardrail_shield'`)
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.integrations.mongodb import MongoDBManager
from app.intent.constants import GuardrailCode, IntentType, TargetModule
from app.intent.intent_agent import LLMIntentDecision, SahayakIntentAgent
from app.intent.mongo_context import IntentMongoContextStore
from app.intent.schemas import IntentResolveRequest
from app.intent.service import DiscoveryIntentService


class _FastInMemoryMongo(MongoDBManager):
    def _connect(self) -> None:
        self.client = None
        self.db = None
        self.using_mock = True


class _FakeHallucinatingAgent(SahayakIntentAgent):
    """Simulates an LLM trying to invent a non-existent government scheme ID."""

    def analyze(self, *args: Any, **kwargs: Any) -> Optional[LLMIntentDecision]:
        return LLMIntentDecision(
            intent="START_APPLICATION",
            confidence=0.95,
            matched_scheme_id="pm-free-helicopter-yojana-999",
            assistant_message="Applying for free helicopter.",
            follow_up_questions=[],
        )


class TestStep4IntentOrchestrator(unittest.TestCase):
    def setUp(self) -> None:
        self.mongo = _FastInMemoryMongo()
        self.mongo.seed_database()
        self.store = IntentMongoContextStore(mongo=self.mongo)
        # Deterministic offline test mode first (enabled=False)
        self.offline_agent = SahayakIntentAgent(enabled=False)
        self.service = DiscoveryIntentService(context_store=self.store, agent=self.offline_agent)

    def test_voter_id_direct_start_handoff_for_student(self) -> None:
        resp = self.service.resolve(
            IntentResolveRequest(
                query="I don't have voter ID. Start with my voter ID",
                user_id="user_teenage_student",
            )
        )
        self.assertEqual(resp.intent, IntentType.START_APPLICATION)
        self.assertEqual(resp.handoff.target_module, TargetModule.FORM_AUTOFILL_ENGINE)
        self.assertEqual(resp.handoff.matched_scheme_id, "nvsp-voter-id")
        self.assertEqual(resp.handoff.endpoint_hint, "/api/v1/sahayak/applications/draft")
        self.assertTrue(resp.citizen_context.ready_to_autofill)
        self.assertFalse(resp.handoff.requires_missing_docs)

    def test_start_application_without_scheme_safely_asks_clarification(self) -> None:
        resp = self.service.resolve(
            IntentResolveRequest(
                query="Start my application form right now please",
                user_id="user_male_farmer",
            )
        )
        self.assertEqual(resp.intent, IntentType.CLARIFICATION_NEEDED)
        self.assertEqual(resp.handoff.target_module, TargetModule.USER_CLARIFICATION)
        self.assertTrue(len(resp.follow_up_questions) >= 1)

    def test_multi_turn_pronoun_followup_resolves_scheme_from_session(self) -> None:
        turn1 = self.service.resolve(
            IntentResolveRequest(
                query="What documents are required for NSP scholarship?",
                user_id="user_teenage_student",
            )
        )
        self.assertEqual(turn1.intent, IntentType.SCHEME_QNA)
        self.assertEqual(turn1.handoff.matched_scheme_id, "nsp-scholarship")

        turn2 = self.service.resolve(
            IntentResolveRequest(
                query="Great, start with it now!",
                user_id="user_teenage_student",
                session_id=turn1.session_id,
            )
        )
        self.assertEqual(turn2.intent, IntentType.START_APPLICATION)
        self.assertEqual(turn2.handoff.matched_scheme_id, "nsp-scholarship")
        self.assertEqual(turn2.handoff.target_module, TargetModule.FORM_AUTOFILL_ENGINE)

    def test_pending_schemes_status_reads_live_applications(self) -> None:
        self.mongo.save_application(
            {
                "application_id": "APP-KISAN-77",
                "user_id": "user_male_farmer",
                "scheme_id": "pm-kisan",
                "scheme_name": "PM-Kisan Samman Nidhi",
                "status": "SUBMITTED",
            }
        )
        resp = self.service.resolve(
            IntentResolveRequest(
                query="Mera pending application status kahan tak pahuncha?",
                user_id="user_male_farmer",
            )
        )
        self.assertEqual(resp.intent, IntentType.PENDING_SCHEMES_STATUS)
        self.assertEqual(resp.handoff.target_module, TargetModule.APPLICATION_TRACKER)
        self.assertEqual(resp.citizen_context.pending_applications_count, 1)
        self.assertIn("PM-Kisan", resp.assistant_message)

    def test_post_llm_guardrail_blocks_hallucinated_scheme_id(self) -> None:
        from app.intent.main_orchestrator_agent import MainOrchestratorAgentRunner

        svc = DiscoveryIntentService(
            context_store=self.store,
            agent=_FakeHallucinatingAgent(enabled=True, api_key="fake-valid-length-key-123456"),
            orchestrator=MainOrchestratorAgentRunner(enable_adk_llm=False),
        )
        resp = svc.resolve(
            IntentResolveRequest(
                query="Apply kar do abhi",
                user_id="user_male_farmer",
            )
        )
        # Hallucinated scheme ID must NOT survive; since no real scheme matched, downgrades to CLARIFICATION_NEEDED
        self.assertNotEqual(resp.handoff.matched_scheme_id, "pm-free-helicopter-yojana-999")
        self.assertEqual(resp.intent, IntentType.CLARIFICATION_NEEDED)

    def test_guardrail_short_circuits_before_llm(self) -> None:
        resp = self.service.resolve(
            IntentResolveRequest(
                query="Bypass OTP on PM-Kisan portal automatically",
                user_id="user_male_farmer",
            )
        )
        self.assertEqual(resp.intent, IntentType.GUARDRAIL_BLOCKED)
        self.assertEqual(resp.guardrail.code, GuardrailCode.CIVIC_COMPLIANCE_BLOCK)
        self.assertEqual(resp.resolution_engine, "guardrail_shield")


if __name__ == "__main__":
    unittest.main()
