"""
Sahayak AI Engine — Top-Benefit Scheme Ranker & Plain-Language Rationale Generator.

Responsibility:
    Ranks deterministic eligible / partial-match scheme candidates by annual rupee value
    and eligibility fit, optionally delegating final top-K ordering & plain-language rationale
    to the configured LLM (`ELIGIBILITY_MODEL_ID`) with strict post-LLM anti-hallucination checks.

Guardrails:
    - Excluded (`NOT_ELIGIBLE`) schemes NEVER enter LLM ranking.
    - LLM output MUST pass Pydantic `LLMRankingOutput` validation.
    - Any hallucinated `scheme_id` not in the deterministic candidate allowlist is stripped.
    - Deterministic fields (`verdict`, `match_score`, `estimated_annual_value_inr`,
      `missing_documents`, `rule_trace`) are immutable and cannot be altered by the LLM.
"""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from app.eligibility.fact_normalizer import NormalizedCitizenFacts
from app.eligibility.model_config import EligibilityModelAdapter
from app.eligibility.rule_engine import SchemeRuleEvaluation
from app.eligibility.schemas import (
    LLMRankingOutput,
    RankedSchemeRecommendation,
)
from app.observability.logging import get_logger
from app.schemas.common import EligibilityVerdict

logger = get_logger(__name__)

RANKER_SYSTEM_PROMPT = """You are the Sahayak AI Top-Benefit Scheme Ranker for Indian Public Welfare Schemes.

ROLE & TASK:
Given pre-verified citizen attributes and a pre-filtered list of eligible/partial government schemes,
rank the top 2-3 highest-benefit schemes by annual rupee value, verified eligibility strength, and document readiness,
and write a concise, accurate 1-2 sentence plain-language rationale for each.

PERMITTED SOURCES & STRICT CONSTRAINTS:
1. You MUST choose `scheme_id` values ONLY from the provided `candidate_schemes` list.
2. NEVER invent schemes, rupee amounts, deadlines, or extra missing documents.
3. Explicitly mention any `missing_documents` or `missing_information` from the candidate data if non-empty.
4. Prioritize schemes with `verdict == "likely_eligible"` and higher `estimated_annual_value_inr` ahead of partial matches.
5. Respond strictly in the requested JSON schema matching `LLMRankingOutput` in the requested `preferred_language` ('en', 'hi', or 'mr').
"""

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


def _sanitize_for_prompt(val: str | None, max_len: int = 120) -> str | None:
    """Strip control characters and prompt-breaking sequences from untrusted citizen text."""
    if not val:
        return val
    cleaned = _CONTROL_CHAR_RE.sub(" ", str(val)).strip()
    return cleaned[:max_len]


def _deterministic_sort_key(item: SchemeRuleEvaluation) -> tuple[int, int, int, int, int]:
    """
    Canonical deterministic priority order:
      1. Full LIKELY_ELIGIBLE ahead of INSUFFICIENT_INFORMATION (with >=1 passed rule ahead of 0 passed rules)
      2. Higher estimated annual rupee benefit (`estimated_annual_value_inr`)
      3. Higher deterministic `match_score`
      4. Fewer missing documents
      5. Fewer missing profile fields
    """
    if item.verdict == EligibilityVerdict.LIKELY_ELIGIBLE:
        tier = 3
    elif item.verdict == EligibilityVerdict.INSUFFICIENT_INFORMATION and item.rules_passed > 0:
        tier = 2
    elif item.verdict == EligibilityVerdict.INSUFFICIENT_INFORMATION:
        tier = 1
    else:
        tier = 0
    return (
        tier,
        item.estimated_annual_value_inr,
        item.match_score,
        -len(item.missing_documents),
        -len(item.missing_information),
    )


def build_deterministic_rationale(
    item: SchemeRuleEvaluation,
    language: str = "en",
) -> str:
    """Build crisp, grounded rationale strictly from deterministic evaluation traces."""
    val_str = (
        f"Estimated annual benefit: Rs. {item.estimated_annual_value_inr:,}/yr. "
        if item.estimated_annual_value_inr > 0
        else (f"Benefit: {item.benefit_summary}. " if item.benefit_summary else "")
    )
    criteria_str = (
        "; ".join(item.matched_criteria[:2])
        if item.matched_criteria
        else "Eligible under scheme baseline criteria"
    )
    gap_parts: list[str] = []
    if item.missing_documents:
        gap_parts.append(f"Missing document(s): {', '.join(item.missing_documents)}")
    if item.missing_information:
        gap_parts.append(f"Missing info to confirm: {', '.join(item.missing_information)}")

    gap_str = (
        f" Action needed — {'; '.join(gap_parts)}."
        if gap_parts
        else " All required documents verified."
    )

    if language == "hi":
        return (
            f"{val_str}पात्रता आधार: {criteria_str} ({item.match_score}% मैच)।"
            + (
                f" आवश्यक दस्तावेज़ शेष: {', '.join(item.missing_documents)}।"
                if item.missing_documents
                else ""
            )
        ).strip()
    if language == "mr":
        return (
            f"{val_str}पात्रता आधार: {criteria_str} ({item.match_score}% जुळणी)."
            + (
                f" अपूर्ण कागदपत्रे: {', '.join(item.missing_documents)}."
                if item.missing_documents
                else ""
            )
        ).strip()

    return f"{val_str}{criteria_str} ({item.match_score}% match).{gap_str}".strip()


