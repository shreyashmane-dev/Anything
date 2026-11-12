"""
FUSION-AI — Entity and Parameter Extraction Subsystem (Phase 4)
Extracts applications, file paths, dates, negation, cancellations, and corrections.
Adheres strictly to truthfulness: never invents missing entity values.
"""

from typing import Any, Dict, List, Optional, Tuple
import re

from backend.core.nlp.taxonomy import lookup_canonical_app, KNOWN_APPLICATIONS


def extract_app_entity(text: str) -> Optional[Tuple[str, str, float]]:
    """
    Identifies application entities mentioned in natural language requests.
    Returns (canonical_name, raw_match, confidence) or None.
    """
    clean = text.strip()

    # 1. Direct lookup against known catalog
    app_res = lookup_canonical_app(clean)
    if app_res:
        return app_res

    # 2. Extract after action verbs: "open <app>", "launch <app>", "close <app>"
    verb_patterns = [
        r"(?:open|launch|start|run|close|terminate|kill|check)\s+([a-zA-Z0-9_\-\.\s]+?)(?:\s+(?:app|application|please|now)|\.|\?|$)",
        r"(?:खोलो|शुरू\s+करो|बंद\s+करो)\s+([a-zA-Z0-9_\-\.\s\u0900-\u097F]+)",
        r"([a-zA-Z0-9_\-\.\s\u0900-\u097F]+?)\s+(?:उघडा|सुरू\s+करा|बंद\s+करा|खोलो|शुरू\s+करो|बंद\s+करो)",
    ]

    for pat in verb_patterns:
        m = re.search(pat, clean, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip()
            # Verify candidate against application lookup
            found = lookup_canonical_app(candidate)
            if found:
                return found
            # If not in catalog, but candidate is a specific target name (not generic filler words)
            cand_lower = candidate.lower()
            if cand_lower not in ("", "app", "the app", "application", "the application", "file", "the file", "program", "it", "that", "this"):
                # Clean up punctuation
                clean_cand = re.sub(r"[\.\!\?,]$", "", candidate).strip()
                if clean_cand:
                    return clean_cand, clean_cand, 0.75

    # 3. Check for any word in text that matches known aliases
    words = re.findall(r"[a-zA-Z0-9_\-\u0900-\u097F]+", clean.lower())
    for w in words:
        found = lookup_canonical_app(w)
        if found:
            return found

    return None


def extract_file_path(text: str) -> Optional[str]:
    """
    Extracts filename or relative path inside user directives.
    e.g. "read report.txt", "delete logs/app.log", "save to notes.md"
    """
    # Pattern for filenames with extensions
    file_pattern = re.compile(r"\b([a-zA-Z0-9_\-\/\\]+\.[a-zA-Z0-9]{1,5})\b")
    m = file_pattern.search(text)
    if m:
        return m.group(1).strip()
    return None


def extract_due_date(text: str) -> Optional[str]:
    """
    Extracts temporal expressions for tasks and reminders.
    Supports English, Marathi, and Hindi expressions.
    """
    clean_lower = text.lower()

    # English patterns
    temporal_en = [
        (r"\b(?:tomorrow|tmrw)\s+at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", None),
        (r"\b(?:today|tonight)\s+at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", None),
        (r"\b(?:tomorrow|tmrw)\b", "tomorrow"),
        (r"\b(?:today|tonight)\b", "today"),
        (r"\b(?:yesterday)\b", "yesterday"),
        (r"\bnext\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|week)\b", None),
        (r"\bat\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", None),  # Specific time
        (r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", None),
        (r"\b(?:in|after)\s+(?:\d+|a|an|one|two|three|four|five|ten|fifteen|twenty|thirty|half)\s+(?:second|seconds|sec|secs|minute|minutes|min|mins|hour|hours|hr|hrs|day|days)\b", None),
    ]
    for pat, norm in temporal_en:
        m = re.search(pat, clean_lower)
        if m:
            return norm or m.group(0).strip()

    # Marathi patterns
    if re.search(r"\b(?:उद्या)\b", clean_lower):
        return "tomorrow"
    if re.search(r"\b(?:आज|आजच्या दिवशी)\b", clean_lower):
        return "today"
    if re.search(r"\b(?:पुढील\s+आठवड्यात)\b", clean_lower):
        return "next week"

    # Hindi patterns
    if re.search(r"\b(?:कल)\b", clean_lower):
        return "tomorrow"
    if re.search(r"\b(?:आज)\b", clean_lower):
        return "today"
    if re.search(r"\b(?:अगले\s+हफ्ते)\b", clean_lower):
        return "next week"

    return None


def extract_recurrence(text: str) -> Tuple[str, Dict[str, Any]]:
    """
    Extracts recurrence frequency and rules from natural language directives.
    Returns (recurrence_type, recurrence_rule_dict).
    e.g. "every Monday" -> ("weekly", {"days_of_week": ["MON"]})
         "daily" or "every day" -> ("daily", {"interval": 1})
         "every weekday" -> ("weekdays", {})
         "every month" -> ("monthly", {})
    """
    clean_lower = text.lower()

    # Day of week mappings
    dow_patterns = [
        (r"\b(?:every|each)\s+monday\b|\bदर\s+सोमवारी\b|\bहर\s+सोमवार\b", "MON"),
        (r"\b(?:every|each)\s+tuesday\b|\bदर\s+मंगळवारी\b|\bहर\s+मंगलवार\b", "TUE"),
        (r"\b(?:every|each)\s+wednesday\b|\bदर\s+बुधवारी\b|\bहर\s+बुधवार\b", "WED"),
        (r"\b(?:every|each)\s+thursday\b|\bदर\s+गुरुवारी\b|\bहर\s+गुरुवार\b", "THU"),
        (r"\b(?:every|each)\s+friday\b|\bदर\s+शुक्रवारी\b|\bहर\s+शुक्रवार\b", "FRI"),
        (r"\b(?:every|each)\s+saturday\b|\bदर\s+शनिवारी\b|\bहर\s+शनिवार\b", "SAT"),
        (r"\b(?:every|each)\s+sunday\b|\bदर\s+रविवारी\b|\bहर\s+रविवार\b", "SUN"),
    ]
    for pat, dow in dow_patterns:
        if re.search(pat, clean_lower):
            return "weekly", {"days_of_week": [dow], "interval": 1}

    # Weekdays
    if re.search(r"\b(?:every\s+weekday|on\s+weekdays)\b", clean_lower):
        return "weekdays", {"interval": 1}

    # Daily
    if re.search(r"\b(?:daily|every\s+day|everyday|दररोज|रोज|प्रतिदिन|हर\s+दिन)\b", clean_lower):
        return "daily", {"interval": 1}

    # Weekly generic
    if re.search(r"\b(?:weekly|every\s+week|दर\s+आठवड्याला|हर\s+हफ्ते)\b", clean_lower):
        return "weekly", {"interval": 1}

    # Monthly
    if re.search(r"\b(?:monthly|every\s+month|दर\s+महिन्याला|हर\s+महीने)\b", clean_lower):
        return "monthly", {"interval": 1}

    return "none", {}


def parse_natural_due_date(text: str, tz_name: str = "UTC") -> Optional[str]:
    """
    Resolves natural language dates into an ISO-8601 UTC timestamp.
    Handles 'at 8 PM', 'tomorrow at 9 AM', 'in 30 minutes', etc.
    """
    from datetime import datetime, timedelta, timezone
    from backend.core.scheduling.recurrence import get_zone_info, format_iso_utc

    clean_lower = text.lower()
    tz = get_zone_info(tz_name)
    now_local = datetime.now(timezone.utc).astimezone(tz)

    # 1. "in/after X seconds/minutes/hours/days" (including common number words & half an hour)
    if re.search(r"\b(?:in|after)\s+half\s+(?:an?\s+)?hour\b", clean_lower):
        return format_iso_utc(now_local + timedelta(minutes=30))

    word_nums = {
        "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
        "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45,
    }
    m_in = re.search(
        r"\b(?:in|after)\s+(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|forty-five)\s+(second|seconds|sec|secs|minute|minutes|min|mins|hour|hours|hr|hrs|day|days)\b",
        clean_lower,
    )
    if m_in:
        raw_qty = m_in.group(1).lower()
        qty = int(raw_qty) if raw_qty.isdigit() else word_nums.get(raw_qty, 1)
        unit = m_in.group(2)
        if unit.startswith("sec"):
            target = now_local + timedelta(seconds=qty)
        elif unit.startswith("min"):
            target = now_local + timedelta(minutes=qty)
        elif unit.startswith(("hour", "hr")):
            target = now_local + timedelta(hours=qty)
        else:
            target = now_local + timedelta(days=qty)
        return format_iso_utc(target)

    # 2. Extract time: "at 8 PM", "8:30 AM", "7 AM", "८ वाजता", "7 बजे"
    # Carefully avoid matching bare quantity counts like "buy 2 apples"
    m_time = re.search(
        r"(?:at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?|(\d{1,2})(?::(\d{2}))?\s*(am|pm)|(\d{1,2}):(\d{2})|([0-9\u0966-\u096F]{1,2})\s*(?:वाजता|बजे))",
        clean_lower,
    )
    target_hour = None
    target_min = 0

    if m_time:
        if m_time.group(1):  # at H(:M)? (am/pm)?
            h_str, m_str, ampm = m_time.group(1), m_time.group(2), m_time.group(3)
        elif m_time.group(4):  # H(:M)? am/pm
            h_str, m_str, ampm = m_time.group(4), m_time.group(5), m_time.group(6)
        elif m_time.group(7):  # H:M (24-hour style)
            h_str, m_str, ampm = m_time.group(7), m_time.group(8), None
        else:  # Indic H वाजता/बजे
            h_str, m_str, ampm = m_time.group(9), None, None
            dev_digits = {"०": "0", "१": "1", "२": "2", "३": "3", "४": "4", "५": "5", "६": "6", "७": "7", "८": "8", "९": "9"}
            for dev, asc in dev_digits.items():
                h_str = h_str.replace(dev, asc)

        hour_val = int(h_str)
        min_val = int(m_str or 0)

        if ampm:
            if ampm == "pm" and hour_val < 12:
                hour_val += 12
            elif ampm == "am" and hour_val == 12:
                hour_val = 0
        elif any(w in clean_lower for w in ("evening", "tonight", "night", "संध्याकाळी", "शाम")):
            if hour_val < 12:
                hour_val += 12
        elif any(w in clean_lower for w in ("morning", "सकाळी", "सुबह")):
            if hour_val == 12:
                hour_val = 0

        target_hour = hour_val
        target_min = min_val

    # 3. Determine target date
    target_date = now_local.date()
    if re.search(r"\b(?:tomorrow|tmrw|उद्या|कल)\b", clean_lower):
        target_date = now_local.date() + timedelta(days=1)
    elif target_hour is not None:
        # If time is specified without explicit "tomorrow", check if it already passed today
        tentative = now_local.replace(hour=target_hour, minute=target_min, second=0, microsecond=0)
        if tentative <= now_local:
            target_date = now_local.date() + timedelta(days=1)

    if target_hour is not None:
        target_dt = now_local.replace(
            year=target_date.year,
            month=target_date.month,
            day=target_date.day,
            hour=target_hour,
            minute=target_min,
            second=0,
            microsecond=0,
        )
        return format_iso_utc(target_dt)

    if "tomorrow" in clean_lower:
        target_dt = now_local.replace(
            year=target_date.year,
            month=target_date.month,
            day=target_date.day,
            hour=9,
            minute=0,
            second=0,
            microsecond=0,
        )
        return format_iso_utc(target_dt)

    return None


def extract_negation(text: str) -> bool:
    """
    Detects negation markers across English, Marathi, and Hindi.
    e.g. "Don't open Notepad", "Do not remember that", "कॅल्क्युलेटर उघडू नका", "हे लक्षात ठेवू नका", "यह मत करो".
    """
    clean_lower = text.lower().strip()
    # Strip idiomatic question/conditional clauses ("working or not", "whether or not", "why not", "if not")
    en_candidate = re.sub(r"\b(?:whether\s+or\s+not|or\s+not|why\s+not|if\s+not)\b", " ", clean_lower)

    # English negation patterns
    en_negation = re.compile(r"\b(?:don'?t|do\s+not|never|shouldn'?t|should\s+not|not|won'?t|stop)\b")
    if en_negation.search(en_candidate):
        return True

    # Marathi negation markers
    mr_negation = re.compile(r"(?:\bनका\b|\bनको\b|\bनाही\b|उघडू\s+नका|करू\s+नका|साठवू\s+नका|ठेवू\s+नका|विसरा)")
    if mr_negation.search(clean_lower):
        return True

    # Hindi negation markers
    hi_negation = re.compile(r"(?:\bमत\b|\bनहीं\b|मत\s+खोलो|मत\s+करो|मत\s+रखना|भूल\s+जाओ)")
    if hi_negation.search(clean_lower):
        return True

    return False


def extract_cancellation(text: str) -> bool:
    """
    Detects cancellation directives.
    e.g. "cancel that", "abort", "actually cancel that", "थांबवा", "रद्द करा", "रहने दो".
    """
    clean_lower = text.lower().strip()

    patterns = [
        r"^(?:actually[\s,]+)?(?:cancel|abort|stop|halt|nevermind)(?:\s+that|\s+this|\s+it)?[\.\!\?]?$",
        r"^(?:रद्द\s+करा|थांबवा|कॅन्सल\s+करा)[\.\!\?]?$",
        r"^(?:रद्द\s+करो|रहने\s+दो|कैंसिल\s+करो|रोक\s+दो)[\.\!\?]?$",
    ]
    for pat in patterns:
        if re.match(pat, clean_lower):
            return True

    return False


def extract_correction(text: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Detects user corrections to previous parameters or directives.
    e.g. "I meant tomorrow, not today" -> (True, "tomorrow", "today")
         "Open Calculator instead" -> (True, "Calculator", None)
         "Notepad nahi, Chrome" -> (True, "Chrome", "Notepad")
    """
    clean = text.strip()

    # Pattern: "I meant X, not Y" or "I meant X"
    m_meant = re.search(r"i\s+meant\s+([^,]+?)(?:,\s*not\s+([^,\.]+))?[\.\!\?]?$", clean, re.IGNORECASE)
    if m_meant:
        new_val = m_meant.group(1).strip()
        old_val = m_meant.group(2).strip() if m_meant.group(2) else None
        return True, new_val, old_val

    # Pattern: "<Action> <Target> instead"
    m_instead = re.search(r"(?:open|launch|use|run)\s+([a-zA-Z0-9_\-\s]+?)\s+instead[\.\!\?]?$", clean, re.IGNORECASE)
    if m_instead:
        target = m_instead.group(1).strip()
        return True, target, None

    # Marathi: "X नाही, Y उघडा"
    m_mr = re.search(r"([a-zA-Z0-9_\-\u0900-\u097F]+)\s+नाही\s*,?\s*([a-zA-Z0-9_\-\u0900-\u097F]+)", clean)
    if m_mr:
        return True, m_mr.group(2).strip(), m_mr.group(1).strip()

    # Hindi: "X नहीं, Y खोलो"
    m_hi = re.search(r"([a-zA-Z0-9_\-\u0900-\u097F]+)\s+नहीं\s*,?\s*([a-zA-Z0-9_\-\u0900-\u097F]+)", clean)
    if m_hi:
        return True, m_hi.group(2).strip(), m_hi.group(1).strip()

    return False, None, None


def extract_context_pronoun(text: str) -> Optional[str]:
    """
    Detects pronouns or demonstratives referencing prior context.
    e.g. "it", "that app", "the file", "the same thing", "to", "te", "woh".
    """
    clean_lower = text.lower().strip()

    pronoun_patterns = [
        r"\b(?:close|open|read|delete|launch)\s+(it|that|this|that\s+app|the\s+app|the\s+file|that\s+file)\b",
        r"\b(?:do\s+the\s+same\s+thing|repeat\s+that|do\s+it\s+again)\b",
        r"\b(ते|तो|ती|त्याला|तेच)\b",
        r"\b(वो|उसे|वही|इसको)\b",
    ]
    for pat in pronoun_patterns:
        m = re.search(pat, clean_lower)
        if m:
            return m.group(1) if m.groups() else m.group(0)

    return None
