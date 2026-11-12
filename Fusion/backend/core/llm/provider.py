"""
FUSION-AI — Provider-Independent Runtime Model Architecture
Supports Local Ollama, OpenAI-compatible HTTP APIs, and a 100% self-contained
Built-in Heuristic Rule Engine with structured JSON output and English/Marathi handling.
"""

from typing import Any, Dict, List, Optional
import json
import os
import re
import urllib.request
import urllib.error
import logging

logger = logging.getLogger("fusion.llm.provider")

# Supported languages
LANG_EN = "en"
LANG_MR = "mr"
LANG_HI = "hi"


from backend.core.llm.types import (
    ModelResponse,
    NormalizedModelResponse,
    ModelRequest,
    StreamChunk,
    ProviderCapability,
    NormalizedUsage,
    LLMMessage,
)


class BaseLLMProvider:
    """Abstract base class for all runtime model providers."""
    def generate(self, prompt: str, system_prompt: Optional[str] = None, language: str = LANG_EN) -> ModelResponse:
        raise NotImplementedError


class BuiltinHeuristicEngine(BaseLLMProvider):
    """
    Zero-external-dependency, deterministic heuristic engine.
    Understands intent, task decomposition, and generates structured
    DAG plans in English and Marathi without requiring Ollama or cloud APIs.
    """

    def __init__(self):
        # Intent patterns mapped to specialist actions
        self.patterns = [
            # ── Desktop Automation ──
            (
                r"(?:check\s+)?(?:system|hardware|host|machine|संगणक|सिस्टम)\s+(?:status|telemetry|health|specs|stats|माहिती|स्थिति)|"
                r"(?:cpu|ram|memory|disk|hardware)\s+(?:status|usage|telemetry|वापर|उपयोग)|"
                r"^(?:status|system status|telemetry|hardware telemetry|host status)$",
                "SystemAutomationSpecialist",
                "get_system_telemetry",
                {},
                {"en": "Retrieving live system telemetry and hardware metrics.", "mr": "सिस्टम टेलिमेट्री आणि हार्डवेअर तपशील तपासत आहे.", "hi": "लाइव सिस्टम टेलीमेट्री और हार्डवेयर मेट्रिक्स की जांच की जा रही है।"},
            ),
            (
                r"(?:list|show|display|get|दाखवा|दिखाओ)\s+(?:all\s+)?(?:installed|discovered|available)?\s*(?:applications|apps|software|प्रोग्रॅम|अॅप्स|ऐप्स)|"
                r"^(?:apps|installed apps|discovered apps|list apps)$|"
                r"^(?:अॅप्स दाखवा|ऐप्स दिखाओ|सर्व अॅप्स)$",
                "SystemAutomationSpecialist",
                "list_apps",
                {},
                {"en": "Retrieving discovered applications catalog.", "mr": "उपलब्ध अॅप्लिकेशन्सची सूची मिळवत आहे.", "hi": "इंस्टॉल किए गए अनुप्रयोगों की सूची प्राप्त की जा रही है।"},
            ),
            (
                r"(open|launch|start|उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)\s+(notepad|नोंदवही|नोटपैड)|(notepad|नोंदवही|नोटपैड)\s+(उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)",
                "SystemAutomationSpecialist",
                "open_app",
                {"app_name": "notepad.exe"},
                {"en": "Opening Notepad for you.", "mr": "तुमच्यासाठी नोटपॅड उघडत आहे.", "hi": "आपके लिए नोटपैड खोला जा रहा है।"},
            ),
            (
                r"(open|launch|start|उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)\s+(calculator|calc|कॅल्क्युलेटर|कैलकुलेटर)|(calculator|calc|कॅल्क्युलेटर|कैलकुलेटर)\s+(उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)",
                "SystemAutomationSpecialist",
                "open_app",
                {"app_name": "calc.exe"},
                {"en": "Opening Calculator.", "mr": "कॅल्क्युलेटर उघडत आहे.", "hi": "कैलकुलेटर खोला जा रहा है।"},
            ),
            (
                r"(open|launch|start|उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)\s+(paint|mspaint|पेंट)|(paint|mspaint|पेंट)\s+(उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)",
                "SystemAutomationSpecialist",
                "open_app",
                {"app_name": "mspaint.exe"},
                {"en": "Opening Paint.", "mr": "पेंट उघडत आहे.", "hi": "पेंट खोला जा रहा है।"},
            ),
            # ── Android & Device ──
            (
                r"(android|phone|device|मोबाईल|फोन|मोबाइल)\s+(status|battery|कनेक्ट|स्थिती|स्थिति|बैटरी)",
                "AndroidBridgeSpecialist",
                "get_device_status",
                {},
                {"en": "Retrieving Android device status and telemetry.", "mr": "अँड्रॉइड फोनची स्थिती तपासत आहे.", "hi": "एंड्रॉयड फोन की स्थिति और बैटरी की जांच की जा रही है।"},
            ),
            (
                r"(send|पाठवा|भेजो|भेजें)\s+(sms|message|संदेश|मैसेज)",
                "AndroidBridgeSpecialist",
                "send_mobile_sms",
                {"recipient": "contact", "requires_confirmation": True},
                {"en": "Prepared SMS dispatch. Awaiting confirmation.", "mr": "एसएमएस तयार केला आहे. पुष्टीकरणाची प्रतीक्षा आहे.", "hi": "एसएमएस तैयार किया गया है। पुष्टि की प्रतीक्षा है।"},
            ),
            # ── Productivity ──
            (
                r"(?:list|show|view|get|माझे|मेरे)\s+(?:all\s+)?(?:tasks|todos|कामे|काम|कार्य|टास्क)\b|^tasks$",
                "ProductivitySpecialist",
                "list_tasks",
                {},
                {"en": "Retrieving your tasks and pending action items.", "mr": "तुमच्या सर्व कामांची सूची आणत आहे.", "hi": "आपके सभी कार्यों और पेंडिंग टास्क की सूची लाई जा रही है।"},
            ),
            (
                r"(?:add|create|new|schedule|नोंदवा|जोडा|बनाओ|लिखो)\s+(?:a\s+)?(?:task|todo|कार्य|काम)\s+(?:to\s+)?(.+)|"
                r"(.+?)\s+(?:काम करा|टास्क बनवा|काम जोडा|टास्क बनाओ)",
                "ProductivitySpecialist",
                "create_task",
                {},
                {"en": "Task has been added to your agenda.", "mr": "नवीन काम तुमच्या सूचीमध्ये जोडले गेले आहे.", "hi": "नया कार्य आपकी कार्यसूची में जोड़ दिया गया है।"},
            ),
            (
                r"(create\s+(a\s+)?reminder|remind|reminder|स्मरणपत्र|आठवण|याद दिलाना|याद दिलाओ|रिमाइंडर|स्मरण)",
                "ProductivitySpecialist",
                "create_reminder",
                {"requires_confirmation": False},
                {"en": "Reminder has been registered.", "mr": "तुमचे स्मरणपत्र नोंदवले गेले आहे.", "hi": "आपका रिमाइंडर सेट कर दिया गया है।"},
            ),
            (
                r"(quick note|take a note|save a note|नोंद|टीप|नोट लो|नोट बनाओ|नोट लिखो)|\bnote\b(?!pad)\s*(:)?",
                "ProductivitySpecialist",
                "create_note",
                {},
                {"en": "Note saved securely in personal vault.", "mr": "नोंद सुरक्षितपणे साठवली गेली आहे.", "hi": "नोट आपके पर्सनल वॉल्ट में सुरक्षित रूप से सहेज लिया गया है।"},
            ),
            (
                r"(agenda|briefing|schedule|एजेंडा|आजचे काम|वेळापत्रक|आज का काम|शेड्यूल|कार्यसूची)",
                "ProductivitySpecialist",
                "get_daily_briefing",
                {},
                {"en": "Here is your operational briefing for today.", "mr": "हे तुमचे आजचे वेळापत्रक आणि माहिती आहे.", "hi": "यह आपकी आज की कार्यसूची और ब्रीफिंग है।"},
            ),
            # ── Personal Memory ──
            (
                r"(what did i do|previous tasks|इतिहास|मागील कामे|आठवते का|पिछला काम|याद है क्या)",
                "MemorySpecialist",
                "search_memory",
                {},
                {"en": "Searching personal task and conversation memory.", "mr": "मागील आठवणी आणि कामांचा शोध घेत आहे.", "hi": "पिछली बातचीत और कार्यों की खोज की जा रही है।"},
            ),
            # ── Research & Comparison ──
            (
                r"(compare|तुलना करा|तुलना करो|तुलना करें|फरक सांगा|अंतर बताओ|शोध घ्या|सर्च करो)\s+(.+)",
                "ResearchComparisonSpecialist",
                "compare_products",
                {},
                {"en": "Analyzing comparison data and generating report.", "mr": "तुलनात्मक माहिती गोळा करून अहवाल तयार करत आहे.", "hi": "तुलनात्मक डेटा का विश्लेषण करके रिपोर्ट तैयार की जा रही है।"},
            ),
            # ── Math Calculation ──
            (
                r"(?:what\s+is\s+)?(?:\d+(?:\.\d+)?\s*(?:\+|\-|\*|\/|\^|%|multiplied by|divided by|times|plus|minus|गुणिले|भागिले|अधिक|वजा)\s*\d+(?:\.\d+)?)|(?:calculate|compute|solve|हिशोब करा|गणना करो)\s+(.+)",
                "ResearchComparisonSpecialist",
                "calculate_math",
                {},
                {"en": "Calculating math expression.", "mr": "गणिती हिशोब करत आहे.", "hi": "गणितीय गणना की जा रही है।"},
            ),
            # ── Research & Topic Knowledge / Question Answering ──
            (
                r"^(?:what is|what are|explain|who is|tell me about|काय आहे|स्पष्ट करा|काय असते|क्या है|समझाइए|बताइए)\s+(.+)",
                "ResearchComparisonSpecialist",
                "research_topic",
                {},
                {"en": "Retrieving explanation and research knowledge.", "mr": "माहिती आणि स्पष्टीकरण मिळवत आहे.", "hi": "जानकारी और विवरण प्राप्त किया जा रहा है।"},
            ),
            (
                r"(?:find|search|lookup|शोध घ्या|सर्च करा|खोजो)\s+(?:information|info|details|माहिती|जानकारी)?\s*(?:about|on|बाबत|विषयी|के बारे में)?\s*(.+)",
                "ResearchComparisonSpecialist",
                "research_topic",
                {},
                {"en": "Researching requested topic.", "mr": "विषयावर संशोधन करत आहे.", "hi": "विषय पर शोध किया जा रहा है।"},
            ),
            # ── Study Schedule / Planning ──
            (
                r"(?:plan|create|schedule|बनवा|तयार करा|बनाओ)\s+(?:my\s+)?(?:study|learning|revision|अभ्यास|पढाई|पढ़ाई)\s*(?:schedule|plan|वेळापत्रक|शेड्यूल|योजना)?",
                "ProductivitySpecialist",
                "plan_schedule",
                {},
                {"en": "Planning structured study schedule.", "mr": "अभ्यासाचे वेळापत्रक तयार करत आहे.", "hi": "अध्ययन समय सारणी बनाई जा रही है।"},
            ),
            # ── Multi-Agent Workflow ──
            (
                r"(?:workflow:|supervisor:|multi-agent:|coordinate workflow|multi-agent workflow)|"
                r"(?:.*\b(?:research|telemetry|system status)\b.*\b(?:and|then)\b.*\b(?:save note|create note|note with|reminder)\b.*)",
                "SupervisorSpecialist",
                "coordinate_multi_agent_workflow",
                {},
                {"en": "Coordinating multi-agent workflow.", "mr": "मल्टी-एजंट कार्यप्रवाह समन्वयित करत आहे.", "hi": "मल्टी-एजेंट वर्कफ़्लो समन्वित किया जा रहा है।"},
            ),
        ]

    def generate(self, prompt: str, system_prompt: Optional[str] = None, language: str = LANG_EN) -> ModelResponse:
        prompt_lower = prompt.lower().strip()
        matched_specialist = "SystemAutomationSpecialist"
        matched_action = "execute_general"
        parameters = {}
        explanation = {
            "en": f"I processed your directive: '{prompt}'",
            "mr": f"मी तुमच्या सूचनेवर प्रक्रिया केली आहे: '{prompt}'",
            "hi": f"मैंने आपके निर्देश पर प्रक्रिया की है: '{prompt}'",
        }
        matched = False

        # 1. Match specific established patterns first (Notepad, Calculator, Paint, Android, Productivity, etc.)
        for pattern, specialist, action, params, messages in self.patterns:
            if re.search(pattern, prompt_lower):
                matched_specialist = specialist
                matched_action = action
                parameters = dict(params)
                explanation = messages
                matched = True
                break

        # ── Dynamic Intent Disambiguation for Discovered/Host Applications ──

        # 2. Check if application is installed
        if not matched:
            check_match = re.search(
                r"^(?:do i have|is|check if|check whether|can you check if)\s+([a-zA-Z0-9_\-\.\s]+?)\s+(?:installed|available|present|on this pc|on my computer)\??$|"
                r"^([a-zA-Z0-9_\-\.\s]+?)\s+(?:इन्स्टॉल आहे का|उपलब्ध आहे का|आहे का|इंस्टॉल है क्या|उपलब्ध है क्या|है क्या)\??$",
                prompt_lower,
            )
            if check_match:
                app_target = (check_match.group(1) or check_match.group(2) or "").strip()
                matched_specialist = "SystemAutomationSpecialist"
                matched_action = "check_app"
                parameters = {"app_name": app_target}
                explanation = {
                    "en": f"Checking if '{app_target}' is installed on your computer.",
                    "mr": f"तुमच्या संगणकावर '{app_target}' इन्स्टॉल आहे का ते तपासत आहे.",
                    "hi": f"जाँच रहे हैं कि क्या '{app_target}' आपके कंप्यूटर पर इंस्टॉल है।",
                }
                matched = True

        # 3. Install application via package manager
        if not matched:
            install_match = re.search(
                r"^(?:install|download|get|setup)\s+([a-zA-Z0-9_\-\.\s]+)$|"
                r"^([a-zA-Z0-9_\-\.\s]+?)\s+(?:इन्स्टॉल करा|डाउनलोड करा|इंस्टॉल करो|डाउनलोड करो)$",
                prompt_lower,
            )
            if install_match:
                app_target = (install_match.group(1) or install_match.group(2) or "").strip()
                matched_specialist = "SystemAutomationSpecialist"
                matched_action = "install_app"
                parameters = {"app_name": app_target, "confirmed": False}
                explanation = {
                    "en": f"Initiating package verification and installation for '{app_target}'.",
                    "mr": f"'{app_target}' साठी पॅकेज पडताळणी आणि इन्स्टॉलेशन सुरू करत आहे.",
                    "hi": f"'{app_target}' के लिए पैकेज सत्यापन और इंस्टॉलेशन शुरू कर रहे हैं।",
                }
                matched = True

        # 4. Scan applications inventory
        if not matched and re.search(r"\b(?:scan apps|rescan apps|refresh apps|discover apps|अ‍ॅप्स स्कॅन करा|ऐप्स स्कैन करो)\b", prompt_lower):
            matched_specialist = "SystemAutomationSpecialist"
            matched_action = "scan_apps"
            parameters = {}
            explanation = {
                "en": "Rescanning installed Windows applications inventory.",
                "mr": "संगणकावरील सर्व ॲप्सची पुन्हा तपासणी करत आहे.",
                "hi": "कंप्यूटर पर इंस्टॉल किए गए सभी ऐप्स की पुनः जांच की जा रही है।",
            }
            matched = True

        # 5. Close application
        if not matched:
            close_match = re.search(
                r"^(?:close|quit|exit|kill|terminate|बंद करा|बंद करो|बंद करें)\s+(.+)$|"
                r"^(.+?)\s+(?:बंद करा|बंद करो|बंद करें)$",
                prompt_lower,
            )
            if close_match:
                app_target = (close_match.group(1) or close_match.group(2) or "").strip()
                matched_specialist = "SystemAutomationSpecialist"
                matched_action = "close_app"
                parameters = {"app_name": app_target}
                explanation = {
                    "en": f"Closing '{app_target}'.",
                    "mr": f"'{app_target}' बंद करत आहे.",
                    "hi": f"'{app_target}' बंद किया जा रहा है।",
                }
                matched = True

        # 6. Open / Launch application (dynamic target extraction)
        if not matched:
            launch_match = re.search(
                r"^(?:open|launch|start|run|उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)\s+(.+)$|"
                r"^(.+?)\s+(?:उघडा|सुरू करा|खोलो|खोलें|शुरू करो|चलाओ)$",
                prompt_lower,
            )
            if launch_match:
                candidate = (launch_match.group(1) or launch_match.group(2) or "").strip()
                if candidate not in ("settings", "profile", "tasks", "history", "notifications"):
                    matched_specialist = "SystemAutomationSpecialist"
                    matched_action = "open_app"
                    parameters = {"app_name": candidate}
                    explanation = {
                        "en": f"Launching '{candidate}'.",
                        "mr": f"'{candidate}' सुरू करत आहे.",
                        "hi": f"'{candidate}' खोला जा रहा है।",
                    }
                    matched = True

        # 7. Dynamic Reminder Details Extraction (Multilingual Date/Time & Task Extraction)
        if matched_action == "create_reminder":
            time_patterns = [
                r"(?:उद्या\s+)?(?:सकाळी|दुपारी|संध्याकाळी)?\s*\d+(?::\d+)?\s*वाजता",
                r"(?:कल\s+)?(?:सुबह|दोपहर|शाम)?\s*\d+(?::\d+)?\s*बजे",
                r"(?:tomorrow|today)?\s*(?:at\s*)?\d+(?::\d+)?\s*(?:am|pm)?",
                r"\b(?:tomorrow|today|tonight|next\s+week)\b",
            ]
            found_time = None
            for tp in time_patterns:
                tm = re.search(tp, prompt, re.IGNORECASE)
                if tm and tm.group(0).strip():
                    found_time = tm.group(0).strip()
                    break

            # Strip command words to extract cleaner title
            clean_title = prompt
            strip_regexes = [
                r"\b(?:fusion|hey fusion|हॅलो फ्युजन|हे फ्युजन|फ्युजन|हेलो फ्यूजन|हे फ्यूजन|फ्यूजन)\b[,:\s]*",
                r"\b(?:remind me to|remind me that|remind me|please remind me)\b",
                r"\b(?:remind कर|remind करा|आठवण कर|आठवण करा|स्मरणपत्र ठेवा|स्मरण द्या)\b",
                r"\b(?:याद दिलाना|याद दिलाओ|याद दिलाएं|रिमाइंड करो|रिमाइंडर सेट करो)\b",
                r"(?:उद्या\s+)?(?:सकाळी|दुपारी|संध्याकाळी)?\s*\d+(?::\d+)?\s*वाजता",
                r"(?:कल\s+)?(?:सुबह|दोपहर|शाम)?\s*\d+(?::\d+)?\s*बजे",
                r"(?:tomorrow|today)?\s*(?:at\s*)?\d+(?::\d+)?\s*(?:am|pm)?",
                r"\b(?:मला|मला\s+एक|मुझे|मुझको|to|for|की|करायला|करायचे|करने|करना)\b",
            ]
            for sr in strip_regexes:
                clean_title = re.sub(sr, " ", clean_title, flags=re.IGNORECASE)
            clean_title = re.sub(r"^(?:मला|मला\s+एक|मुझे|मुझको)\s+", "", clean_title, flags=re.IGNORECASE)
            clean_title = re.sub(r"\s+", " ", clean_title).strip(" .,-!?;:")
            if not clean_title or len(clean_title) < 2:
                clean_title = "Scheduled Reminder"

            parameters["title"] = clean_title
            if found_time:
                parameters["due_at"] = found_time

            due_display_en = f" for {found_time}" if found_time else ""
            due_display_mr = f" ({found_time})" if found_time else ""
            due_display_hi = f" ({found_time})" if found_time else ""
            explanation = {
                "en": f"Reminder set: '{clean_title}'{due_display_en}.",
                "mr": f"'{clean_title}' साठी स्मरणपत्र नोंदवले आहे{due_display_mr}.",
                "hi": f"'{clean_title}' के लिए रिमाइंडर सेट कर दिया गया है{due_display_hi}.",
            }

        # 8. Dynamic Task Title Extraction
        if matched_action == "create_task":
            clean_task = prompt
            strip_regexes = [
                r"\b(?:fusion|hey fusion|हॅलो फ्युजन|हे फ्युजन|फ्युजन|हेलो फ्यूजन|हे फ्यूजन|फ्यूजन)\b[,:\s]*",
                r"\b(?:add a task to|add task to|add a task|add task|create a task to|create task to|create a task|create task|schedule a task|new task)\b",
                r"\b(?:एक काम जोडा|काम जोडा|नवीन काम|टास्क जोडा|टास्क बनवा|कार्य जोडा)\b",
                r"\b(?:एक टास्क बनाओ|टास्क बनाओ|काम जोड़ो|नया काम|नया टास्क)\b",
                r"\b(?:to|for|की|करायला|करायचे|करने|करना)\b",
            ]
            for sr in strip_regexes:
                clean_task = re.sub(sr, " ", clean_task, flags=re.IGNORECASE)
            clean_task = re.sub(r"\s+", " ", clean_task).strip(" .,-!?;:")
            if not clean_task or len(clean_task) < 2:
                clean_task = "New Action Item"
            parameters["title"] = clean_task
            explanation = {
                "en": f"Task created: '{clean_task}'.",
                "mr": f"नवीन काम नोंदवले आहे: '{clean_task}'.",
                "hi": f"कार्य जोड़ दिया गया है: '{clean_task}'।",
            }

        # 9. Dynamic Math Expression Extraction
        if matched_action == "calculate_math":
            clean_expr = prompt
            for prefix in ["what is", "calculate", "compute", "solve", "हिशोब करा", "गणना करो"]:
                if clean_expr.lower().startswith(prefix):
                    clean_expr = clean_expr[len(prefix):].strip(" :?")
            parameters["expression"] = clean_expr or prompt

        # 10. Dynamic Topic Extraction for Research
        if matched_action == "research_topic":
            clean_topic = prompt
            for prefix in [
                "what is", "what are", "explain", "who is", "tell me about",
                "find information about", "find info about", "find information on", "find details on",
                "शोध घ्या", "सर्च करा", "खोजो", "के बारे में", "विषयी"
            ]:
                if clean_topic.lower().startswith(prefix):
                    clean_topic = clean_topic[len(prefix):].strip(" :?")
            clean_topic = clean_topic.strip(" .?!")
            parameters["topic"] = clean_topic or prompt
            parameters["query"] = clean_topic or prompt

        # 11. Dynamic Study / Schedule Goal Extraction
        if matched_action == "plan_schedule":
            parameters["goal"] = prompt

        # 12. Dynamic Multi-Agent Workflow Prompt
        if matched_action == "coordinate_multi_agent_workflow":
            parameters["prompt"] = prompt

        # Trilingual Language Determination & Code-Switching
        is_hindi = language == LANG_HI or any(w in prompt for w in ("है", "नहीं", "करो", "करें", "खोलो", "दिखाओ", "दीजिए", "हुआ", "करने", "तुम्हारा", "मेरा", "कल", "याद", "बताओ", "चाहिए", "रखो", "सकते", "रहा", "रही", "किए"))
        is_marathi = language == LANG_MR or any(w in prompt for w in ("आहे", "नाही", "करा", "उघडा", "दाखवा", "द्या", "झाले", "करायला", "तुमचे", "माझे", "उद्या", "नोंद", "स्मरणपत्र", "सांगा", "बघू", "पाहिजे", "करणे", "ठेवा"))

        if is_hindi:
            lang_key = "hi"
        elif is_marathi or re.search(r"[\u0900-\u097F]", prompt):
            lang_key = "mr"
        else:
            lang_key = "en"

        response_text = explanation.get(lang_key, explanation.get("en", ""))

        structured_plan = {
            "goal": prompt,
            "language": lang_key,
            "steps": [
                {
                    "step": 1,
                    "specialist": matched_specialist,
                    "action": matched_action,
                    "parameters": parameters,
                    "requires_confirmation": parameters.get("requires_confirmation", False),
                },
                {
                    "step": 2,
                    "specialist": "QualityVerificationSpecialist",
                    "action": "verify_result",
                    "parameters": {"target_step": 1},
                    "requires_confirmation": False,
                },
            ],
        }

        return ModelResponse(
            text=response_text,
            structured_data=structured_plan,
            provider="builtin_heuristic",
        )

    def detect_language(self, prompt: str) -> str:
        prompt_lower = prompt.lower()
        if any(w in prompt_lower for w in ("है", "नहीं", "करो", "करें", "खोलो", "दिखाओ", "दीजिए", "हुआ", "करने", "तुम्हारा", "मेरा", "कल", "याद", "बताओ", "चाहिए", "रखो", "सकते", "रहा", "रही", "किए", "हिसाब", "शेड्यूल", "कार्यसूची", "शाम")):
            return LANG_HI
        if any(w in prompt_lower for w in ("आहे", "नाही", "करा", "उघडा", "दाखवा", "द्या", "झाले", "करायला", "तुमचे", "माझे", "उद्या", "नोंद", "स्मरणपत्र", "सांगा", "बघू", "पाहिजे", "करणे", "ठेवा", "हिशोब", "बैठका", "काय")):
            return LANG_MR
        if re.search(r"[\u0900-\u097F]", prompt):
            return LANG_MR
        return LANG_EN

    def classify_intent(self, prompt: str, language: str = LANG_EN):
        res = self.generate(prompt, language=language)
        class IntentResult:
            def __init__(self, step):
                spec = step["specialist"]
                if "SystemAutomation" in spec or "Windows" in spec:
                    self.specialist = "windows"
                elif "Productivity" in spec:
                    self.specialist = "productivity"
                elif "Android" in spec:
                    self.specialist = "android"
                elif "Memory" in spec:
                    self.specialist = "memory"
                elif "Research" in spec:
                    self.specialist = "research"
                else:
                    self.specialist = spec.lower()
                self.action = step["action"]
                self.parameters = step["parameters"]
        first_step = res.structured_data["steps"][0]
        return IntentResult(first_step)