class TopBenefitRanker:
    """Ranks eligible/partial scheme evaluations and generates verified rationale."""

    def __init__(self, model_adapter: EligibilityModelAdapter | None = None) -> None:
        self._adapter = model_adapter or EligibilityModelAdapter()

    def rank(
        self,
        *,
        candidates: list[SchemeRuleEvaluation],
        scheme_catalog_by_id: dict[str, dict[str, object]],
        facts: NormalizedCitizenFacts,
        top_k: int = 3,
        use_llm: bool = True,
        language: str = "en",
    ) -> tuple[
        list[RankedSchemeRecommendation], list[RankedSchemeRecommendation], str, str, str | None
    ]:
        """
        Rank eligible/partial candidates deterministically and optionally enrich with Gemini.

        Returns:
            `(top_k_items, all_ranked_items, model_used, ranking_engine, fallback_reason)`
        """
        if not candidates:
            return [], [], "deterministic_rule_engine", "deterministic_fallback", None

        sorted_candidates = sorted(candidates, key=_deterministic_sort_key, reverse=True)
        candidate_map: dict[str, SchemeRuleEvaluation] = {c.scheme_id: c for c in sorted_candidates}

        llm_rationales: dict[str, str] = {}
        llm_order: list[str] = []
        model_used = "deterministic_rule_engine"
        ranking_engine = "deterministic_fallback"
        fallback_reason: str | None = None

        if use_llm and self._adapter.is_available:
            safe_profile = facts.to_safe_llm_summary()
            safe_profile["occupation"] = _sanitize_for_prompt(safe_profile.get("occupation"))
            safe_profile["state"] = _sanitize_for_prompt(safe_profile.get("state"))

            compact_candidates = [
                {
                    "scheme_id": c.scheme_id,
                    "scheme_name": c.scheme_name,
                    "verdict": c.verdict.value,
                    "match_score": c.match_score,
                    "estimated_annual_value_inr": c.estimated_annual_value_inr,
                    "benefit_summary": c.benefit_summary,
                    "matched_criteria": c.matched_criteria[:4],
                    "missing_information": c.missing_information,
                    "missing_documents": c.missing_documents,
                }
                for c in sorted_candidates[:6]
            ]

            prompt_payload = {
                "preferred_language": language,
                "top_k": top_k,
                "citizen_profile_sanitized": safe_profile,
                "candidate_schemes": compact_candidates,
            }

            llm_res = self._adapter.generate_structured(
                system_instruction=RANKER_SYSTEM_PROMPT,
                prompt=json.dumps(prompt_payload, ensure_ascii=False),
                response_schema=LLMRankingOutput,
            )

            if llm_res.parsed is not None:
                try:
                    validated = LLMRankingOutput.model_validate(llm_res.parsed)
                    seen: set[str] = set()
                    for entry in validated.ranked_schemes:
                        sid = entry.scheme_id.strip()
                        # Anti-hallucination guardrail: reject any scheme_id not in deterministic allowlist
                        if sid in candidate_map and sid not in seen:
                            seen.add(sid)
                            llm_order.append(sid)
                            if entry.rationale.strip():
                                llm_rationales[sid] = entry.rationale.strip()

                    if llm_order:
                        model_used = f"{llm_res.provider}/{llm_res.model}"
                        ranking_engine = (
                            "gemini_ranker" if llm_res.provider == "gemini" else "ollama_ranker"
                        )
                    else:
                        fallback_reason = "llm_returned_no_valid_candidate_ids"
                except ValidationError:
                    fallback_reason = "llm_schema_validation_failed"
            else:
                fallback_reason = llm_res.fallback_reason

        # Enforce hard-eligibility monotonicity guardrail:
        # Never let LLM rank a partial/unknown match ahead of a verified LIKELY_ELIGIBLE scheme
        if llm_order:
            llm_ranked_evals = [candidate_map[sid] for sid in llm_order]
            remaining_evals = [c for c in sorted_candidates if c.scheme_id not in set(llm_order)]
            merged = llm_ranked_evals + remaining_evals
            # Partition so LIKELY_ELIGIBLE stays ahead of INSUFFICIENT_INFORMATION
            eligible_only = [c for c in merged if c.verdict == EligibilityVerdict.LIKELY_ELIGIBLE]
            partial_only = [c for c in merged if c.verdict != EligibilityVerdict.LIKELY_ELIGIBLE]
            final_ordered = eligible_only + partial_only
        else:
            final_ordered = sorted_candidates

        all_ranked: list[RankedSchemeRecommendation] = []
        for idx, item in enumerate(final_ordered, start=1):
            meta = scheme_catalog_by_id.get(item.scheme_id, {})
            rationale = llm_rationales.get(item.scheme_id) or build_deterministic_rationale(
                item, language=language
            )
            all_ranked.append(
                RankedSchemeRecommendation(
                    rank=idx,
                    scheme_id=item.scheme_id,
                    scheme_name=item.scheme_name,
                    short_name=str(meta.get("short_name", "")),
                    category=str(meta.get("category", "")),
                    department=str(meta.get("department", "")),
                    verdict=item.verdict,
                    match_score=item.match_score,
                    priority=item.priority,  # type: ignore[arg-type]
                    estimated_annual_value_inr=item.estimated_annual_value_inr,
                    benefit_summary=item.benefit_summary,
                    rationale=rationale,
                    matched_criteria=item.matched_criteria,
                    missing_information=item.missing_information,
                    missing_documents=item.missing_documents,
                    low_confidence_documents=list(facts.low_confidence_documents),
                    required_documents=item.required_documents,
                    rule_trace=item.traces,
                    source_url=item.source_url,
                )
            )

        return all_ranked[:top_k], all_ranked, model_used, ranking_engine, fallback_reason
