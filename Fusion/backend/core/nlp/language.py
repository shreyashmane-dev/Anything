"""
FUSION-AI — Multilingual Understanding & Language Detection (Phase 4)
Accurately detects English, Marathi, and Hindi from native Devanagari and transliterated roman text.
Preserves Unicode integrity and original user prompt.
"""

from typing import Literal
import re

LanguageCode = Literal["en", "mr", "hi"]

# Common Marathi markers (Devanagari)
MARATHI_DEVANAGARI_TOKENS = {
    "आहे", "आहेत", "करा", "उघडा", "बंद", "दाखवा", "लक्षात", "ठेवा", "कसे", "काय",
    "नाही", "नको", "माहिती", "सांगा", "काम", "मागील", "आजचे", "वेळापत्रक", "स्मरणपत्र",
    "नोंदवा", "जोडा", "शोधा", "पुढील", "कॅल्क्युलेटर", "वाचा", "हटवा", "टाका",
}

# Common Hindi markers (Devanagari)
HINDI_DEVANAGARI_TOKENS = {
    "है", "हैं", "करो", "करें", "खोलो", "बंद", "दिखाओ", "याद", "रखो", "रखना",
    "कैसा", "कैसे", "क्या", "नहीं", "मत", "जानकारी", "बताओ", "कार्य", "पिछला",
    "शेड्यूल", "रिमाइंडर", "बनाओ", "लिखो", "खोजो", "अगला", "कैलकुलेटर", "पढ़ो", "हटाओ",
}

# Common Marathi transliteration markers (Roman script)
MARATHI_ROMAN_TOKENS = {
    "ughada", "dakhva", "ahe", "ahet", "kara", "lakshat", "theva", "kiti",
    "kay", "nako", "mahit", "shodh", "aajche", "aaj che", "udya", "sandhyakali",
    "sakali", "kam", "kama", "madhe", "band", "vacha",
}

# Common Hindi transliteration markers (Roman script)
HINDI_ROMAN_TOKENS = {
    "kholo", "dikhao", "hai", "hain", "karo", "yaad", "rakho", "rakhna",
    "kya", "nahi", "nahin", "mat", "batao", "pucho", "aaj ka", "kal", "shaam",
    "subah", "kaam", "mein", "band", "padho",
}


def detect_language(text: str, default: LanguageCode = "en") -> LanguageCode:
    """
    Detects whether text is English, Marathi, or Hindi.
    Evaluates Devanagari script markers first, then checks transliterated tokens.
    """
    if not text or not text.strip():
        return default

    clean = text.strip()
    words = set(re.findall(r"[\w\u0900-\u097F]+", clean.lower()))

    # 1. Check for Devanagari characters
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", clean))
    if has_devanagari:
        mr_matches = len(words.intersection(MARATHI_DEVANAGARI_TOKENS))
        hi_matches = len(words.intersection(HINDI_DEVANAGARI_TOKENS))

        # Check for specific characteristic letters/ligatures (e.g. ळ in Marathi)
        if "ळ" in clean:
            return "mr"

        if mr_matches > hi_matches:
            return "mr"
        elif hi_matches > mr_matches:
            return "hi"
        else:
            # Fallback based on default or slight edge
            return "mr" if mr_matches > 0 else ("hi" if hi_matches > 0 else default)

    # 2. Check for Romanized / Transliterated Hindi and Marathi
    clean_lower = f" {clean.lower()} "
    mr_score = 0
    hi_score = 0

    for token in MARATHI_ROMAN_TOKENS:
        if f" {token} " in clean_lower or token in words:
            mr_score += 1

    for token in HINDI_ROMAN_TOKENS:
        if f" {token} " in clean_lower or token in words:
            hi_score += 1

    if mr_score > hi_score and mr_score > 0:
        return "mr"
    elif hi_score > mr_score and hi_score > 0:
        return "hi"

    return default

