"""
Sahayak AI Engine — Standalone CLI Test Runner for 2-Agent Pipeline.

Usage:
    python scripts/test_agents.py

Description:
    1. Connects to MongoDB at mongodb://localhost:27017 (or in-memory fallback).
    2. Seeds 3 citizen profiles (Male Farmer, Female Artisan, Teenage Student).
    3. Runs the 2-Agent Communication Pipeline for each user.
    4. Prints clean, formatted JSON summary outputs showing priority scheme recommendations.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure app package is on path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.agents.sahayak_agents import run_sahayak_two_agent_pipeline
from app.integrations.mongodb import get_mongo_manager


def main() -> None:
    print("\n=======================================================")
    print("      SAHAYAK AI ENGINE -- 2-AGENT TEST RUNNER          ")
    print("=======================================================\n")

    mongo = get_mongo_manager()

    # Step 1: Seed MongoDB
    print("[STEP 1] Seeding MongoDB with 3 Test Citizen Profiles...")
    seed_result = mongo.seed_database()
    print(f"-> {seed_result['message']}")
    print(f"-> Database Name: '{mongo.db_name}'")
    print(f"-> Storage Mode: {'MongoDB Localhost' if not seed_result['mock_mode'] else 'In-Memory Fallback'}\n")

    users = mongo.get_all_users()
    print(f"[STEP 2] Executing 2-Agent Communication Pipeline on {len(users)} Citizen Profiles:\n")

    for i, user in enumerate(users, start=1):
        user_id = user["user_id"]
        name = user["name"]
        occupation = user["occupation"]

        print(f"-------------------------------------------------------")
        print(f" Profile #{i}: {name} (ID: {user_id})")
        print(f" Occupation : {occupation}")
        print(f" Documents  : {len(user.get('documents', []))} Verified Files")
        print(f"-------------------------------------------------------")

        # Run 2-Agent pipeline
        eval_output = run_sahayak_two_agent_pipeline(user)

        print("\n--- AGENT HANDOFF LOG ---")
        for log_entry in eval_output.agent_handoff_log:
            print(f"  * {log_entry}")

        print("\n--- CONCISE SUMMARY ---")
        print(f"  {eval_output.concise_summary}")

        print(f"\n--- TOP ELIGIBLE SCHEMES & BENEFITS ({eval_output.eligible_schemes_count} Eligible) ---")
        for item in eval_output.top_recommended_schemes:
            print(f"  [*] {item.scheme_name} ({item.category})")
            print(f"      - Priority   : {item.priority_level} (Match Score: {item.eligibility_score}%)")
            print(f"      - Key Benefit: {item.key_benefit}")
            print(f"      - Rationale  : {item.rationale}")
            print(f"      - Docs Needed: {', '.join(item.required_documents)}")
            print()

    print("=======================================================")
    print("       ALL 3 USER EVALUATIONS COMPLETED SUCCESSFULLY!   ")
    print("=======================================================\n")


if __name__ == "__main__":
    main()