class OllamaProvider(BaseLLMProvider):
    """Integrates with a local Ollama server if available."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "qwen2.5:3b"):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def is_available(self) -> bool:
        import socket
        from urllib.parse import urlparse
        try:
            parsed = urlparse(self.base_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except Exception:
            return False

    def test_connection(self) -> Dict[str, Any]:
        """Validates connection to Ollama server and lists installed models."""
        import socket
        from urllib.parse import urlparse
        import time

        parsed = urlparse(self.base_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            with socket.create_connection((host, port), timeout=0.5):
                pass
        except Exception as e:
            return {
                "success": False,
                "provider": "ollama",
                "base_url": self.base_url,
                "error": f"Ollama connection refused or unreachable: {str(e)}",
                "message": "Local Ollama server is not running at the specified URL.",
            }

        start_t = time.time()
        try:
            req = urllib.request.Request(f"{self.base_url}/api/tags", headers={"User-Agent": "FusionAI"})
            with urllib.request.urlopen(req, timeout=1.0) as res:
                latency_ms = round((time.time() - start_t) * 1000, 1)
                data = json.loads(res.read().decode("utf-8"))
                models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                return {
                    "success": True,
                    "provider": "ollama",
                    "base_url": self.base_url,
                    "model": self.model,
                    "latency_ms": latency_ms,
                    "models": models,
                    "message": f"Connected to Ollama successfully ({len(models)} models available).",
                }
        except urllib.error.URLError as e:
            return {
                "success": False,
                "provider": "ollama",
                "base_url": self.base_url,
                "error": f"Ollama connection refused or unreachable: {e.reason}",
                "message": "Local Ollama server is not running at the specified URL.",
            }
        except Exception as e:
            return {
                "success": False,
                "provider": "ollama",
                "base_url": self.base_url,
                "error": str(e),
                "message": f"Connection check failed: {str(e)}",
            }

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        language: str = LANG_EN,
        conversation_context: Optional[List[Dict[str, str]]] = None,
        memory_context: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> ModelResponse:
        if not self.is_available():
            fallback_res = BuiltinHeuristicEngine().generate(prompt, system_prompt, language)
            fallback_res.error = "Ollama server is offline. Used local heuristic engine."
            return fallback_res

        sys = system_prompt or "You are FUSION-AI, an intelligent personal AI assistant and operating environment."
        if memory_context:
            mem_summary = "\n".join([f"- [{m.get('category', 'fact')}] {m.get('title', '')}: {m.get('content', '')}" for m in memory_context[:5]])
            sys += f"\nRelevant Memory Context:\n{mem_summary}"

        # Combine conversation context with prompt if provided
        full_prompt = prompt
        if conversation_context:
            history_str = "\n".join([f"{msg.get('sender', 'user')}: {msg.get('content', '')}" for msg in conversation_context[-4:]])
            full_prompt = f"Recent conversation:\n{history_str}\n\nCurrent directive: {prompt}"

        payload = {
            "model": self.model,
            "prompt": full_prompt,
            "system": sys,
            "stream": False,
        }
        try:
            req = urllib.request.Request(
                f"{self.base_url}/api/generate",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=15.0) as res:
                data = json.loads(res.read().decode("utf-8"))
                return ModelResponse(text=data.get("response", ""), provider=f"ollama_{self.model}")
        except Exception as e:
            # Fallback to BuiltinHeuristicEngine with note
            fallback_res = BuiltinHeuristicEngine().generate(prompt, system_prompt, language)
            fallback_res.error = f"Ollama offline ({str(e)}). Used local heuristic engine."
            return fallback_res


class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Integrates with any OpenAI-compatible API:
    OpenAI, Local LM Studio (http://localhost:1234/v1), vLLM, Groq, Ollama /v1, etc.
    """

    def __init__(
        self,
        base_url: str = "https://api.openai.com/v1",
        api_key: Optional[str] = None,
        model: str = "gpt-4o-mini",
        timeout: float = 20.0,
    ):
        self.base_url = base_url.rstrip("/")
        if api_key is None:
            self.api_key = os.getenv("FUSION_OPENAI_API_KEY", os.getenv("OPENAI_API_KEY", ""))
        else:
            self.api_key = api_key
        self.model = model or os.getenv("FUSION_OPENAI_MODEL", "gpt-4o-mini")
        self.timeout = timeout

    def test_connection(self) -> Dict[str, Any]:
        """Tests connectivity and authentication with the configured OpenAI-compatible endpoint."""
        import time
        start_t = time.time()

        if not self.api_key and "localhost" not in self.base_url and "127.0.0.1" not in self.base_url:
            return {
                "success": False,
                "provider": "openai_compatible",
                "base_url": self.base_url,
                "error": "MISSING_API_KEY",
                "message": "API Key is required for remote OpenAI-compatible provider.",
            }

        if "localhost" in self.base_url or "127.0.0.1" in self.base_url:
            import socket
            from urllib.parse import urlparse
            parsed = urlparse(self.base_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            try:
                with socket.create_connection((host, port), timeout=0.5):
                    pass
            except Exception as e:
                return {
                    "success": False,
                    "provider": "openai_compatible",
                    "base_url": self.base_url,
                    "error": "NETWORK_ERROR",
                    "message": f"Unable to connect to local provider at {self.base_url}: {str(e)}",
                }

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "FusionAI",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            # Send a tiny live completion so auth, billing quota, AND target model access are all verified.
            model_l = (self.model or "").lower()
            is_reasoning = any(tok in model_l for tok in ("gpt-oss", "o1", "o3", "deepseek-r1", "qwq"))
            probe_payload: Dict[str, Any] = {
                "model": self.model,
                "messages": [{"role": "user", "content": "Reply with just OK."}],
                "temperature": 0.0,
                "max_tokens": 2048 if is_reasoning else 32,
            }
            if is_reasoning and "gpt-oss" in model_l:
                probe_payload["reasoning_effort"] = "low"
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=json.dumps(probe_payload).encode("utf-8"),
                headers=headers,
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                latency_ms = round((time.time() - start_t) * 1000, 1)
                data = json.loads(res.read().decode("utf-8"))
                choice = (data.get("choices") or [{}])[0]
                reply_text = (choice.get("message", {}).get("content") or "").strip() or "OK"
                return {
                    "success": True,
                    "provider": "openai_compatible",
                    "base_url": self.base_url,
                    "model": self.model,
                    "reply_preview": reply_text[:60],
                    "latency_ms": latency_ms,
                    "message": f"API key verified for {self.model} ({latency_ms}ms): responded '{reply_text[:40]}'.",
                }
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8")
            except Exception:
                pass
            if e.code == 401:
                return {
                    "success": False,
                    "provider": "openai_compatible",
                    "base_url": self.base_url,
                    "error": "UNAUTHORIZED_401",
                    "message": f"Authentication failed (401 Unauthorized): Please verify your API Key.",
                }
            elif e.code == 429:
                return {
                    "success": False,
                    "provider": "openai_compatible",
                    "base_url": self.base_url,
                    "error": "RATE_LIMIT_429",
                    "message": "Rate limit exceeded or insufficient quota on configured AI provider.",
                }
            return {
                "success": False,
                "provider": "openai_compatible",
                "base_url": self.base_url,
                "error": f"HTTP_{e.code}",
                "message": f"Provider returned error HTTP {e.code}: {err_body[:200]}",
            }
        except urllib.error.URLError as e:
            return {
                "success": False,
                "provider": "openai_compatible",
                "base_url": self.base_url,
                "error": "NETWORK_ERROR",
                "message": f"Unable to connect to {self.base_url}: {e.reason}",
            }
        except Exception as e:
            return {
                "success": False,
                "provider": "openai_compatible",
                "base_url": self.base_url,
                "error": "CONNECTION_FAILED",
                "message": f"Connection check failed: {str(e)}",
            }

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        language: str = LANG_EN,
        conversation_context: Optional[List[Dict[str, str]]] = None,
        memory_context: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> ModelResponse:
        if "localhost" in self.base_url or "127.0.0.1" in self.base_url:
            import socket
            from urllib.parse import urlparse
            try:
                parsed = urlparse(self.base_url)
                host = parsed.hostname or "127.0.0.1"
                port = parsed.port or (443 if parsed.scheme == "https" else 80)
                with socket.create_connection((host, port), timeout=0.5):
                    pass
            except Exception as e:
                fallback = BuiltinHeuristicEngine().generate(prompt, system_prompt, language)
                fallback.error = f"Local provider offline ({str(e)}). Used local heuristic engine."
                return fallback

        sys = system_prompt or (
            "You are FUSION-AI, a sovereign, futuristic personal AI operating environment. "
            "Respond directly, concisely and intelligently to the operator. "
            f"Active language mode: {'Marathi' if language == LANG_MR else 'English'}."
        )
        if memory_context:
            mem_summary = "\n".join([f"- [{m.get('category', 'fact')}] {m.get('title', '')}: {m.get('content', '')}" for m in memory_context[:6]])
            sys += f"\n\nPersonal Context & Long-Term Memories:\n{mem_summary}"

        messages: List[Dict[str, str]] = [{"role": "system", "content": sys}]

        if conversation_context:
            for msg in conversation_context[-6:]:
                role = "assistant" if msg.get("sender") == "assistant" else "user"
                messages.append({"role": role, "content": msg.get("content", "")})

        messages.append({"role": "user", "content": prompt})

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "FusionAI",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.7 if temperature is None else temperature,
        }
        model_l = (self.model or "").lower()
        is_reasoning_model = any(tok in model_l for tok in ("gpt-oss", "o1", "o3", "deepseek-r1", "qwq"))
        if is_reasoning_model and "gpt-oss" in model_l:
            payload["reasoning_effort"] = "low"
        if max_tokens is not None:
            # Reasoning-capable models (e.g. gpt-oss-20b on Groq) emit hidden reasoning
            # tokens before final content, so ensure sufficient headroom.
            floor = 2048 if is_reasoning_model else 512
            payload["max_tokens"] = max(int(max_tokens), floor)

        try:
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                data = json.loads(res.read().decode("utf-8"))
                choice = data.get("choices", [{}])[0]
                text = (choice.get("message", {}).get("content") or "").strip()
                if not text:
                    return ModelResponse(
                        text="",
                        structured_data={"goal": prompt, "reply": ""},
                        provider=f"openai_{self.model}",
                        error="Provider returned empty response content.",
                    )
                return ModelResponse(
                    text=text,
                    structured_data={"goal": prompt, "reply": text},
                    provider=f"openai_{self.model}",
                )
        except urllib.error.HTTPError as e:
            err_msg = f"Provider HTTP {e.code}"
            if e.code == 401:
                err_msg = "Provider Authentication Failed (401). Check API key in Settings."
            elif e.code == 429:
                err_msg = "Provider Rate Limit Reached (429)."
            # Fall back to builtin
            fallback = BuiltinHeuristicEngine().generate(prompt, system_prompt, language)
            fallback.error = err_msg
            return fallback
        except Exception as e:
            fallback = BuiltinHeuristicEngine().generate(prompt, system_prompt, language)
            fallback.error = f"Provider unavailable ({str(e)}). Used local heuristic engine."
            return fallback


