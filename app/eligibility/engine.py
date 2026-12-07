"""
Sahayak AI Engine — Deterministic Eligibility & Top-Benefit Recommendation Orchestrator.

Execution Flow:
    1. Load citizen profile from MongoDB (if `user_id` supplied) or accept inline vault/profile facts.
    2. Check MongoDB `recommendations` cache keyed by `(user_id, profile_version)` when no inline overrides exist.
    3. Normalize profile + DigiLocker/OCR document facts (flagging `< 0.75` OCR confidence).
    4. Filter active declarative schemes (`needs_review != True`, optional `state`/`category` filter).
    5. Run deterministic JSON rule-tree + document gap evaluation across every scheme.
    6. Separate `NOT_ELIGIBLE` into `excluded_schemes` and rank eligible/partial candidates via `TopBenefitRanker`.
    7. Persist report card to MongoDB `recommendations` collection (or in-memory store offline).
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from app.eligibility.fact_normalizer import normalize_citizen_facts
from app.eligibility.model_config import EligibilityModelAdapter
from app.eligibility.ranker import TopBenefitRanker
from app.eligibility.rule_engine import DeterministicRuleEvaluator, SchemeRuleEvaluation
from app.eligibility.schemas import (
    ExcludedSchemeItem,
    RecommendationReportCard,
    RecommendationRequest,
)
from app.integrations.mongodb import MongoDBManager, get_mongo_manager
from app.observability.logging import get_logger
from app.schemas.common import EligibilityVerdict

logger = get_logger(__name__)


class CitizenNotFoundError(LookupError):
    """Raised when `user_id` is requested but missing in MongoDB without inline facts."""


class DeterministicEligibilityEngine:
    """End-to-end orchestrator for deterministic rule evaluation & top-benefit ranking."""

    def __init__(
        self,
        mongo: MongoDBManager | None = None,
        evaluator: DeterministicRuleEvaluator | None = None,
        ranker: TopBenefitRanker | None = None,
        model_adapter: EligibilityModelAdapter | None = None,
    ) -> None:
        self._mongo = mongo or get_mongo_manager()
        self._evaluator = evaluator or DeterministicRuleEvaluator()
        self._adapter = model_adapter or EligibilityModelAdapter()
        self._ranker = ranker or TopBenefitRanker(model_adapter=self._adapter)

    def recommend(self, request: RecommendationRequest) -> RecommendationReportCard:
        """Execute deterministic eligibility + top-benefit ranking and return Report Card."""
        t0 = time.perf_counter()

        raw_profile: dict[str, Any] | None = None
        if request.user_id:
            raw_profile = self._mongo.get_user_profile(request.user_id)
            if raw_profile is None and not request.citizen_data and not request.documents:
                raise CitizenNotFoundError(f"User '{request.user_id}' not found in MongoDB.")

        has_inline_override = bool(
            request.citizen_data
            or request.documents
            or request.state_filter
            or request.category_filter
            or request.bypass_cache
        )

        # Cache lookup keyed on (user_id, profile_version, language, include_partial_matches)
        if request.user_id and raw_profile is not None and not has_inline_override:
            prof_ver = int(raw_profile.get("profile_version", 1) or 1)
            cached_doc = self._mongo.get_latest_recommendation(
                user_id=request.user_id,
                profile_version=prof_ver,
                preferred_language=request.preferred_language,
                include_partial_matches=request.include_partial_matches,
            )
            if cached_doc:
                report = RecommendationReportCard.model_validate(cached_doc)
                report.cached = True
                report.top_recommendations = report.top_recommendations[: request.top_k]
                report.processing_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return report

        # 1. Normalize citizen profile + document facts
        facts = normalize_citizen_facts(
            raw_profile=raw_profile,
            inline_citizen_data=request.citizen_data,
            inline_documents=request.documents,
            state_override=request.state_filter,
        )

        # 2. Load declarative schemes catalog
        all_schemes = self._mongo.get_all_schemes()
        active_schemes: list[dict[str, Any]] = []
        scheme_map: dict[str, dict[str, Any]] = {}

        for s in all_schemes:
            sid = str(s.get("scheme_id", ""))
            if not sid:
                continue
            status = str(s.get("status", "active")).lower()
            needs_review = bool((s.get("provenance") or {}).get("needs_review", False))
            if status != "active" or needs_review:
                continue
            if request.category_filter:
                s_cat = str(s.get("category", "")).lower()
                if request.category_filter.lower() not in s_cat:
                    continue
            active_schemes.append(s)
            scheme_map[sid] = s

        # 3. Deterministic Rule-Tree Evaluation
        eligible_or_partial: list[SchemeRuleEvaluation] = []
        excluded: list[ExcludedSchemeItem] = []

        for scheme in active_schemes:
            ev = self._evaluator.evaluate_scheme(scheme, facts)
            if ev.verdict == EligibilityVerdict.NOT_ELIGIBLE:
                fail_reasons = (
                    "; ".join(f.reason for f in ev.failed_rules) or "Did not satisfy legal rules"
                )
                excluded.append(
                    ExcludedSchemeItem(
                        scheme_id=ev.scheme_id,
                        scheme_name=ev.scheme_name,
                        reason=fail_reasons,
                        failed_rules=ev.failed_rules,
                    )
                )
            elif ev.verdict == EligibilityVerdict.LIKELY_ELIGIBLE:
                eligible_or_partial.append(ev)
            elif request.include_partial_matches:
                # Only surface partial matches if not zero-signal when citizen actually provided facts
                eligible_or_partial.append(ev)

        # 4. Top-Benefit Ranking (Deterministic + Gemini with Post-LLM Anti-Hallucination)
        top_recs, all_ranked, model_used, ranking_engine, fallback_reason = self._ranker.rank(
            candidates=eligible_or_partial,
            scheme_catalog_by_id=scheme_map,
            facts=facts,
            top_k=request.top_k,
            use_llm=request.use_llm_ranking,
            language=request.preferred_language,
        )

        fully_eligible_count = sum(
            1 for r in all_ranked if r.verdict == EligibilityVerdict.LIKELY_ELIGIBLE
        )
        partial_count = len(all_ranked) - fully_eligible_count

        if top_recs:
            lead = top_recs[0]
            lead_gap = (
                f" Missing doc(s): {', '.join(lead.missing_documents)}."
                if lead.missing_documents
                else " Ready for auto-fill."
            )
            summary = (
                f"Evaluated {len(active_schemes)} active schemes for {facts.citizen_name}: "
                f"{fully_eligible_count} fully eligible, {partial_count} partial/pending info, "
                f"{len(excluded)} excluded. #1 top benefit: {lead.scheme_name} "
                f"(Rs. {lead.estimated_annual_value_inr:,}/yr, {lead.match_score}% match).{lead_gap}"
            )
        else:
            summary = (
                f"Evaluated {len(active_schemes)} active schemes for {facts.citizen_name}. "
                f"No eligible schemes matched current profile criteria ({len(excluded)} excluded)."
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        report = RecommendationReportCard(
            recommendation_id=f"REC-{uuid.uuid4().hex[:10].upper()}",
            user_id=facts.user_id,
            citizen_name=facts.citizen_name,
            profile_version=facts.profile_version,
            total_schemes_analyzed=len(active_schemes),
            eligible_count=fully_eligible_count,
            partial_match_count=partial_count,
            top_recommendations=top_recs,
            all_eligible_schemes=all_ranked,
            excluded_schemes=excluded,
            concise_summary=summary,
            model_used=model_used,
            ranking_engine=ranking_engine,  # type: ignore[arg-type]
            fallback_reason=fallback_reason,
            cached=False,
            processing_time_ms=elapsed_ms,
        )

        # Persist report card when user_id exists and no custom inline override alters stored facts
        if request.user_id and not request.citizen_data and not request.documents:
            cache_payload = report.model_dump(mode="json")
            cache_payload["preferred_language"] = request.preferred_language
            cache_payload["include_partial_matches"] = request.include_partial_matches
            self._mongo.save_recommendation(cache_payload)

        logger.info(
            "eligibility_recommendations_generated",
            user_id=facts.user_id,
            analyzed=len(active_schemes),
            eligible=fully_eligible_count,
            partial=partial_count,
            engine=ranking_engine,
            elapsed_ms=elapsed_ms,
        )
        return report

    def get_history(self, user_id: str, limit: int = 10) -> list[dict[str, Any]]:
        """Retrieve past saved recommendation report cards for `user_id`."""
        return self._mongo.get_recommendation_history(user_id=user_id, limit=limit)
