"""
Sahayak AI Engine — Deterministic JSON Rule-Tree Evaluator & Document Gap Detector.

Responsibility:
    Evaluates citizen eligibility purely deterministically from scheme metadata without LLM discretion:
      1. Supports recursive JSON rule-trees (`all`, `any`, `not`, leaf `{field, op, value}`)
         with operators: `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `nin`, `exists`, `contains`.
      2. Also compiles flat `eligibility_rules` dicts (`min_age`, `max_age`, `max_family_income`,
         `allowed_categories`, `allowed_states`, `land_holding_required`, `is_student`, etc.)
         into canonical leaf rules for seamless backward compatibility.
      3. Uses Kleene 3-valued logic (`True`, `False`, `None` for unknown/missing facts):
           - Any failed hard criterion -> `NOT_ELIGIBLE`
           - All criteria passed -> `LIKELY_ELIGIBLE`
           - Zero failed, at least one unknown -> `INSUFFICIENT_INFORMATION`
      4. Compares citizen's verified documents against `required_documents` using Indian
         document synonym normalization to detect exact `missing_documents`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.eligibility.fact_normalizer import (
    NormalizedCitizenFacts,
    doc_matches_requirement,
)
from app.eligibility.schemas import RuleEvaluationTrace
from app.schemas.common import EligibilityVerdict


@dataclass
class SchemeRuleEvaluation:
    """Deterministic evaluation outcome for a single scheme."""

    scheme_id: str
    scheme_name: str
    verdict: EligibilityVerdict
    match_score: int
    priority: str
    estimated_annual_value_inr: int
    benefit_summary: str
    traces: list[RuleEvaluationTrace] = field(default_factory=list)
    rules_passed: int = 0
    rules_failed: int = 0
    rules_unknown: int = 0
    matched_criteria: list[str] = field(default_factory=list)
    failed_rules: list[RuleEvaluationTrace] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    missing_documents: list[str] = field(default_factory=list)
    required_documents: list[str] = field(default_factory=list)
    source_url: str | None = None


def compile_flat_rules_to_tree(flat_rules: dict[str, Any]) -> dict[str, Any]:
    """Convert flat `eligibility_rules` dict into a canonical `{all: [...]}` rule tree."""
    leaves: list[dict[str, Any]] = []
    if "min_age" in flat_rules and flat_rules["min_age"] is not None:
        leaves.append(
            {
                "rule_id": "min_age",
                "field": "age",
                "op": "gte",
                "value": flat_rules["min_age"],
                "label": f"Age >= {flat_rules['min_age']} years",
            }
        )
    if "max_age" in flat_rules and flat_rules["max_age"] is not None:
        leaves.append(
            {
                "rule_id": "max_age",
                "field": "age",
                "op": "lte",
                "value": flat_rules["max_age"],
                "label": f"Age <= {flat_rules['max_age']} years",
            }
        )
    if "max_family_income" in flat_rules and flat_rules["max_family_income"] is not None:
        leaves.append(
            {
                "rule_id": "max_family_income",
                "field": "annual_income_inr",
                "op": "lte",
                "value": flat_rules["max_family_income"],
                "label": f"Annual family income <= Rs. {flat_rules['max_family_income']:,}",
            }
        )
    if "max_annual_income" in flat_rules and flat_rules["max_annual_income"] is not None:
        leaves.append(
            {
                "rule_id": "max_annual_income",
                "field": "annual_income_inr",
                "op": "lte",
                "value": flat_rules["max_annual_income"],
                "label": f"Annual income <= Rs. {flat_rules['max_annual_income']:,}",
            }
        )
    if flat_rules.get("allowed_categories"):
        leaves.append(
            {
                "rule_id": "allowed_categories",
                "field": "category",
                "op": "in",
                "value": flat_rules["allowed_categories"],
                "label": f"Social category in {flat_rules['allowed_categories']}",
            }
        )
    if flat_rules.get("allowed_states"):
        leaves.append(
            {
                "rule_id": "allowed_states",
                "field": "state",
                "op": "in",
                "value": flat_rules["allowed_states"],
                "label": f"Resident state in {flat_rules['allowed_states']}",
            }
        )
    if flat_rules.get("is_student") is True:
        leaves.append(
            {
                "rule_id": "is_student",
                "field": "is_student",
                "op": "eq",
                "value": True,
                "label": "Enrolled student status required",
            }
        )
    if flat_rules.get("land_holding_required") is True:
        leaves.append(
            {
                "rule_id": "land_holding_required",
                "field": "land_holding_acres",
                "op": "gt",
                "value": 0,
                "label": "Cultivable agricultural land holding (> 0 acres)",
            }
        )
    if flat_rules.get("tax_filer_allowed") is False:
        leaves.append(
            {
                "rule_id": "non_taxpayer",
                "field": "tax_filer",
                "op": "eq",
                "value": False,
                "label": "Must not be an income-tax payer",
            }
        )
    if flat_rules.get("has_craft_id") is True:
        leaves.append(
            {
                "rule_id": "has_craft_id",
                "field": "has_craft_id",
                "op": "eq",
                "value": True,
                "label": "Registered artisan / traditional craft worker",
            }
        )
    if flat_rules.get("citizenship"):
        leaves.append(
            {
                "rule_id": "citizenship",
                "field": "citizenship",
                "op": "eq",
                "value": flat_rules["citizenship"],
                "label": f"Citizenship: {flat_rules['citizenship']}",
            }
        )
    if flat_rules.get("must_be_resident") is True:
        leaves.append(
            {
                "rule_id": "must_be_resident",
                "field": "must_be_resident",
                "op": "eq",
                "value": True,
                "label": "Indian residential address verified",
            }
        )
    if flat_rules.get("gender"):
        leaves.append(
            {
                "rule_id": "gender",
                "field": "gender",
                "op": "eq",
                "value": flat_rules["gender"],
                "label": f"Gender: {flat_rules['gender']}",
            }
        )
    if flat_rules.get("requires_bpl") is True:
        leaves.append(
            {
                "rule_id": "requires_bpl",
                "field": "bpl_card_holder",
                "op": "eq",
                "value": True,
                "label": "BPL / SECC deprivation household",
            }
        )
    if flat_rules.get("requires_electricity_connection") is True:
        leaves.append(
            {
                "rule_id": "requires_electricity_connection",
                "field": "has_electricity_connection",
                "op": "eq",
                "value": True,
                "label": "Active residential electricity consumer connection",
            }
        )
    return {"all": leaves}


def _eval_leaf(
    leaf: dict[str, Any],
    facts: NormalizedCitizenFacts,
    idx: int,
) -> tuple[bool | None, RuleEvaluationTrace]:
    """Evaluate a single leaf predicate `{field, op, value}` cleanly using 3-valued logic."""
    field_name = str(leaf.get("field", "")).strip()
    op = str(leaf.get("op", "eq")).strip().lower()
    expected = leaf.get("value")
    rule_id = str(leaf.get("rule_id") or f"{field_name}_{op}_{idx}")
    label = str(leaf.get("label") or f"{field_name} {op} {expected}")

    actual = facts.get_field(field_name)

    if op == "exists":
        want_exists = bool(expected) if expected is not None else True
        exists_now = actual is not None and actual != ""
        exists_passed = exists_now if want_exists else not exists_now
        return exists_passed, RuleEvaluationTrace(
            rule_id=rule_id,
            field=field_name,
            operator=op,
            expected=want_exists,
            actual=actual,
            passed=exists_passed,
            reason=f"{label}: {'satisfied' if exists_passed else 'not satisfied'}",
        )

    # Missing citizen fact -> Kleene Unknown (None), never fabricated pass/fail
    if actual is None:
        return None, RuleEvaluationTrace(
            rule_id=rule_id,
            field=field_name,
            operator=op,
            expected=expected,
            actual=None,
            passed=None,
            reason=f"Missing citizen fact '{field_name}' needed to verify: {label}",
        )

    passed: bool | None = None
    try:
        if op in {"gt", "gte", "lt", "lte"}:
            if expected is None:
                raise ValueError("Missing numeric threshold")
            a_num = float(actual)
            e_num = float(expected)
            if op == "gt":
                passed = a_num > e_num
            elif op == "gte":
                passed = a_num >= e_num
            elif op == "lt":
                passed = a_num < e_num
            elif op == "lte":
                passed = a_num <= e_num
        elif op in {"eq", "ne"}:
            if field_name.lower() in {"category", "financials.category"}:
                exp_low = str(expected).strip().lower()
                alias_lows = [c.lower() for c in facts.category_aliases] or [
                    str(actual).strip().lower()
                ]
                is_eq = exp_low in alias_lows
            elif isinstance(expected, bool) or isinstance(actual, bool):
                is_eq = bool(actual) == bool(expected)
            elif isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
                is_eq = float(actual) == float(expected)
            else:
                is_eq = str(actual).strip().lower() == str(expected).strip().lower()
            passed = is_eq if op == "eq" else not is_eq
        elif op in {"in", "nin"}:
            allowed_list = expected if isinstance(expected, list) else [expected]
            allowed_low = {str(x).strip().lower() for x in allowed_list}
            if field_name.lower() in {"category", "financials.category"}:
                actual_candidates = [c.lower() for c in facts.category_aliases] or [
                    str(actual).strip().lower()
                ]
                in_set = any(cand in allowed_low for cand in actual_candidates)
            else:
                in_set = str(actual).strip().lower() in allowed_low
            passed = in_set if op == "in" else not in_set
        elif op == "contains":
            passed = str(expected).strip().lower() in str(actual).strip().lower()
        else:
            return None, RuleEvaluationTrace(
                rule_id=rule_id,
                field=field_name,
                operator=op,
                expected=expected,
                actual=actual,
                passed=None,
                reason=f"Unsupported operator '{op}' for rule '{rule_id}'",
            )
    except (TypeError, ValueError):
        return None, RuleEvaluationTrace(
            rule_id=rule_id,
            field=field_name,
            operator=op,
            expected=expected,
            actual=actual,
            passed=None,
            reason=f"Type mismatch comparing {field_name}={actual!r} with {expected!r}",
        )

    status_word = "PASSED" if passed else "FAILED"
    return passed, RuleEvaluationTrace(
        rule_id=rule_id,
        field=field_name,
        operator=op,
        expected=expected,
        actual=actual,
        passed=passed,
        reason=f"[{status_word}] {label} (actual: {actual})",
    )


def _eval_tree(
    node: dict[str, Any],
    facts: NormalizedCitizenFacts,
    traces: list[RuleEvaluationTrace],
    negated: bool = False,
) -> bool | None:
    """Recursively evaluate `{all, any, not}` JSON rule AST using Kleene 3-valued logic."""
    if not isinstance(node, dict) or not node:
        return True

    if "all" in node:
        children = node.get("all") or []
        if not children:
            return True
        results = [_eval_tree(child, facts, traces, negated=negated) for child in children]
        if any(r is False for r in results):
            return False
        if all(r is True for r in results):
            return True
        return None

    if "any" in node:
        children = node.get("any") or []
        if not children:
            return True
        results = [_eval_tree(child, facts, traces, negated=negated) for child in children]
        if any(r is True for r in results):
            return True
        if all(r is False for r in results):
            return False
        return None

    if "not" in node:
        inner_node = node["not"]
        if isinstance(inner_node, dict) and not any(k in inner_node for k in ("all", "any", "not")):
            inner = _eval_tree(inner_node, facts, traces, negated=not negated)
            if inner is None:
                return None
            return not inner
        sub_traces: list[RuleEvaluationTrace] = []
        inner = _eval_tree(inner_node, facts, sub_traces, negated=False)
        final_res = None if inner is None else (not inner)
        traces.append(
            RuleEvaluationTrace(
                rule_id=f"not_group_{len(traces) + 1}",
                field="composite_rule",
                operator="not",
                expected=False,
                actual=inner,
                passed=final_res,
                reason=(
                    f"[{'PASSED' if final_res else ('FAILED' if final_res is False else 'UNKNOWN')}] "
                    f"Negated rule group evaluated to {final_res}"
                ),
            )
        )
        return final_res

    # Leaf predicate
    res, trace = _eval_leaf(node, facts, idx=len(traces) + 1)
    if negated and res is not None:
        inverted = not res
        trace = trace.model_copy(
            update={
                "passed": inverted,
                "reason": f"[{'PASSED' if inverted else 'FAILED'}] NOT({trace.field} {trace.operator} {trace.expected}) (actual: {trace.actual})",
            }
        )
        traces.append(trace)
        return res  # Wait: caller (`not` branch) will negate `res`, while trace records effective pass!
    traces.append(trace)
    return res


def extract_scheme_annual_value_inr(scheme: dict[str, Any]) -> tuple[int, str]:
    """Extract canonical annual rupee benefit for top-benefit prioritization."""
    benefit_obj = scheme.get("benefit")
    if isinstance(benefit_obj, dict):
        val = benefit_obj.get("estimated_annual_value_inr")
        summary = str(benefit_obj.get("summary") or scheme.get("benefit_type") or "")
        if isinstance(val, (int, float)) and val >= 0:
            return int(val), summary

    top_val = scheme.get("estimated_annual_value_inr")
    if isinstance(top_val, (int, float)) and top_val >= 0:
        benefits = scheme.get("benefits") or []
        summary = str(benefits[0]) if benefits else str(scheme.get("benefit_type") or "")
        return int(top_val), summary

    benefits = scheme.get("benefits") or []
    summary = str(benefits[0]) if benefits else str(scheme.get("benefit_type") or "")
    # Fallback: extract rupee amount from benefit strings (e.g. "Rs. 50,000/year", "₹6,000")
    for text in [summary, *(str(b) for b in benefits[1:])]:
        match = re.search(r"(?:rs\.?|inr|₹)\s*([0-9][0-9,]{2,})", text, re.IGNORECASE)
        if match:
            try:
                parsed = int(match.group(1).replace(",", ""))
                if parsed > 0:
                    return parsed, summary
            except ValueError:
                pass
    return 0, summary


class DeterministicRuleEvaluator:
    """Evaluates citizen facts against one scheme or a catalog of schemes."""

    def evaluate_scheme(
        self,
        scheme: dict[str, Any],
        facts: NormalizedCitizenFacts,
    ) -> SchemeRuleEvaluation:
        scheme_id = str(scheme.get("scheme_id", "unknown-scheme"))
        scheme_name = str(
            scheme.get("name", {}).get("en")
            if isinstance(scheme.get("name"), dict)
            else (scheme.get("name") or scheme_id)
        )
        annual_val, benefit_summary = extract_scheme_annual_value_inr(scheme)
        source_url = (scheme.get("provenance") or {}).get("source_url") or scheme.get("source_url")

        # Build rule tree: prefer explicit recursive `rules`, else compile flat `eligibility_rules`
        rule_tree = scheme.get("rules")
        if not isinstance(rule_tree, dict) or not rule_tree:
            flat_rules = scheme.get("eligibility_rules") or {}
            rule_tree = compile_flat_rules_to_tree(flat_rules)

        # Optional state constraint at scheme catalog level
        scheme_state = scheme.get("state")
        if scheme_state and str(scheme_state).strip().lower() not in {
            "all india",
            "central",
            "india",
            "all",
        }:
            state_leaf = {
                "rule_id": "scheme_state",
                "field": "state",
                "op": "eq",
                "value": scheme_state,
                "label": f"State resident of {scheme_state}",
            }
            if "all" in rule_tree and isinstance(rule_tree["all"], list):
                rule_tree = {"all": [*rule_tree["all"], state_leaf]}
            else:
                rule_tree = {"all": [rule_tree, state_leaf]}

        traces: list[RuleEvaluationTrace] = []
        tree_outcome = _eval_tree(rule_tree, facts, traces)

        passed_traces = [t for t in traces if t.passed is True]
        failed_traces = [t for t in traces if t.passed is False]
        unknown_traces = [t for t in traces if t.passed is None]

        # Resolve Verdict from 3-valued tree outcome
        if tree_outcome is False:
            verdict = EligibilityVerdict.NOT_ELIGIBLE
        elif tree_outcome is True:
            verdict = EligibilityVerdict.LIKELY_ELIGIBLE
        else:
            verdict = EligibilityVerdict.INSUFFICIENT_INFORMATION

        # Document gap detection
        raw_reqs = scheme.get("required_documents") or []
        req_doc_names: list[str] = []
        mandatory_doc_names: list[str] = []
        for req in raw_reqs:
            if isinstance(req, dict):
                d_name = str(req.get("doc_type") or "").strip()
                if d_name:
                    req_doc_names.append(d_name)
                    if req.get("mandatory", True):
                        mandatory_doc_names.append(d_name)
            elif isinstance(req, str) and req.strip():
                req_doc_names.append(req.strip())
                mandatory_doc_names.append(req.strip())

        missing_docs = [
            req_name
            for req_name in mandatory_doc_names
            if not doc_matches_requirement(req_name, facts.verified_documents)
        ]

        # Match score (0-100):
        #   - All legal rules passed (LIKELY_ELIGIBLE): 85 base + up to 15 based on mandatory doc readiness
        #     (e.g., 5 of 6 mandatory docs present -> 85 + round(15 * 5/6) = 97%!)
        #   - INSUFFICIENT_INFORMATION: 30..84 proportional to verified rules & verified docs
        #   - NOT_ELIGIBLE: 0..55 proportional to passed rules before disqualification
        total_rules = max(len(traces), 1)
        doc_total = max(len(mandatory_doc_names), 1)
        docs_present = len(mandatory_doc_names) - len(missing_docs)
        doc_ratio = docs_present / doc_total

        if verdict == EligibilityVerdict.LIKELY_ELIGIBLE:
            match_score = min(100, 85 + round(15 * doc_ratio))
        elif verdict == EligibilityVerdict.INSUFFICIENT_INFORMATION:
            rule_ratio = len(passed_traces) / total_rules
            match_score = min(84, max(25, round((rule_ratio * 65) + (doc_ratio * 19))))
        else:
            rule_ratio = len(passed_traces) / total_rules
            match_score = min(55, round(rule_ratio * 55))

        if verdict == EligibilityVerdict.LIKELY_ELIGIBLE and (
            annual_val >= 5000 or match_score >= 90
        ):
            priority = "HIGH"
        elif verdict == EligibilityVerdict.LIKELY_ELIGIBLE or (
            verdict == EligibilityVerdict.INSUFFICIENT_INFORMATION and len(passed_traces) >= 1
        ):
            priority = "MEDIUM"
        else:
            priority = "LOW"

        missing_info = list(dict.fromkeys(t.field for t in unknown_traces))
        matched_criteria = [t.reason.replace("[PASSED] ", "") for t in passed_traces]

        return SchemeRuleEvaluation(
            scheme_id=scheme_id,
            scheme_name=scheme_name,
            verdict=verdict,
            match_score=match_score,
            priority=priority,
            estimated_annual_value_inr=annual_val,
            benefit_summary=benefit_summary,
            traces=traces,
            rules_passed=len(passed_traces),
            rules_failed=len(failed_traces),
            rules_unknown=len(unknown_traces),
            matched_criteria=matched_criteria,
            failed_rules=failed_traces,
            missing_information=missing_info,
            missing_documents=missing_docs,
            required_documents=req_doc_names,
            source_url=source_url,
        )