from backend.core.llm.openai_provider import OpenAIProvider, FUSION_TOOLS
from backend.core.llm.gateway import UnifiedModelGateway
from backend.core.llm.exceptions import (
    ErrorCategory,
    LLMError,
    ProviderUnavailableError,
    ConnectionFailureError,
    LLMTimeoutError,
    LLMAuthenticationError,
    RateLimitError,
    QuotaExhaustedError,
    UnsupportedCapabilityError,
    InvalidResponseError,
    MalformedStructuredOutputError,
    CancelledError,
    SpendingGuardrailBlockedError,
    ProviderDisabledError,
)

__all__ = [
    "LANG_EN",
    "LANG_MR",
    "LANG_HI",
    "ModelResponse",
    "NormalizedModelResponse",
    "ModelRequest",
    "StreamChunk",
    "ProviderCapability",
    "NormalizedUsage",
    "LLMMessage",
    "BaseLLMProvider",
    "BuiltinHeuristicEngine",
    "OllamaProvider",
    "OpenAICompatibleProvider",
    "OpenAIProvider",
    "FUSION_TOOLS",
    "UnifiedModelGateway",
    "ErrorCategory",
    "LLMError",
    "ProviderUnavailableError",
    "ConnectionFailureError",
    "LLMTimeoutError",
    "LLMAuthenticationError",
    "RateLimitError",
    "QuotaExhaustedError",
    "UnsupportedCapabilityError",
    "InvalidResponseError",
    "MalformedStructuredOutputError",
    "CancelledError",
    "SpendingGuardrailBlockedError",
    "ProviderDisabledError",
]

