"""
Step 2 Verification Suite — Multilingual Intent Lexicon & 3-Tier Semantic Embedding Matcher.

Covers:
  - Exact intent classification for all 5 citizen intents across English, Hinglish, Hindi, Marathi
  - Crucial disambiguation: "I don't have voter ID. Start with my voter ID" -> START_APPLICATION + nvsp-voter-id
  - Crucial disambiguation: "What documents are needed for NSP scholarship?" -> SCHEME_QNA (not DOCUMENT_VAULT_QUERY)
  - Misspelled Indian Hinglish phonetic queries ("votar card", "skolarship", "vishwakrma", "kisaan samman")
  - Ambiguous / underspecified query -> CLARIFICATION_NEEDED
  - Local model directory auto-discovery check (`_discover_local_model_dir`)
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.integrations.mongodb import DECLARATIVE_SCHEMES
from app.intent.constants import IntentType
from app.intent.embedding_matcher import SemanticSchemeMatcher, _discover_local_model_dir
from app.intent.lexicon import score_lexical_intents


class TestStep2LexiconAndEmbeddings(unittest.TestCase):
    def setUp(self) -> None:
        self.matcher = SemanticSchemeMatcher()

    def test_all_five_citizen_intents_across_indian_languages(self) -> None:
        cases = [
            ("I don't have voter ID. Start with my voter ID", IntentType.START_APPLICATION),
            ("Mera PM-Kisan form bharo abhi", IntentType.START_APPLICATION),
            ("मला शेतकरी योजनेचा फॉर्म भरायचा आहे", IntentType.START_APPLICATION),
            ("Where is my pending scholarship application status?", IntentType.PENDING_SCHEMES_STATUS),
            ("Mera PM-Kisan form kahan tak pahuncha?", IntentType.PENDING_SCHEMES_STATUS),
            ("मेरा आवेदन कहाँ तक पहुंचा, स्टेटस क्या है?", IntentType.PENDING_SCHEMES_STATUS),
            ("What schemes am I eligible for?", IntentType.CHECK_ELIGIBILITY),
            ("Mujhe kaunsi sarkari yojana milegi?", IntentType.CHECK_ELIGIBILITY),
            ("What documents are required for NSP scholarship?", IntentType.SCHEME_QNA),
            ("PM Vishwakarma yojana kya hai aur kitna loan milta hai?", IntentType.SCHEME_QNA),
            ("What documents do I have uploaded in my vault?", IntentType.DOCUMENT_VAULT_QUERY),
            ("Mere kaunse kagaz save hain?", IntentType.DOCUMENT_VAULT_QUERY),
        ]
        for query, expected_intent in cases:
            intent, conf, signals = score_lexical_intents(query)
            self.assertEqual(intent, expected_intent, f"Failed for query: {query!r} (got {intent}, signals={signals})")
            self.assertGreaterEqual(conf, 0.62)

    def test_underspecified_query_triggers_clarification(self) -> None:
        intent, conf, _ = score_lexical_intents("voter card")
        self.assertEqual(intent, IntentType.CLARIFICATION_NEEDED)
        self.assertLess(conf, 0.62)

    def test_semantic_matcher_resolves_exact_indic_and_misspelled_hinglish_schemes(self) -> None:
        # Include a dynamically scraped scheme alongside DECLARATIVE_SCHEMES to verify zero-code extensibility
        catalog = list(DECLARATIVE_SCHEMES) + [
            {
                "scheme_id": "pm-vishwakarma",
                "name": "PM Vishwakarma Kaushal Samman Yojana",
                "short_name": "PM Vishwakarma",
                "category": "Artisan & MSME",
                "department": "Ministry of MSME",
                "description": "Collateral-free credit and toolkit support for weavers, carpenters, tailors, and traditional artisans.",
                "benefits": ["Rs 15,000 toolkit grant", "Collateral-free loan up to Rs 3,00,000"],
            }
        ]
        queries = [
            ("I don't have voter ID, start with my voter ID", "nvsp-voter-id"),
            ("Make myvotar card election epic registration", "nvsp-voter-id"),
            ("मुझे मतदाता पहचान पत्र बनवाना है", "nvsp-voter-id"),
            ("Need btech engineering skolarship for college tuition", "nsp-scholarship"),
            ("मला शेतकरी सन्मान निधी ६००० पाहिजे", "pm-kisan"),
            ("kisaan samman farming land subsidy", "pm-kisan"),
            ("bunkar weaver silai vishwakrma artisan loan", "pm-vishwakarma"),
        ]
        for query, expected_scheme_id in queries:
            ranked = self.matcher.rank_schemes(query, catalog, top_k=2)
            self.assertTrue(len(ranked) >= 1, f"Expected at least 1 match for {query!r}")
            self.assertEqual(
                ranked[0].scheme_id,
                expected_scheme_id,
                f"Top match mismatch for {query!r}: got {ranked[0].scheme_id} ({ranked[0].similarity_score})",
            )

    def test_local_model_directory_auto_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            self.assertIsNone(_discover_local_model_dir(tmp_path))

            sub = tmp_path / "bge-small-en-v1.5"
            sub.mkdir(parents=True)
            (sub / "config.json").write_text('{"model_type": "bert"}', encoding="utf-8")

            discovered = _discover_local_model_dir(tmp_path)
            self.assertEqual(discovered, sub)


if __name__ == "__main__":
    unittest.main()
