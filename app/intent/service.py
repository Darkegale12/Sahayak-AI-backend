"""
Sahayak AI Engine — Master Discovery & Query Intent Orchestration Service.

Branch:
    feature/discovery-query-intent

Internal Flow:
    1. `GuardrailService.validate(query)` -> blocks prompt/NoSQL injection, OTP/CAPTCHA bypass,
       fake-doc requests, gibberish, and off-topic queries BEFORE any DB or LLM call.
    2. `score_lexical_intents()` + `SemanticSchemeMatcher.rank_schemes()` -> fast multilingual
       intent & scheme resolution + multi-turn pronoun resolution from `intent_sessions`.
    3. `IntentMongoContextStore.build_citizen_readiness()` -> reads citizen's live MongoDB
       profile, documents, pending applications, and target-scheme gaps.
    4. `SahayakIntentAgent.analyze()` -> Google GenAI structured reasoning (with post-LLM
       anti-hallucination check) OR instant MongoDB-grounded deterministic fallback if offline.
    5. Builds `DownstreamHandoffAction` for Frontend TypeScript & Teammate services, logs
       PII-redacted turn in `intent_query_logs`, and updates `intent_sessions`.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional

from app.intent.constants import (
    INTENT_TO_MODULE,
    IntentType,
    MIN_INTENT_CONFIDENCE,
    TargetModule,
)
from app.intent.embedding_matcher import SemanticSchemeMatcher
from app.intent.guardrails import GuardrailService
from app.intent.intent_agent import SahayakIntentAgent
from app.intent.lexicon import score_lexical_intents
from app.intent.main_orchestrator_agent import (
    MainOrchestratorAgentRunner,
    SUPPORTED_ORCHESTRATOR_SCHEMES,
)
from app.intent.mongo_context import IntentMongoContextStore
from app.intent.schemas import (
    CitizenReadinessSnapshot,
    DownstreamHandoffAction,
    IntentResolveRequest,
    IntentResolveResponse,
    SchemeCandidateMatch,
)

_PRONOUN_REF_RE = re.compile(
    r"(?i)\b(it|this|that|same|iske\s+liye|uske\s+liye|isko|usko|yeh|wohi)\b|(?:इसके\s+लिए|उसके\s+लिए|याच|त्याच)"
)


class DiscoveryIntentService:
    """Production-grade orchestrator for citizen query intent, guardrails, and handoffs."""

    def __init__(
        self,
        guardrail: Optional[GuardrailService] = None,
        matcher: Optional[SemanticSchemeMatcher] = None,
        context_store: Optional[IntentMongoContextStore] = None,
        agent: Optional[SahayakIntentAgent] = None,
        orchestrator: Optional[MainOrchestratorAgentRunner] = None,
    ) -> None:
        self._guardrail = guardrail or GuardrailService()
        self._matcher = matcher or SemanticSchemeMatcher()
        self._store = context_store or IntentMongoContextStore()
        self._agent = agent or SahayakIntentAgent()
        # Keep ADK orchestrator aligned with agent enabled setting for fast offline unit tests
        self._orchestrator = orchestrator or MainOrchestratorAgentRunner(
            enable_adk_llm=self._agent.is_configured
        )

    @property
    def embedding_backend(self) -> str:
        return self._matcher.active_backend

    @property
    def llm_configured(self) -> bool:
        return self._agent.is_configured

    def resolve(self, request: IntentResolveRequest) -> IntentResolveResponse:
        """Execute full 5-stage guardrail -> match -> Mongo context -> GenAI/fallback -> handoff pipeline."""
        query_id = f"iq-{uuid.uuid4().hex[:10]}"
        session_id = request.session_id or f"isess-{uuid.uuid4().hex[:10]}"

        # ── Stage 1: 5-Layer Guardrail ─────────────────────────────────────
        verdict = self._guardrail.validate(request.query)
        if not verdict.allowed:
            blocked_resp = IntentResolveResponse(
                query_id=query_id,
                session_id=session_id,
                intent=IntentType.GUARDRAIL_BLOCKED,
                confidence=1.0,
                guardrail=verdict,
                assistant_message=verdict.user_feedback or "Query blocked by safety guardrails.",
                handoff=DownstreamHandoffAction(
                    target_module=TargetModule.NONE,
                    endpoint_hint="",
                    http_method="NONE",
                ),
                resolution_engine="guardrail_shield",
            )
            self._store.record_intent_log(request.query, request.user_id, blocked_resp)
            return blocked_resp

        clean_query = verdict.redacted_query

        # ── Stage 2: Lexical Intent + Semantic Scheme Matching + Session Memory ──
        session_ctx = self._store.get_session(session_id)
        schemes_catalog = self._store.get_schemes_catalog()
        valid_scheme_ids = {str(s.get("scheme_id")): s for s in schemes_catalog if s.get("scheme_id")}

        lex_intent, lex_conf, _ = score_lexical_intents(clean_query)
        matched_schemes = self._matcher.rank_schemes(clean_query, schemes_catalog, top_k=3)

        # Multi-turn pronoun fallback ("Start with it now" after asking about Voter ID)
        primary_scheme_id: Optional[str] = (
            matched_schemes[0].scheme_id if matched_schemes else None
        )
        if primary_scheme_id is None and session_ctx.get("last_scheme_id") in valid_scheme_ids:
            if _PRONOUN_REF_RE.search(clean_query) or lex_intent in (
                IntentType.START_APPLICATION,
                IntentType.SCHEME_QNA,
            ):
                prev_sid = str(session_ctx["last_scheme_id"])
                prev_scheme = valid_scheme_ids[prev_sid]
                primary_scheme_id = prev_sid
                matched_schemes = [
                    SchemeCandidateMatch(
                        scheme_id=prev_sid,
                        name=str(prev_scheme.get("name", prev_sid)),
                        short_name=str(prev_scheme.get("short_name", "")),
                        category=str(prev_scheme.get("category", "")),
                        similarity_score=0.80,
                        matched_via="session_context",
                    )
                ]

        # If user just typed a bare scheme name ("Voter ID" / "PM-Kisan") with weak verb signal,
        # ask a helpful 2-option clarification rather than guessing Q&A vs Apply!
        if lex_intent == IntentType.CLARIFICATION_NEEDED and primary_scheme_id:
            pass  # Keep CLARIFICATION_NEEDED unless LLM sees clear phrasing

        # ── Stage 3: MongoDB Citizen Readiness Context ─────────────────────
        target_scheme_doc = valid_scheme_ids.get(primary_scheme_id) if primary_scheme_id else None
        readiness = self._store.build_citizen_readiness(request.user_id, target_scheme_doc)

        # ── Stage 4: Google GenAI Orchestration Agent + Post-LLM Guardrail ──
        final_intent = lex_intent
        final_conf = lex_conf
        assistant_msg = ""
        follow_ups: List[str] = []
        engine_used = "deterministic_fallback"

        llm_decision = self._agent.analyze(
            redacted_query=clean_query,
            lexical_hint=lex_intent,
            lexical_confidence=lex_conf,
            candidate_schemes=matched_schemes,
            all_schemes=schemes_catalog,
            citizen_readiness=readiness,
            session_context=session_ctx,
            preferred_language=request.preferred_language,
        )

        if llm_decision is not None:
            # Post-LLM Guardrail 1: Validate enum safely
            try:
                parsed_intent = IntentType(llm_decision.intent)
                if parsed_intent != IntentType.GUARDRAIL_BLOCKED:
                    final_intent = parsed_intent
                    final_conf = round(max(llm_decision.confidence, lex_conf * 0.9), 3)
                    assistant_msg = llm_decision.assistant_message.strip()
                    follow_ups = [q.strip() for q in llm_decision.follow_up_questions if q.strip()][:2]
                    engine_used = "gemini_agent"
            except ValueError:
                pass

            # Post-LLM Guardrail 2: Reject hallucinated scheme_ids not in MongoDB catalog
            if llm_decision.matched_scheme_id and llm_decision.matched_scheme_id in valid_scheme_ids:
                if llm_decision.matched_scheme_id != primary_scheme_id:
                    primary_scheme_id = llm_decision.matched_scheme_id
                    target_scheme_doc = valid_scheme_ids[primary_scheme_id]
                    readiness = self._store.build_citizen_readiness(request.user_id, target_scheme_doc)

        # Post-LLM Guardrail 3: Never allow START_APPLICATION without a concrete scheme_id!
        if final_intent == IntentType.START_APPLICATION and not primary_scheme_id:
            final_intent = IntentType.CLARIFICATION_NEEDED
            final_conf = min(final_conf, 0.58)
            assistant_msg = (
                "Which government scheme or ID would you like to start applying for? "
                "For example: Voter ID Card, NSP Student Scholarship, or PM-Kisan."
            )
            follow_ups = [
                "Which scheme or civic ID do you want to apply for (e.g., Voter ID, NSP Scholarship, PM-Kisan)?",
            ]

        # Low-confidence safety net
        if final_conf < MIN_INTENT_CONFIDENCE and final_intent != IntentType.CLARIFICATION_NEEDED:
            final_intent = IntentType.CLARIFICATION_NEEDED

        if not assistant_msg:
            assistant_msg, follow_ups = self._build_deterministic_message(
                intent=final_intent,
                target_scheme=target_scheme_doc,
                readiness=readiness,
            )

        # ── Stage 5: Invoke Google ADK `MainOrchestratorAgent` for 3 Standard Schemes ──
        orchestrator_result = None
        if (
            final_intent == IntentType.START_APPLICATION
            and primary_scheme_id in SUPPORTED_ORCHESTRATOR_SCHEMES
            and readiness.user_found
        ):
            orchestrator_result = self._orchestrator.execute(
                scheme_id=primary_scheme_id,
                citizen_name=readiness.citizen_name or "Citizen",
                user_query=clean_query,
            )
            if orchestrator_result is not None:
                assistant_msg = orchestrator_result.final_message

        # ── Stage 6: Build Teammate Handoff Contract & Persist Audit Log ───
        handoff = self._build_handoff(
            intent=final_intent,
            user_id=request.user_id,
            primary_scheme_id=primary_scheme_id,
            readiness=readiness,
        )

        response = IntentResolveResponse(
            query_id=query_id,
            session_id=session_id,
            intent=final_intent,
            confidence=final_conf,
            guardrail=verdict,
            assistant_message=assistant_msg,
            matched_schemes=matched_schemes,
            citizen_context=readiness,
            handoff=handoff,
            orchestrator_execution=orchestrator_result,
            follow_up_questions=follow_ups,
            resolution_engine=engine_used,
        )

        self._store.record_intent_log(request.query, request.user_id, response)
        self._store.update_session(
            session_id=session_id,
            user_id=request.user_id,
            intent=final_intent.value,
            matched_scheme_id=primary_scheme_id,
            redacted_query=clean_query,
        )
        return response

    def _build_handoff(
        self,
        intent: IntentType,
        user_id: Optional[str],
        primary_scheme_id: Optional[str],
        readiness: CitizenReadinessSnapshot,
    ) -> DownstreamHandoffAction:
        module = INTENT_TO_MODULE[intent]
        requires_login = not readiness.user_found

        if intent == IntentType.START_APPLICATION and primary_scheme_id:
            return DownstreamHandoffAction(
                target_module=module,
                endpoint_hint="/api/v1/sahayak/applications/draft",
                http_method="POST",
                matched_scheme_id=primary_scheme_id,
                payload_template={
                    "user_id": user_id or "<authenticated_user_id>",
                    "scheme_id": primary_scheme_id,
                },
                requires_login=requires_login,
                requires_missing_docs=len(readiness.missing_documents_for_target) > 0,
            )

        if intent == IntentType.CHECK_ELIGIBILITY:
            return DownstreamHandoffAction(
                target_module=module,
                endpoint_hint=f"/api/v1/sahayak/evaluate/{user_id}" if readiness.user_found else "/api/v1/sahayak/schemes",
                http_method="POST" if readiness.user_found else "GET",
                matched_scheme_id=primary_scheme_id,
                payload_template={"user_id": user_id} if user_id else {},
                requires_login=requires_login,
            )

        if intent == IntentType.PENDING_SCHEMES_STATUS:
            return DownstreamHandoffAction(
                target_module=module,
                endpoint_hint=f"/api/v1/sahayak/applications/user/{user_id}" if readiness.user_found else "/api/v1/sahayak/users",
                http_method="GET",
                matched_scheme_id=primary_scheme_id,
                requires_login=requires_login,
            )

        if intent == IntentType.DOCUMENT_VAULT_QUERY:
            return DownstreamHandoffAction(
                target_module=module,
                endpoint_hint=f"/api/v1/sahayak/users/{user_id}" if readiness.user_found else "/api/v1/digilocker/start",
                http_method="GET" if readiness.user_found else "POST",
                requires_login=requires_login,
            )

        if intent == IntentType.SCHEME_QNA:
            return DownstreamHandoffAction(
                target_module=module,
                endpoint_hint=(
                    f"/api/v1/sahayak/schemes/{primary_scheme_id}"
                    if primary_scheme_id
                    else "/api/v1/sahayak/schemes"
                ),
                http_method="GET",
                matched_scheme_id=primary_scheme_id,
            )

        return DownstreamHandoffAction(
            target_module=TargetModule.USER_CLARIFICATION,
            endpoint_hint="/api/v1/intent/resolve",
            http_method="POST",
            matched_scheme_id=primary_scheme_id,
            requires_login=False,
        )

    def _build_deterministic_message(
        self,
        intent: IntentType,
        target_scheme: Optional[Dict[str, Any]],
        readiness: CitizenReadinessSnapshot,
    ) -> tuple[str, List[str]]:
        """Generate crisp, MongoDB-grounded citizen answers when running in offline/fallback mode."""
        scheme_title = (
            str(target_scheme.get("short_name") or target_scheme.get("name"))
            if target_scheme
            else "the selected scheme"
        )

        if intent == IntentType.START_APPLICATION and target_scheme:
            if not readiness.user_found:
                docs_needed = ", ".join(readiness.missing_documents_for_target) or "Aadhaar Card"
                return (
                    f"We can start your {scheme_title} application right away. "
                    f"Please sign in or connect DigiLocker so we can auto-fill using your {docs_needed}.",
                    ["Would you like to connect DigiLocker now to auto-fill your details?"],
                )
            if readiness.ready_to_autofill:
                return (
                    f"Great news, {readiness.citizen_name}! All mandatory documents for {scheme_title} "
                    f"are already verified in your vault. Ready to generate your 100% auto-filled draft.",
                    [],
                )
            missing_str = ", ".join(readiness.missing_documents_for_target)
            return (
                f"To auto-fill {scheme_title} for {readiness.citizen_name}, you still need: {missing_str}. "
                f"Upload or fetch via DigiLocker, or start a partial draft now.",
                [f"Can you upload or fetch your {missing_str} via DigiLocker?"],
            )

        if intent == IntentType.PENDING_SCHEMES_STATUS:
            if not readiness.user_found:
                return (
                    "Please sign in so I can check your pending scheme applications and live tracking status.",
                    ["Please sign in to view your submitted applications."],
                )
            if readiness.pending_applications_count == 0:
                return (
                    f"{readiness.citizen_name}, you currently have 0 pending applications. "
                    f"Would you like me to check which schemes you are eligible to apply for?",
                    ["Should I check your top eligible schemes now?"],
                )
            summaries = [
                f"{a['scheme_name']} ({a['status']})" for a in readiness.pending_applications[:3]
            ]
            return (
                f"{readiness.citizen_name}, you have {readiness.pending_applications_count} active application(s): "
                + ", ".join(summaries)
                + ".",
                [],
            )

        if intent == IntentType.CHECK_ELIGIBILITY:
            if readiness.user_found:
                return (
                    f"Running eligibility evaluation for {readiness.citizen_name} using your "
                    f"{len(readiness.verified_documents)} verified vault document(s).",
                    [],
                )
            return (
                "I can check your scheme eligibility! Tell me your age, state, occupation, and annual income—or sign in with DigiLocker for instant matching.",
                [
                    "What is your state, occupation (e.g., student, farmer, artisan), and approximate family income?",
                ],
            )

        if intent == IntentType.DOCUMENT_VAULT_QUERY:
            if not readiness.user_found:
                return (
                    "Sign in or connect DigiLocker to view and manage your verified documents in the Sahayak Vault.",
                    ["Would you like to connect DigiLocker to sync your Aadhaar and certificates?"],
                )
            if not readiness.verified_documents:
                return (
                    f"{readiness.citizen_name}, your document vault is currently empty. You can sync from DigiLocker or upload PDFs.",
                    ["Which document would you like to upload first?"],
                )
            return (
                f"{readiness.citizen_name}, you have {len(readiness.verified_documents)} verified document(s) saved: "
                + ", ".join(readiness.verified_documents)
                + ".",
                [],
            )

        if intent == IntentType.SCHEME_QNA and target_scheme:
            benefits = target_scheme.get("benefits") or []
            req_docs = [
                str(d.get("doc_type") if isinstance(d, dict) else d)
                for d in (target_scheme.get("required_documents") or [])
            ]
            benefit_line = benefits[0] if benefits else target_scheme.get("description", "")
            return (
                f"{scheme_title}: {benefit_line}. Required documents: {', '.join(req_docs)}.",
                [f"Would you like to check your eligibility or start applying for {scheme_title}?"],
            )

        # CLARIFICATION_NEEDED
        if target_scheme:
            return (
                f"I found {scheme_title}. Would you like to know its benefits & required documents, or start your application?",
                [
                    f"Do you want to apply for {scheme_title} or read its eligibility & document details?",
                ],
            )
        return (
            "How can Sahayak help you today? You can ask which schemes you're eligible for, check pending application status, or say 'Start my Voter ID / Scholarship'.",
            [
                "Would you like to check eligible schemes, track a pending application, or apply for a specific scheme?",
            ],
        )
