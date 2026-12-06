"""
Sahayak AI Engine — Multilingual Intent Lexicon & Indian Scheme Alias Scorer.

Branch:
    feature/discovery-query-intent

Responsibility:
    Provides deterministic, transparent scoring of citizen intent signals across
    English, Hinglish, Hindi (Devanagari), and Marathi, alongside Indian scheme
    synonym/alias normalization so colloquial phrases ("chunav card", "shetkari",
    "chhatravritti", "start with my voter ID") map accurately before/alongside LLM calls.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from app.intent.constants import IntentType

# ── Weighted Regex Triggers per Canonical Intent ────────────────────────────
# Higher weights handle multi-word high-precision phrases (e.g. "start with my",
# "documents required for") so they beat generic single-word overlaps.

INTENT_PATTERNS: Dict[IntentType, List[Tuple[re.Pattern[str], float, str]]] = {
    IntentType.START_APPLICATION: [
        (re.compile(r"(?i)\b(start\s+(with\s+)?(my\s+)?|apply\s+(for|now|to|kar\s*do)|fill\s+(out\s+)?(my\s+)?(form|application)|make\s+my|create\s+my|register\s+(me\s+)?for)\b"), 3.4, "explicit_start_phrase"),
        (re.compile(r"(?i)\b(i\s+don'?t\s+have\s+(a\s+)?(voter\s*id|voter\s*card|pan|ayushman|ration\s*card))\b"), 2.4, "missing_id_onboarding"),
        (re.compile(r"(?i)\b(form\s+bhar(o|na|\s*do)|apply\s+kar(o|na|\s*do)|shuru\s+kar(o|\s*do)|banwana\s+hai|nikalwana\s+hai)\b"), 3.4, "hinglish_apply_phrase"),
        (re.compile(r"(?:आवेदन\s+करना|आवेदन\s+शुरू|फॉर्म\s+भरो|फॉर्म\s+भरना|बनवाना\s+है|अर्ज\s+करायचा|फॉर्म\s+भरायचा|काढायचे\s+आहे)"), 3.5, "indic_apply_phrase"),
        (re.compile(r"(?i)\b(apply|enroll|register)\b"), 1.6, "apply_verb"),
    ],
    IntentType.PENDING_SCHEMES_STATUS: [
        (re.compile(r"(?i)\b(pending\s+(schemes?|applications?|forms?)|application\s+status|status\s+process|where\s+is\s+my\s+(application|form|scheme|status)|track\s+my)\b"), 3.6, "explicit_status_phrase"),
        (re.compile(r"(?i)\b(kahan\s+tak\s+pahuncha|mera\s+(status|form|application)\s+kya|kab\s+tak\s+aayega|pending\s+dikhao|track\s+karo)\b"), 3.5, "hinglish_status_phrase"),
        (re.compile(r"(?:मेरा\s+आवेदन\s+कहाँ|स्टेटस\s+क्या|पेंडिंग|लंबित\s+योजना|माझा\s+अर्ज\s+कुठे|स्थिती\s+काय)"), 3.6, "indic_status_phrase"),
        (re.compile(r"(?i)\b(pending|status|tracking|submitted\s+applications?|arn)\b"), 1.9, "status_keyword"),
    ],
    IntentType.CHECK_ELIGIBILITY: [
        (re.compile(r"(?i)\b(what\s+(schemes?\s+)?am\s+i\s+eligible\s+for|check\s+(my\s+)?eligibility|schemes?\s+for\s+me|which\s+schemes?\s+(can\s+i\s+get|do\s+i\s+qualify)|recommend\s+schemes?|suggest\s+schemes?)\b"), 3.6, "explicit_eligibility_phrase"),
        (re.compile(r"(?i)\b(mujhe\s+kaun\s*si\s+(sarkari\s+)?yojana\s+milegi|mera\s+eligibility|main\s+kis\s+yojana\s+ke\s+liye\s+patra|kya\s+mujhe\s+milega)\b"), 3.6, "hinglish_eligibility_phrase"),
        (re.compile(r"(?:मुझे\s+कौन\s*सी\s+योजना|पात्र\s+हूँ|मेरी\s+पात्रता|मला\s+कोणत्या\s+योजना\s+मिळतील|पात्रता\s+तपासा)"), 3.6, "indic_eligibility_phrase"),
        (re.compile(r"(?i)\b(eligible|eligibility|qualify|beneficiary\s+match|patrata)\b"), 1.9, "eligibility_keyword"),
    ],
    IntentType.DOCUMENT_VAULT_QUERY: [
        (re.compile(r"(?i)\b(what\s+documents?\s+do\s+i\s+have|my\s+(saved|uploaded|verified)\s+documents?|is\s+my\s+.{2,25}\s+(uploaded|saved|verified)|show\s+my\s+(vault|documents?))\b"), 3.6, "explicit_vault_phrase"),
        (re.compile(r"(?i)\b(mere\s+.{0,35}(documents?|kagaz|vault).{0,25}(upload|save|hain?)|mera\s+.{2,20}\s+upload\s+hai\s+kya|digilocker\s+mein\s+kya\s+hai)\b"), 3.6, "hinglish_vault_phrase"),
        (re.compile(r"(?:मेरे\s+दस्तावेज|कौन\s+से\s+कागज\s+अपलोड|माझी\s+कागदपत्रे\s+दाखवा)"), 3.6, "indic_vault_phrase"),
    ],
    IntentType.SCHEME_QNA: [
        (re.compile(r"(?i)\b(what\s+(documents?|papers?)\s+(are\s+)?(required|needed)\s+for|what\s+is\s+the\s+(benefit|limit|deadline|criteria)\s+of|how\s+does\s+.{2,30}\s+work|tell\s+me\s+about|explain)\b"), 3.4, "explicit_qna_phrase"),
        (re.compile(r"(?i)\b(kaunse\s+(kagaz|documents?)\s+chahiye|kitna\s+(paisa|loan|subsidy)\s+milta\s+hai|yojana\s+kya\s+hai|kैसे\s+kaam\s+karta)\b"), 3.4, "hinglish_qna_phrase"),
        (re.compile(r"(?:योजना\s+क्या\s+है|कौन\s+से\s+दस्तावेज\s+चाहिए|कितना\s+लाभ\s+मिलता|योजना\s+काय\s+आहे|कोणती\s+कागदपत्रे\s+लागतात)"), 3.5, "indic_qna_phrase"),
        (re.compile(r"(?i)^(what|how|when|who|why|which)\b"), 1.1, "question_starter"),
    ],
}


# ── Indian Scheme Colloquial & Multilingual Alias Map ───────────────────────
SCHEME_ALIASES: Dict[str, List[str]] = {
    "nvsp-voter-id": [
        "voter id",
        "voter card",
        "voting card",
        "nvsp",
        "form 6",
        "epic",
        "e-epic",
        "election card",
        "chunav card",
        "matdaan card",
        "new voter",
        "मतदाता पहचान पत्र",
        "वोटर आईडी",
        "मतदान कार्ड",
    ],
    "nsp-scholarship": [
        "nsp",
        "national scholarship",
        "student scholarship",
        "post matric scholarship",
        "post-matric",
        "b.tech scholarship",
        "btech scholarship",
        "engineering scholarship",
        "college scholarship",
        "tuition fee waiver",
        "chhatravritti",
        "vidyarthi scholarship",
        "छात्रवृत्ति",
        "स्कॉलरशिप",
        "शिष्यवृत्ती",
    ],
    "pm-kisan": [
        "pm kisan",
        "pm-kisan",
        "kisan samman",
        "kisan samman nidhi",
        "6000",
        "farmer installment",
        "farmer scheme",
        "kisaan",
        "kheti yojana",
        "shetkari sanman",
        "shetkari yojana",
        "पीएम किसान",
        "किसान सम्मान निधि",
        "किसान",
        "शेतकरी योजना",
        "शेतकरी सन्मान",
        "शेतकरी",
    ],
    "pm-vishwakarma": [
        "pm vishwakarma",
        "vishwakarma",
        "artisan scheme",
        "weaver scheme",
        "carpenter loan",
        "tailor machine",
        "silai machine",
        "bunkar",
        "karigar",
        "craftsman loan",
        "toolkit grant",
        "पीएम विश्वकर्मा",
        "विश्वकर्मा योजना",
        "बुनकर",
        "कारीगर",
    ],
}


def score_lexical_intents(query: str) -> Tuple[IntentType, float, List[str]]:
    """
    Score `query` deterministically against multilingual intent patterns.

    Returns:
        (best_intent, confidence_0_to_1, matched_signal_labels)
    """
    scores: Dict[IntentType, float] = {intent: 0.0 for intent in INTENT_PATTERNS}
    matched_signals: Dict[IntentType, List[str]] = {intent: [] for intent in INTENT_PATTERNS}

    for intent, rules in INTENT_PATTERNS.items():
        for pattern, weight, label in rules:
            if pattern.search(query):
                scores[intent] += weight
                matched_signals[intent].append(label)

    # Disambiguation rule: "I don't have voter ID. Start with my voter ID" -> START_APPLICATION wins cleanly
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_intent, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0

    if best_score <= 0.0:
        return IntentType.CLARIFICATION_NEEDED, 0.35, []

    margin = best_score - second_score
    # Convert raw score + margin into calibrated [0.50, 0.96] confidence
    raw_conf = min(0.96, 0.52 + (best_score * 0.11) + (margin * 0.04))
    if best_score < 1.5:
        raw_conf = min(raw_conf, 0.60)

    return best_intent, round(raw_conf, 3), matched_signals[best_intent]


def match_scheme_aliases(query: str) -> Optional[Tuple[str, float]]:
    """
    Fast exact/substring alias lookup for Indian scheme names across English/Hindi/Marathi/Hinglish.
    Returns `(scheme_id, score)` if matched, else None.
    """
    q_norm = re.sub(r"\s+", " ", query.lower()).strip()
    best_scheme: Optional[str] = None
    best_len = 0

    for scheme_id, aliases in SCHEME_ALIASES.items():
        for alias in aliases:
            alias_low = alias.lower()
            if len(alias_low) <= 4 and alias_low.isascii():
                hit = bool(re.search(rf"\b{re.escape(alias_low)}\b", q_norm))
            else:
                hit = alias_low in q_norm
            if hit and len(alias_low) > best_len:
                best_scheme = scheme_id
                best_len = len(alias_low)

    if best_scheme:
        score = min(0.99, 0.84 + min(best_len, 20) * 0.006)
        return best_scheme, round(score, 3)
    return None
