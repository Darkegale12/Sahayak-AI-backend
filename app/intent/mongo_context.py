"""
Sahayak AI Engine — Isolated MongoDB Citizen Context Resolver & Intent Audit Store.

Branch:
    feature/discovery-query-intent

Responsibility:
    1. Reads citizen profiles, verified documents, schemes catalog, and pending applications
       from `MongoDBManager` WITHOUT modifying teammates' collections (`user_profiles`,
       `schemes`, `applications`).
    2. Computes exact target-scheme readiness (which mandatory documents & auto-fill fields
       already exist in MongoDB vs. which are missing).
    3. Persists PII-redacted intent logs and multi-turn pronoun/context state in isolated
       collections (`intent_query_logs`, `intent_sessions`), with seamless in-memory fallback.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.integrations.mongodb import MongoDBManager, get_mongo_manager
from app.intent.guardrails import redact_indian_pii
from app.intent.schemas import CitizenReadinessSnapshot, IntentResolveResponse

logger = logging.getLogger(__name__)

# Normalized Indian document type equivalence groups so "Bank Account Passbook" matches "Bank Passbook"
_DOC_EQUIVALENTS: Dict[str, Tuple_Str] = {}  # populated below
_DOC_SYNONYM_GROUPS: List[List[str]] = [
    ["aadhaar", "aadhar", "uidai"],
    ["pan card", "pan"],
    ["voter id", "epic", "e-epic"],
    ["income", "ews certificate", "family income", "aay praman"],
    ["caste", "jaati", "sc certificate", "st certificate", "obc certificate"],
    ["land record", "7/12", "khasra", "khatoni", "satbara", "jamabandi"],
    ["bank", "passbook", "cancelled cheque"],
    ["marksheet", "10th", "12th", "board"],
    ["college", "bonafide", "enrollment"],
    ["artisan", "craft id", "vishwakarma", "weaver"],
]


def _doc_matches(required_doc: str, user_doc_types: List[str], profile: Dict[str, Any]) -> bool:
    """Check if `required_doc` is satisfied by any verified document in the citizen's MongoDB vault."""
    req_low = required_doc.lower()
    for udoc in user_doc_types:
        u_low = udoc.lower()
        if req_low in u_low or u_low in req_low:
            return True
        for group in _DOC_SYNONYM_GROUPS:
            if any(g in req_low for g in group) and any(g in u_low for g in group):
                # Special check: 10th/12th age proof can also be satisfied if highest_qualification >= 10th or marksheet exists
                return True

    # Secondary check: NVSP "10th Board Marksheet (Age Proof)" is also satisfied if citizen has verified DOB on Aadhaar + qualification
    if "age proof" in req_low or "10th" in req_low:
        edu_qual = str((profile.get("education") or {}).get("highest_qualification", "")).lower()
        has_aadhaar = any("aadhaar" in u.lower() for u in user_doc_types)
        if has_aadhaar and any(k in edu_qual for k in ("10th", "12th", "b.tech", "graduate", "diploma")):
            return True

    return False


def _resolve_profile_path(profile: Dict[str, Any], dot_path: str) -> Any:
    """
    Check if a `form_schema` `auto_fill_from` path (e.g. `profile.name`, `profile.state`,
    `documents.aadhaar.dob`) can be populated from the citizen's MongoDB profile.
    """
    if not dot_path:
        return None

    if dot_path.startswith("profile."):
        field = dot_path.split(".", 1)[1]
        if field in profile and profile[field] not in (None, ""):
            return profile[field]
        # Check nested `location`, `financials`, `education` dicts in MongoDB profile
        for sub_key in ("location", "financials", "education"):
            sub = profile.get(sub_key)
            if isinstance(sub, dict) and field in sub and sub[field] not in (None, ""):
                return sub[field]
        return None

    if dot_path.startswith("documents."):
        parts = dot_path.split(".")
        doc_hint = parts[1].lower() if len(parts) > 1 else ""
        attr_key = parts[2] if len(parts) > 2 else ""
        for doc in profile.get("documents") or []:
            dtype = str(doc.get("doc_type", "")).lower()
            extracted = doc.get("extracted_info") or {}
            if doc_hint in dtype or any(
                any(g in doc_hint for g in grp) and any(g in dtype for g in grp)
                for grp in _DOC_SYNONYM_GROUPS
            ):
                if attr_key in extracted and extracted[attr_key] not in (None, ""):
                    return extracted[attr_key]
        return None

    return None


