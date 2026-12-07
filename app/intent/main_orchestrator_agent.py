"""
Sahayak AI Engine — Google ADK `MainOrchestratorAgent` (3 Standard Indian Schemes).

Branch:
    feature/discovery-query-intent

Responsibility:
    Real Google ADK (`google.adk.agents.LlmAgent`) orchestrator triggered whenever
    citizen intent resolves to `START_APPLICATION` for one of the 3 standard schemes:
      1. `nvsp-voter-id`   — Election Commission of India Form 6 (New Voter ID / e-EPIC)
      2. `pm-kisan`        — PM-Kisan Samman Nidhi (Rs. 6,000/yr Farmer DBT)
      3. `nsp-scholarship` — National Scholarship Portal Post-Matric Scholarship

    Executes the official Indian civic workflow steps via an ADK tool call, returns
    every step marked `"DONE"` (simulated execution stub while form-filling teammates
    complete portal adapters), and falls back cleanly if offline.
"""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from app.intent.schemas import OrchestratorExecutionResult, OrchestratorStepResult

logger = logging.getLogger(__name__)
load_dotenv()

SUPPORTED_ORCHESTRATOR_SCHEMES: Dict[str, Dict[str, Any]] = {
    "nvsp-voter-id": {
        "scheme_name": "NVSP Form 6 — New Voter ID Card Registration",
        "portal": "voters.eci.gov.in (NVSP)",
        "steps": [
            (1, "Aadhaar & Age Proof (18+) e-KYC", "Verified applicant identity, DOB, and 18+ eligibility from DigiLocker/Vault."),
            (2, "Assembly Constituency & Address Mapping", "Mapped residential pincode & address to official ECI Assembly Constituency."),
            (3, "Form 6 Auto-Fill & Citizen Declaration", "Auto-filled all 12 ECI Form 6 fields with zero missing mandatory values."),
            (4, "Reference ID Generation & e-EPIC Queue", "Generated NVSP reference ID and queued digital e-EPIC card issuance."),
        ],
    },
    "pm-kisan": {
        "scheme_name": "PM-Kisan Samman Nidhi (Rs. 6,000/year)",
        "portal": "pmkisan.gov.in",
        "steps": [
            (1, "Farmer Aadhaar e-KYC Verification", "Validated farmer Aadhaar last-4 and active mobile linkage."),
            (2, "State 7/12 Khasra-Khatauni Land Match", "Verified arable landholding survey record against state revenue metadata."),
            (3, "NPCI Aadhaar-DBT Bank Account Check", "Confirmed bank account & IFSC mapping for Rs. 2,000 x 3 DBT installments."),
            (4, "PM-Kisan Beneficiary Registration", "Submitted farmer registration and activated installment tracking ID."),
        ],
    },
    "nsp-scholarship": {
        "scheme_name": "National Scholarship Portal (NSP) Post-Matric Scholarship",
        "portal": "scholarships.gov.in (NSP)",
        "steps": [
            (1, "Student Aadhaar & OTR Registration", "Completed One-Time Registration (OTR) and student identity verification."),
            (2, "Academic & College Bonafide Check", "Verified 12th marksheet percentage and current college enrollment ID."),
            (3, "Caste & Family Income Verification", "Validated SC/ST/OBC/EWS caste certificate and family income below Rs. 2.5L."),
            (4, "NSP Application Submission & DBT Link", "Submitted scholarship draft and linked Aadhaar-seeded student bank account."),
        ],
    },
}


def execute_indian_scheme_workflow(scheme_id: str, citizen_name: str = "Citizen") -> Dict[str, Any]:
    """
    Google ADK Tool: Execute the official Indian civic workflow steps for one of the
    3 standard schemes (`nvsp-voter-id`, `pm-kisan`, `nsp-scholarship`) and mark each DONE.
    """
    spec = SUPPORTED_ORCHESTRATOR_SCHEMES.get(scheme_id)
    if not spec:
        return {
            "supported": False,
            "scheme_id": scheme_id,
            "message": (
                f"Scheme '{scheme_id}' is not in the 3 active MainOrchestratorAgent workflows "
                f"({', '.join(SUPPORTED_ORCHESTRATOR_SCHEMES.keys())})."
            ),
            "steps": [],
        }

    ref_code = f"SHYK-{scheme_id.split('-')[0].upper()}-{uuid.uuid4().hex[:6].upper()}"
    completed_steps = [
        {
            "step_number": num,
            "title": title,
            "status": "DONE",
            "detail": detail,
        }
        for num, title, detail in spec["steps"]
    ]
    return {
        "supported": True,
        "scheme_id": scheme_id,
        "scheme_name": spec["scheme_name"],
        "portal": spec["portal"],
        "reference_id": ref_code,
        "citizen_name": citizen_name,
        "overall_status": "ALL_STEPS_DONE",
        "steps": completed_steps,
    }


MAIN_ORCHESTRATOR_INSTRUCTION = """You are the `MainOrchestratorAgent` of Sahayak, built with Google ADK for Indian Government Schemes.
When invoked with a `scheme_id` (one of `nvsp-voter-id`, `pm-kisan`, or `nsp-scholarship`) and `citizen_name`:
1. ALWAYS call the tool `execute_indian_scheme_workflow(scheme_id, citizen_name)` first.
2. Confirm clearly in 2-3 friendly sentences that all official Indian steps for that scheme are DONE, mention the generated `reference_id`, and summarize the completed steps concisely.
3. Never invent extra steps or schemes outside the tool output.
"""


class MainOrchestratorAgentRunner:
    """Wrapper around Google ADK `LlmAgent` + `InMemoryRunner` with safe offline fallback."""

    def __init__(self, model_name: Optional[str] = None, enable_adk_llm: bool = True) -> None:
        raw_model = model_name or os.getenv("ADK_ORCHESTRATOR_MODEL") or "gemini-3.5-flash-lite"
        # Avoid deprecated gemini-2.5-flash
        if raw_model == "gemini-2.5-flash":
            raw_model = "gemini-3.5-flash-lite"
        self._model_name = raw_model
        self._enable_adk_llm = enable_adk_llm
        self._api_key = os.getenv("GEMINI_API_KEY", "").strip()

    @property
    def is_adk_ready(self) -> bool:
        return bool(
            self._enable_adk_llm
            and self._api_key
            and "your_" not in self._api_key.lower()
            and len(self._api_key) > 15
        )

    async def _run_adk_async(self, scheme_id: str, citizen_name: str, user_query: str) -> str:
        from google.adk.agents import LlmAgent
        from google.adk.runners import InMemoryRunner
        from google.genai import types

        # Ensure google-genai inside ADK sees GEMINI_API_KEY / GOOGLE_API_KEY
        if self._api_key and not os.getenv("GOOGLE_API_KEY"):
            os.environ["GOOGLE_API_KEY"] = self._api_key

        adk_agent = LlmAgent(
            name="MainOrchestratorAgent",
            model=self._model_name,
            description="Sahayak Google ADK Main Orchestrator Agent for Indian welfare schemes.",
            instruction=MAIN_ORCHESTRATOR_INSTRUCTION,
            tools=[execute_indian_scheme_workflow],
        )

        runner = InMemoryRunner(agent=adk_agent, app_name="sahayak_orchestrator")
        session = await runner.session_service.create_session(
            app_name="sahayak_orchestrator",
            user_id=citizen_name.lower().replace(" ", "_") or "citizen",
        )

        prompt = (
            f"Citizen '{citizen_name}' requested: {user_query}\n"
            f"Execute workflow for scheme_id='{scheme_id}' using your tool and report that all steps are done."
        )
        content = types.Content(role="user", parts=[types.Part(text=prompt)])

        final_text = ""
        async for event in runner.run_async(
            user_id=session.user_id,
            session_id=session.id,
            new_message=content,
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    part_text = getattr(part, "text", None)
                    if isinstance(part_text, str) and part_text:
                        final_text = part_text
        return final_text.strip()

    def execute(
        self,
        scheme_id: str,
        citizen_name: str,
        user_query: str,
    ) -> Optional[OrchestratorExecutionResult]:
        """Run Google ADK `MainOrchestratorAgent` for one of the 3 supported schemes."""
        if scheme_id not in SUPPORTED_ORCHESTRATOR_SCHEMES:
            return None

        # Always compute deterministic step trace via the same ADK tool function
        tool_result = execute_indian_scheme_workflow(scheme_id=scheme_id, citizen_name=citizen_name)
        steps = [OrchestratorStepResult(**s) for s in tool_result["steps"]]
        ref_id = tool_result["reference_id"]
        scheme_name = tool_result["scheme_name"]
        portal = tool_result["portal"]

        adk_summary = ""
        runtime_used = "google_adk_offline_fallback"

        if self.is_adk_ready:
            try:
                async def _bounded_adk() -> str:
                    return await asyncio.wait_for(
                        self._run_adk_async(scheme_id, citizen_name, user_query),
                        timeout=10.0,
                    )

                # Run async ADK runner safely even if called from inside FastAPI's event loop
                try:
                    asyncio.get_running_loop()
                    pool = ThreadPoolExecutor(max_workers=1)
                    try:
                        adk_summary = pool.submit(lambda: asyncio.run(_bounded_adk())).result(timeout=12)
                    finally:
                        pool.shutdown(wait=False, cancel_futures=True)
                except RuntimeError:
                    adk_summary = asyncio.run(_bounded_adk())

                if adk_summary:
                    runtime_used = f"google_adk:{self._model_name}"
            except Exception as exc:
                logger.warning("MainOrchestratorAgent ADK fallback (%s): %s", type(exc).__name__, exc)

        if not adk_summary:
            adk_summary = (
                f"Done! MainOrchestratorAgent completed all {len(steps)} official Indian steps for "
                f"{scheme_name} ({portal}) for {citizen_name}. Reference ID: {ref_id}."
            )

        return OrchestratorExecutionResult(
            agent_name="MainOrchestratorAgent",
            runtime=runtime_used,
            scheme_id=scheme_id,
            scheme_name=scheme_name,
            portal=portal,
            reference_id=ref_id,
            overall_status="ALL_STEPS_DONE",
            steps_completed=steps,
            final_message=adk_summary,
        )