class IntentMongoContextStore:
    """
    Zero-conflict MongoDB context reader + isolated `intent_query_logs` / `intent_sessions` writer.
    """

    def __init__(self, mongo: Optional[MongoDBManager] = None) -> None:
        self._mongo = mongo or get_mongo_manager()
        self._mem_logs: List[Dict[str, Any]] = []
        self._mem_sessions: Dict[str, Dict[str, Any]] = {}

    @property
    def using_mock(self) -> bool:
        return bool(self._mongo.using_mock or getattr(self._mongo, "db", None) is None)

    def get_schemes_catalog(self) -> List[Dict[str, Any]]:
        """Fetch live schemes catalog from MongoDB (or fallback seed catalog)."""
        return self._mongo.get_all_schemes()

    def get_scheme(self, scheme_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single scheme definition by `scheme_id`."""
        return self._mongo.get_scheme_by_id(scheme_id)

    def get_raw_profile(self, user_id: Optional[str]) -> Optional[Dict[str, Any]]:
        """Fetch raw citizen profile dict if `user_id` is provided and exists."""
        if not user_id:
            return None
        return self._mongo.get_user_profile(user_id)

    def build_citizen_readiness(
        self,
        user_id: Optional[str],
        target_scheme: Optional[Dict[str, Any]] = None,
    ) -> CitizenReadinessSnapshot:
        """
        Inspect citizen's MongoDB profile, verified documents, and pending applications,
        and compute exact readiness gaps for `target_scheme` if specified.
        """
        if not user_id:
            missing_docs = [
                str(d.get("doc_type") if isinstance(d, dict) else d)
                for d in (target_scheme.get("required_documents") or [])
                if (not isinstance(d, dict)) or d.get("mandatory", True)
            ] if target_scheme else []
            return CitizenReadinessSnapshot(
                user_found=False,
                user_id=None,
                missing_documents_for_target=missing_docs,
                ready_to_autofill=False,
            )

        profile = self._mongo.get_user_profile(user_id)
        if not profile:
            missing_docs = [
                str(d.get("doc_type") if isinstance(d, dict) else d)
                for d in (target_scheme.get("required_documents") or [])
                if (not isinstance(d, dict)) or d.get("mandatory", True)
            ] if target_scheme else []
            return CitizenReadinessSnapshot(
                user_found=False,
                user_id=user_id,
                missing_documents_for_target=missing_docs,
                ready_to_autofill=False,
            )

        docs = profile.get("documents") or []
        verified_doc_types = [
            str(d.get("doc_type"))
            for d in docs
            if isinstance(d, dict) and d.get("doc_type") and d.get("verified", True)
        ]

        # Also merge confirmed/verified documents from the dedicated Document Vault (`citizen_documents`)
        if hasattr(self._mongo, "list_citizen_documents"):
            for vdoc in self._mongo.list_citizen_documents(user_id):
                vstatus = str(vdoc.get("status", "")).lower()
                if vstatus in ("confirmed", "verified") or vdoc.get("confirmed_fields"):
                    vtype = str(vdoc.get("doc_type", "")).replace("_", " ").strip()
                    if vtype and not any(vtype.lower() == existing.lower() for existing in verified_doc_types):
                        verified_doc_types.append(vtype)

        all_apps = self._mongo.get_user_applications(user_id)
        terminal_statuses = {"APPROVED", "REJECTED", "COMPLETED", "CANCELLED"}
        pending_apps = []
        for app in all_apps:
            status = str(app.get("status") or app.get("state") or "SUBMITTED").upper()
            if status not in terminal_statuses:
                pending_apps.append(
                    {
                        "application_id": app.get("application_id", ""),
                        "scheme_id": app.get("scheme_id", ""),
                        "scheme_name": app.get("scheme_name", app.get("scheme_id", "")),
                        "status": status,
                        "updated_at": app.get("updated_at", ""),
                    }
                )

        missing_docs: List[str] = []
        missing_fields: List[str] = []

        if target_scheme:
            for req in target_scheme.get("required_documents") or []:
                is_mandatory = req.get("mandatory", True) if isinstance(req, dict) else True
                req_name = str(req.get("doc_type") if isinstance(req, dict) else req)
                if is_mandatory and not _doc_matches(req_name, verified_doc_types, profile):
                    missing_docs.append(req_name)

            form_fields = (target_scheme.get("form_schema") or {}).get("fields") or []
            for f in form_fields:
                if not f.get("required", False):
                    continue
                source_path = str(f.get("auto_fill_from") or f.get("map_from") or "")
                if source_path and _resolve_profile_path(profile, source_path) is None:
                    missing_fields.append(str(f.get("label") or f.get("name")))

        ready = bool(target_scheme is not None and len(missing_docs) == 0)

        return CitizenReadinessSnapshot(
            user_found=True,
            user_id=user_id,
            citizen_name=profile.get("name"),
            verified_documents=verified_doc_types,
            pending_applications_count=len(pending_apps),
            pending_applications=pending_apps,
            missing_documents_for_target=missing_docs,
            missing_profile_fields_for_target=missing_fields,
            ready_to_autofill=ready,
        )

    # ── Session Memory (Pronoun / Multi-Turn Follow-up Support) ────────────

    def get_session(self, session_id: str) -> Dict[str, Any]:
        """Retrieve multi-turn intent session context (`last_scheme_id`, `last_intent`, `turn_count`)."""
        if not session_id:
            return {}
        if not self.using_mock:
            doc = self._mongo.db["intent_sessions"].find_one({"session_id": session_id}, {"_id": 0})
            if doc:
                return doc
        return dict(self._mem_sessions.get(session_id, {}))

    def update_session(
        self,
        session_id: str,
        user_id: Optional[str],
        intent: str,
        matched_scheme_id: Optional[str],
        redacted_query: str,
    ) -> None:
        """Persist latest session state so follow-up queries ('start with it now') resolve pronouns."""
        now = datetime.now(timezone.utc).isoformat()
        existing = self.get_session(session_id)
        updated = {
            "session_id": session_id,
            "user_id": user_id or existing.get("user_id"),
            "last_intent": intent,
            "last_scheme_id": matched_scheme_id or existing.get("last_scheme_id"),
            "last_query": redacted_query,
            "turn_count": int(existing.get("turn_count", 0)) + 1,
            "updated_at": now,
        }
        if not self.using_mock:
            self._mongo.db["intent_sessions"].update_one(
                {"session_id": session_id},
                {"$set": updated},
                upsert=True,
            )
        else:
            self._mem_sessions[session_id] = updated

    # ── Isolated Audit Log (`intent_query_logs`) ───────────────────────────

    def record_intent_log(
        self,
        raw_query: str,
        user_id: Optional[str],
        response: IntentResolveResponse,
    ) -> None:
        """Persist PII-scrubbed query & resolved routing decision into `intent_query_logs`."""
        scrubbed_q, _ = redact_indian_pii(raw_query)
        entry = {
            "query_id": response.query_id,
            "session_id": response.session_id,
            "user_id": user_id,
            "redacted_query": scrubbed_q,
            "intent": response.intent.value,
            "confidence": response.confidence,
            "guardrail_code": response.guardrail.code.value,
            "target_module": response.handoff.target_module.value,
            "matched_scheme_id": response.handoff.matched_scheme_id,
            "resolution_engine": response.resolution_engine,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if not self.using_mock:
            self._mongo.db["intent_query_logs"].insert_one(dict(entry))
        else:
            self._mem_logs.append(entry)

    def get_user_intent_history(self, user_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Return most recent PII-scrubbed intent queries for `user_id`."""
        if not self.using_mock:
            cursor = (
                self._mongo.db["intent_query_logs"]
                .find({"user_id": user_id}, {"_id": 0})
                .sort("created_at", -1)
                .limit(limit)
            )
            return list(cursor)
        filtered = [row for row in self._mem_logs if row.get("user_id") == user_id]
        return list(reversed(filtered))[:limit]
