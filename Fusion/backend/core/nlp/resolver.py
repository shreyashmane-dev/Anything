"""
FUSION-AI — Central Intent Resolution & Natural Language Understanding Engine (Phase 4)
Orchestrates deterministic classification, slot extraction, context-aware reference resolution,
multilingual understanding, ambiguity detection, and optional model-assisted intent parsing.
Works 100% offline with zero cloud API dependencies.
"""

from typing import Any, Dict, List, Optional, Tuple
import json
import logging
import os
import re

from backend.core.nlp.models import Entity, IntentResolutionResult, IntentType
from backend.core.nlp.taxonomy import (
    KNOWN_APPLICATIONS,
    SUPPORTED_CAPABILITIES,
    UNSUPPORTED_DOMAINS,
    lookup_canonical_app,
)
from backend.core.nlp.language import detect_language
from backend.core.nlp.extractors import (
    extract_app_entity,
    extract_cancellation,
    extract_context_pronoun,
    extract_correction,
    extract_due_date,
    extract_file_path,
    extract_negation,
    extract_recurrence,
    parse_natural_due_date,
)

logger = logging.getLogger("fusion.nlp.resolver")


class IntentResolver:
    """Central Natural Language Understanding and Intent Resolution coordinator."""

    def __init__(self, gateway=None):
        self.gateway = gateway  # Optional UnifiedModelGateway reference

    @staticmethod
    def _canonical_browser_name(raw_browser: str) -> str:
        low = (raw_browser or "").strip().lower()
        if "edge" in low:
            return "Microsoft Edge"
        if "firefox" in low:
            return "Firefox"
        if "brave" in low:
            return "Brave"
        return "Chrome"

    def _extract_browser_url_directive(
        self,
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: List[str],
        is_neg: bool,
        is_follow_up: bool,
    ) -> Optional[IntentResolutionResult]:
        """Detects browser URL/search directives like 'open youtube on chrome' or 'open google.com'."""
        from urllib.parse import quote_plus
        from backend.core.device.app_launcher import AppLauncher

        browser_pat = r"(?:google\s+chrome|chrome|microsoft\s+edge|msedge|edge|firefox|brave|browser)"
        verb_pat = r"(?:open|launch|start|visit|go\s+to|navigate\s+to|browse|search(?:\s+for)?|google|look\s+up|find|play|show(?:\s+me)?)"

        m = re.match(
            rf"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?P<verb>{verb_pat})\s+(?P<target>.+?)\s+(?:on|in|inside|using|via|with)\s+(?P<browser>{browser_pat})[\.\!\?]*$",
            clean,
            re.IGNORECASE,
        )
        raw_browser = "Chrome"
        force_search = False
        if m:
            verb = (m.group("verb") or "").lower()
            target = (m.group("target") or "").strip()
            raw_browser = m.group("browser") or "Chrome"
            force_search = verb.startswith(("search", "google", "look up", "find"))
        else:
            m_url = re.match(
                r"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:open|launch|visit|go\s+to|navigate\s+to|browse)\s+(?P<target>(?:https?://\S+)|(?:[a-z0-9-]+(?:\.[a-z0-9-]+)+(?::\d+)?(?:/\S*)?))[\.\!\?]*$",
                clean,
                re.IGNORECASE,
            )
            if not m_url:
                return None
            target = (m_url.group("target") or "").strip()

        if not target:
            return None

        # Normalize explicit YouTube sub-queries like "play lofi on youtube" inside a browser directive
        yt_sub = re.match(r"^(?P<q>.+?)\s+(?:on|in)\s+youtube$", target, re.IGNORECASE)
        if re.fullmatch(r"(?:a\s+)?new\s+tab", target, re.IGNORECASE):
            resolved_url = "https://www.google.com"
            target_label = "new tab"
        elif yt_sub:
            yt_query = yt_sub.group("q").strip()
            resolved_url = f"https://www.youtube.com/results?search_query={quote_plus(yt_query)}"
            target_label = yt_query
        else:
            resolved_url = AppLauncher.resolve_web_url(target, force_search=force_search)
            target_label = target

        if not resolved_url:
            return None

        browser_name = self._canonical_browser_name(raw_browser)
        goal_text = f"Open {target_label} in {browser_name}"
        return IntentResolutionResult(
            intent_type=IntentType.APP_LAUNCH,
            intent_id="app.launch_url",
            original_request=original,
            normalized_request=clean.lower(),
            resolved_goal=goal_text,
            detected_language=detected_lang,
            confidence=0.95,
            entities=[
                Entity(name="app_name", type="application", value=browser_name, raw_text=raw_browser, confidence=0.95),
                Entity(name="url", type="url", value=resolved_url, raw_text=target, confidence=0.95),
            ],
            slots={"app_name": browser_name, "url": resolved_url, "query": target_label},
            is_negated=is_neg,
            is_follow_up=is_follow_up,
            context_references=context_refs,
            is_supported=True,
            suggested_action="open_url",
            suggested_specialist="SystemAutomationSpecialist",
        )

    def resolve(
        self,
        prompt: str,
        conversation_context: Optional[List[Dict[str, Any]]] = None,
        user_id: str = "usr_default",
        language_hint: Optional[str] = None,
        allow_model_assisted: Optional[bool] = None,
        timezone_hint: Optional[str] = None,
        memory_context: Optional[List[Dict[str, Any]]] = None,
    ) -> IntentResolutionResult:
        """
        Interprets natural language request into a validated, structured IntentResolutionResult.
        Guarantees deterministic resolution when no model is available.
        """
        original = prompt.strip()
        if not original:
            return IntentResolutionResult(
                intent_type=IntentType.UNKNOWN,
                intent_id="system.unknown",
                original_request=prompt,
                normalized_request="",
                resolved_goal="Empty request.",
                detected_language="en",
                confidence=0.0,
                is_supported=False,
                unsupported_reason="No request text provided.",
            )

        # Strip leading wake phrase ("rise", "hey fusion", etc.) if spoken inline
        stripped_prompt = self._strip_wake_prefix(original)
        if not stripped_prompt:
            detected_lang = language_hint if language_hint in ("en", "mr", "hi") else detect_language(original)
            wake_reply = (
                "Yes, I'm awake and listening. What would you like me to do?"
                if detected_lang == "en"
                else ("होय, मी ऐकत आहे. काय करू?" if detected_lang == "mr" else "हाँ, मैं सुन रहा हूँ। बताइए क्या करना है?")
            )
            return IntentResolutionResult(
                intent_type=IntentType.QUESTION,
                intent_id="general.wake_ack",
                original_request=original,
                normalized_request=original.lower(),
                resolved_goal="Acknowledge wake word",
                detected_language=detected_lang,
                confidence=0.95,
                slots={"query": original, "topic": "wake", "direct_reply": wake_reply, "provider": "builtin"},
                is_supported=True,
                suggested_action="research_topic",
                suggested_specialist="ResearchComparisonSpecialist",
            )
        original = stripped_prompt

        # User Timezone Detection
        user_tz = timezone_hint or self._detect_user_timezone(user_id)

        # 1. Multilingual Language Detection
        detected_lang = language_hint if language_hint in ("en", "mr", "hi") else detect_language(original)

        # 2. Extract Basic Linguistic Features (Negation, Cancellation, Correction)
        is_neg = extract_negation(original)
        is_cancel = extract_cancellation(original)
        is_corr, corr_new, corr_old = extract_correction(original)

        # 3. Contextual Reference Resolution
        resolved_goal, context_refs = self._resolve_context_references(
            original, conversation_context, detected_lang
        )
        is_follow_up = bool(context_refs) or any(
            phrase in original.lower()
            for phrase in ("now open", "and then", "next", "also open", "do the same thing", "again", "उघडा आता", "अब खोलो")
        )

        # 4. Check Explicit Cancellations
        if is_cancel:
            return IntentResolutionResult(
                intent_type=IntentType.CANCELLATION,
                intent_id="general.cancellation",
                original_request=original,
                normalized_request=original.lower(),
                resolved_goal="Cancel the current operation.",
                detected_language=detected_lang,
                confidence=0.98,
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
            )

        # 5. Check Explicit Corrections
        if is_corr:
            slots = {}
            if corr_new:
                slots["new_target"] = corr_new
            if corr_old:
                slots["old_target"] = corr_old

            # Check if target is an app
            if corr_new:
                app_cand = lookup_canonical_app(corr_new)
                if app_cand:
                    slots["app_name"] = app_cand[0]

            return IntentResolutionResult(
                intent_type=IntentType.CORRECTION,
                intent_id="general.correction",
                original_request=original,
                normalized_request=original.lower(),
                resolved_goal=f"Correct previous reference to '{corr_new or 'updated target'}'.",
                detected_language=detected_lang,
                confidence=0.95,
                slots=slots,
                is_negated=False,
                is_follow_up=True,
                context_references={"correction": True, **context_refs},
                is_supported=True,
            )

        # 6. Check Unsupported Domains
        unsupported_res = self._check_unsupported_domains(original, detected_lang)
        if unsupported_res:
            return unsupported_res

        # 7. Core Intent Pattern & Domain Matching
        det_result = self._match_deterministic_intent(
            original=original,
            resolved_goal=resolved_goal,
            detected_lang=detected_lang,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
            context_refs=context_refs,
            conversation_context=conversation_context,
            user_tz=user_tz,
            user_id=user_id,
        )

        # 8. Model-Assisted Resolution (Uses configured AI brain e.g. Groq on open/general/memory prompts)
        should_use_model = False
        needs_ai_brain = (
            det_result.confidence < 0.70
            or det_result.suggested_action == "execute_general"
            or det_result.intent_id == "general.question"
            or (det_result.is_follow_up and not det_result.intent_id.startswith(("gui.", "messaging.")))
        )
        if self.gateway and needs_ai_brain:
            if allow_model_assisted is True:
                should_use_model = True
            elif allow_model_assisted is None and not os.environ.get("PYTEST_CURRENT_TEST"):
                try:
                    pid, adapter = self.gateway.resolve_adapter(user_id=user_id)
                    if pid != "builtin" and adapter.get_capabilities().operational:
                        should_use_model = True
                except Exception:
                    should_use_model = False

        if should_use_model:
            try:
                model_result = self._attempt_model_assisted_resolution(
                    original,
                    conversation_context,
                    detected_lang,
                    det_result,
                    user_id=user_id,
                    memory_context=memory_context,
                )
                if model_result and model_result.confidence >= det_result.confidence:
                    return model_result
            except Exception as e:
                logger.debug(f"Model-assisted resolution bypassed ({e}); using deterministic result.")

        return det_result

    def _resolve_context_references(
        self,
        prompt: str,
        context: Optional[List[Dict[str, Any]]],
        lang: str,
    ) -> Tuple[str, Dict[str, Any]]:
        """Resolves pronouns ('it', 'that app', 'the file') from recent conversation context."""
        if not context:
            return prompt, {}

        clean_lower = prompt.lower().strip()
        refs: Dict[str, Any] = {}
        resolved = prompt

        pronoun = extract_context_pronoun(prompt)
        if not pronoun:
            return prompt, {}

        # Look for most recently referenced application in context
        target_app = self._find_last_context_app(context)
        target_file = self._find_last_context_file(context)

        # Action: close it / close that app
        if any(w in clean_lower for w in ("close", "terminate", "kill", "बंद")):
            if target_app:
                refs["referenced_app"] = target_app
                refs["pronoun"] = pronoun
                resolved = f"Close {target_app}."
                return resolved, refs

        # Action: open it / open that app
        if any(w in clean_lower for w in ("open", "launch", "उघडा", "खोलो")):
            if target_app:
                refs["referenced_app"] = target_app
                refs["pronoun"] = pronoun
                resolved = f"Open {target_app}."
                return resolved, refs

        # Action: delete it / delete that file
        if any(w in clean_lower for w in ("delete", "remove", "हटवा", "हटाओ")):
            if target_file:
                refs["referenced_file"] = target_file
                refs["pronoun"] = pronoun
                resolved = f"Delete {target_file}."
                return resolved, refs

        # Action: read it / read that file
        if any(w in clean_lower for w in ("read", "view", "वाचा", "पढ़ो")):
            if target_file:
                refs["referenced_file"] = target_file
                refs["pronoun"] = pronoun
                resolved = f"Read {target_file}."
                return resolved, refs

        return resolved, refs

    def _find_last_context_app(self, context: List[Dict[str, Any]]) -> Optional[str]:
        for turn in reversed(context):
            text = (turn.get("content") or turn.get("message") or turn.get("response") or "").lower()
            for key, data in KNOWN_APPLICATIONS.items():
                if data["canonical"].lower() in text:
                    return data["canonical"]
                for alias in data["aliases"]:
                    if alias.lower() in text:
                        return data["canonical"]
        return None

    def _find_last_context_file(self, context: List[Dict[str, Any]]) -> Optional[str]:
        file_pat = re.compile(r"\b([a-zA-Z0-9_\-]+\.[a-zA-Z0-9]{2,4})\b")
        for turn in reversed(context):
            text = (turn.get("content") or turn.get("message") or turn.get("response") or "")
            m = file_pat.search(text)
            if m:
                return m.group(1)
        return None

    def _check_unsupported_domains(self, prompt: str, lang: str) -> Optional[IntentResolutionResult]:
        """Detects domains outside FUSION-AI's real desktop capability and flags them truthfully."""
        clean_lower = prompt.lower()

        # Food & Grocery Delivery
        if re.search(r"\b(?:pizza|burger|food\s+delivery|grocery|groceries|restaurant|swiggy|zomato|order\s+food)\b", clean_lower):
            return IntentResolutionResult(
                intent_type=IntentType.UNSUPPORTED,
                intent_id="system.unsupported.food",
                original_request=prompt,
                normalized_request=clean_lower,
                resolved_goal=prompt,
                detected_language=lang,
                confidence=0.95,
                is_supported=False,
                unsupported_reason=UNSUPPORTED_DOMAINS["food_ordering"],
            )

        # Flight & Travel Booking
        if re.search(r"\b(?:book\s+(?:a\s+)?flight|flight(?:\s+ticket)?|plane\s+ticket|reserve\s+hotel|book\s+train)\b", clean_lower):
            return IntentResolutionResult(
                intent_type=IntentType.UNSUPPORTED,
                intent_id="system.unsupported.travel",
                original_request=prompt,
                normalized_request=clean_lower,
                resolved_goal=prompt,
                detected_language=lang,
                confidence=0.95,
                is_supported=False,
                unsupported_reason=UNSUPPORTED_DOMAINS["flight_booking"],
            )

        # Financial Trading
        if re.search(r"\b(?:buy\s+bitcoin|buy\s+stock|crypto\s+trade|buy\s+shares|shares\s+of|wire\s+money|trade\s+crypto|\d+\s+shares)\b", clean_lower):
            return IntentResolutionResult(
                intent_type=IntentType.UNSUPPORTED,
                intent_id="system.unsupported.finance",
                original_request=prompt,
                normalized_request=clean_lower,
                resolved_goal=prompt,
                detected_language=lang,
                confidence=0.95,
                is_supported=False,
                unsupported_reason=UNSUPPORTED_DOMAINS["financial_trading"],
            )

        # Drone / External Robotics
        if re.search(r"\b(?:drone|quadcopter|uav)\b", clean_lower):
            return IntentResolutionResult(
                intent_type=IntentType.UNSUPPORTED,
                intent_id="system.unsupported.drone",
                original_request=prompt,
                normalized_request=clean_lower,
                resolved_goal=prompt,
                detected_language=lang,
                confidence=0.95,
                is_supported=False,
                unsupported_reason=UNSUPPORTED_DOMAINS["drone_control"],
            )

        return None

    @staticmethod
    def _clean_gui_clause(clause: str) -> str:
        """Normalize casual filler words and minor speech/typing slips in desktop GUI clauses."""
        c = (clause or "").strip(" .!?")
        for _ in range(3):
            updated = re.sub(
                r"^(?:i\s+(?:said|asked(?:\s+you)?(?:\s+to)?|told\s+you(?:\s+to)?)|(?:hey\s+)?(?:fusion|rise)|can\s+you|could\s+you|would\s+you|test|now|please|just|also|so|well|ok|okay)\b[\s,:-]*",
                "",
                c,
                flags=re.IGNORECASE,
            ).strip()
            if updated == c:
                break
            c = updated
        c = re.sub(r"^the\s+(?=(?:open|launch|start|use)\b)", "", c, flags=re.IGNORECASE)
        c = re.sub(r"^(?:tell|ask)\s+(?:him|her|it)\s+to\s+", "", c, flags=re.IGNORECASE)
        c = re.sub(r"[\s,]+\b(?:got\s+it|ok|okay|please)\b$", "", c, flags=re.IGNORECASE).strip(" .!?,")
        c = re.sub(r"\bdra\b", "draw", c, flags=re.IGNORECASE)
        c = re.sub(r"\b(?:notpad|noptad|notepd)\b", "notepad", c, flags=re.IGNORECASE)
        c = re.sub(r"\b(?:panit|pait)\b", "paint", c, flags=re.IGNORECASE)
        return c.strip()

    @staticmethod
    def _parse_single_gui_clause(clause: str) -> Optional[Dict[str, Any]]:
        """Parse a single desktop GUI clause (Notepad typing, Paint drawing, or app launch)."""
        c = IntentResolver._clean_gui_clause(clause)
        if not c:
            return None

        # 1a. "open [a/the] notepad [and/then] [tell him to] write ..."
        m_np1 = re.match(
            r"^(?:(?:open|launch|start|use)\s+)?(?:a\s+|the\s+|windows\s+)?(notepad)(?:\s+(?:and|then))?\s+(?:(?:tell|ask)\s+(?:him|her|it)\s+to\s+)?(?:write|type|put|enter|jot\s+down)(?:\s+(?:there|here|inside|in\s+it|down))?\s*(.*)$",
            c,
            re.IGNORECASE,
        )
        if m_np1:
            txt = (m_np1.group(2) or "").strip()
            return {"action": "type_in_app", "parameters": {"app_name": "Notepad", "text": txt}}

        # 1b. "write <text> in/on/into [a/the] notepad"
        m_np2 = re.match(
            r"^(?:please\s+)?(?:(?:tell|ask)\s+(?:him|her|it)\s+to\s+)?(?:write|type|put|enter)\s+(.+?)\s+(?:in|on|into|inside)\s+(?:a\s+|the\s+|windows\s+)?(notepad)$",
            c,
            re.IGNORECASE,
        )
        if m_np2:
            txt = (m_np2.group(1) or "").strip()
            return {"action": "type_in_app", "parameters": {"app_name": "Notepad", "text": txt}}

        # 2a. "open [a/the] paint [and/then] [tell him to] draw ..."
        m_pt1 = re.match(
            r"^(?:(?:open|launch|start|use)\s+)?(?:a\s+|the\s+|ms\s+|microsoft\s+)?paint(?:\s+(?:and|then))?\s+(?:(?:tell|ask)\s+(?:him|her|it)\s+to\s+)?(?:draw|sketch|paint|make|create)\s*(.*)$",
            c,
            re.IGNORECASE,
        )
        if m_pt1:
            shape = (m_pt1.group(1) or "house").strip()
            shape = re.sub(r"^(?:a|an|the|one|some)\s+", "", shape, flags=re.IGNORECASE).strip() or "house"
            return {"action": "draw_in_paint", "parameters": {"shape": shape}}

        # 2b. "draw <shape> in paint" or "draw a/the <shape>"
        m_pt2 = re.match(
            r"^(?:please\s+)?(?:(?:tell|ask)\s+(?:him|her|it)\s+to\s+)?(?:draw|sketch|paint)\s+(.+?)(?:\s+(?:in|on|into|inside|with)\s+(?:a\s+|the\s+|ms\s+|microsoft\s+)?paint)?$",
            c,
            re.IGNORECASE,
        )
        if m_pt2:
            raw_shape = (m_pt2.group(1) or "").strip()
            shape = re.sub(r"^(?:a|an|the|one|some)\s+", "", raw_shape, flags=re.IGNORECASE).strip()
            if shape and "blender" not in c.lower() and (
                "paint" in c.lower()
                or re.search(r"^(?:draw|sketch)\b", c, re.IGNORECASE)
            ):
                return {"action": "draw_in_paint", "parameters": {"shape": shape}}

        # 2c. Microsoft Office (Word, Excel, PowerPoint) inside single or compound flow
        off = IntentResolver._extract_office_directive(c, c, "en", {}, False, False)
        if off and off.suggested_action in ("work_in_word", "work_in_excel", "work_in_powerpoint"):
            return {"action": off.suggested_action, "parameters": dict(off.slots)}

        # 3. Screen Vision, Media, Window, Clipboard, or Web/YouTube inside a compound chain
        sm = IntentResolver._extract_screen_and_media_directive(c, c, "en", {}, False, False)
        if sm and sm.suggested_action in ("inspect_screen", "media_control"):
            return {"action": sm.suggested_action, "parameters": dict(sm.slots)}

        wcw = IntentResolver._extract_window_clipboard_web_directive(c, c, "en", {}, False, False)
        if wcw and wcw.suggested_action in ("window_control", "clipboard_control", "play_youtube", "web_search"):
            return {"action": wcw.suggested_action, "parameters": dict(wcw.slots)}

        bld = IntentResolver._extract_blender_directive(c, c, "en", {}, False, False)
        if bld and bld.suggested_action == "blender_command":
            return {"action": "blender_command", "parameters": dict(bld.slots)}

        # 4. Standalone app launch inside a compound chain (e.g. "open calculator then ...")
        m_app = re.match(r"^(?:open|launch|start)\s+(.+)$", c, re.IGNORECASE)
        if m_app:
            app_cand = extract_app_entity(c)
            if app_cand:
                return {"action": "open_app", "parameters": {"app_name": app_cand[0]}}

        return None

    def _extract_gui_automation_directive(
        self,
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: Dict[str, Any],
        is_neg: bool,
        is_follow_up: bool,
    ) -> Optional[IntentResolutionResult]:
        """Detects single or multi-step GUI automation commands (Notepad write & Paint draw)."""
        if is_neg:
            return None

        clean_lower = clean.lower()

        # Normalize conversational fillers & split sequential desktop actions cleanly
        gui_text = self._clean_gui_clause(clean)

        raw_parts = re.split(r"\s*(?:,|;)?\s*\b(?:and\s+then|after\s+that|then)\b\s*", gui_text, flags=re.IGNORECASE)
        split_pattern = re.compile(
            r"\s+\band\b\s+(?=(?:(?:tell|ask)\s+(?:him|her|it)\s+to\s+)?(?:(?:open|launch|start)\s+(?:a\s+|the\s+|ms\s+|microsoft\s+|windows\s+)?(?:notepad|paint|calculator|chrome|blender|word|excel|powerpoint)\b|(?:draw|dra|sketch)\s+|in\s+blender\b|use\s+blender\b|render\s+(?:in\s+)?blender\b))",
            re.IGNORECASE,
        )
        parts: List[str] = []
        for rp in raw_parts:
            cur = rp.strip()
            if not cur:
                continue
            pos = 0
            for m in split_pattern.finditer(cur):
                prefix = cur[pos:m.start()].strip()
                following = cur[m.end():].strip()
                # Keep "open [the] paint and draw <shape>" as one Paint action
                if re.search(r"\bpaint$", prefix, re.IGNORECASE) and re.match(r"^(?:draw|dra|sketch)\b", following, re.IGNORECASE):
                    continue
                if prefix:
                    parts.append(prefix)
                pos = m.end()
            tail = cur[pos:].strip()
            if tail:
                parts.append(tail)

        if len(parts) >= 2:
            parsed_steps: List[Dict[str, Any]] = []
            for part in parts:
                step_spec = self._parse_single_gui_clause(part)
                if not step_spec:
                    parsed_steps = []
                    break
                parsed_steps.append(step_spec)

            if parsed_steps and any(
                s["action"] in (
                    "type_in_app",
                    "draw_in_paint",
                    "window_control",
                    "clipboard_control",
                    "play_youtube",
                    "web_search",
                    "inspect_screen",
                    "media_control",
                    "blender_command",
                    "work_in_word",
                    "work_in_excel",
                    "work_in_powerpoint",
                )
                for s in parsed_steps
            ):
                return IntentResolutionResult(
                    intent_type=IntentType.ACTION,
                    intent_id="gui.compound",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal=f"Execute {len(parsed_steps)} sequential desktop GUI actions.",
                    detected_language=detected_lang,
                    confidence=0.97,
                    slots={"steps": parsed_steps},
                    is_negated=False,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="compound_gui",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        # Single-step Notepad write or Paint draw
        single = self._parse_single_gui_clause(gui_text)
        if single and single["action"] == "type_in_app":
            app_name = single["parameters"]["app_name"]
            txt = single["parameters"]["text"]
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.type_in_app",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Open {app_name} and write text.",
                detected_language=detected_lang,
                confidence=0.97,
                entities=[Entity(name="app_name", type="application", value=app_name, raw_text=app_name)],
                slots={"app_name": app_name, "text": txt},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="type_in_app",
                suggested_specialist="SystemAutomationSpecialist",
            )

        if single and single["action"] == "draw_in_paint":
            shape = single["parameters"]["shape"]
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.draw_in_paint",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Open Paint and draw {shape}.",
                detected_language=detected_lang,
                confidence=0.97,
                entities=[Entity(name="app_name", type="application", value="Paint", raw_text="Paint")],
                slots={"shape": shape},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="draw_in_paint",
                suggested_specialist="SystemAutomationSpecialist",
            )

        return None

    @staticmethod
    def _extract_office_directive(
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: Dict[str, Any],
        is_neg: bool,
        is_follow_up: bool,
    ) -> Optional[IntentResolutionResult]:
        """Detect Microsoft Word, Excel, and PowerPoint automation directives."""
        if not clean or is_neg:
            return None

        c = IntentResolver._clean_gui_clause(clean)
        cl = c.lower().strip()
        if not cl:
            return None

        # Leave pure app open/launch/close/focus commands for app.launch / window_control
        if re.match(
            r"^(?:open|launch|start|close|exit|quit|focus|switch\s+to|minimize|maximize|snap)\s+(?:the\s+)?(?:ms\s+|microsoft\s+)?(?:word|excel|powerpoint)(?:\s+app)?[\.\!\?]*$",
            cl,
        ):
            return None

        office_specs = (
            ("work_in_word", "office.word", "Word", r"(?:ms\s+|microsoft\s+)?word\b|word\s+document|\.docx\b"),
            ("work_in_excel", "office.excel", "Excel", r"(?:ms\s+|microsoft\s+)?excel\b|excel\s+(?:sheet|workbook)|spreadsheet|workbook|\.xlsx\b"),
            ("work_in_powerpoint", "office.powerpoint", "PowerPoint", r"(?:ms\s+|microsoft\s+)?power\s*point\b|\bpptx?\b|presentation|slide\s*deck"),
        )

        for action, intent_id, app_label, app_rx in office_specs:
            # Form A: "open word and write ..." / "open excel and create ..." / "open powerpoint and make ..."
            m_open = re.match(
                rf"^(?:open|launch|start|use)\s+(?:a\s+|the\s+)?(?:{app_rx})(?:\s+(?:and|then|to|for))?\s+(.+)$",
                c,
                re.IGNORECASE,
            )
            if m_open:
                topic = (m_open.group(1) or "").strip()
                if topic and not re.match(r"^(?:app|application|now|please)$", topic, re.IGNORECASE):
                    return IntentResolutionResult(
                        intent_type=IntentType.ACTION,
                        intent_id=intent_id,
                        original_request=original,
                        normalized_request=cl,
                        resolved_goal=f"Open {app_label} and generate content: {topic}",
                        detected_language=detected_lang,
                        confidence=0.97,
                        entities=[Entity(name="app_name", type="application", value=app_label, raw_text=app_label)],
                        slots={"app_name": app_label, "prompt": topic},
                        is_negated=False,
                        is_follow_up=is_follow_up,
                        context_references=context_refs,
                        is_supported=True,
                        suggested_action=action,
                        suggested_specialist="SystemAutomationSpecialist",
                    )

            # Form B: "<work> in/on/using/with word|excel|powerpoint" or explicit artifact words ("spreadsheet", "presentation")
            has_work_verb = bool(
                re.search(
                    r"\b(?:write|type|draft|create|make|build|generate|prepare|format|add|insert|put|analyze|calculate|plot|design|do)\b",
                    cl,
                )
            )
            if has_work_verb and re.search(app_rx, cl, re.IGNORECASE):
                cleaned_topic = re.sub(
                    r"\s+(?:in|on|into|inside|using|with)\s+(?:a\s+|the\s+)?(?:ms\s+|microsoft\s+)?(?:word|excel|power\s*point|ppt)\b",
                    "",
                    c,
                    flags=re.IGNORECASE,
                ).strip() or c
                return IntentResolutionResult(
                    intent_type=IntentType.ACTION,
                    intent_id=intent_id,
                    original_request=original,
                    normalized_request=cl,
                    resolved_goal=f"Open {app_label} and generate content: {cleaned_topic}",
                    detected_language=detected_lang,
                    confidence=0.96,
                    entities=[Entity(name="app_name", type="application", value=app_label, raw_text=app_label)],
                    slots={"app_name": app_label, "prompt": cleaned_topic},
                    is_negated=False,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action=action,
                    suggested_specialist="SystemAutomationSpecialist",
                )

        return None

    @staticmethod
    def _extract_blender_directive(
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: Dict[str, Any],
        is_neg: bool,
        is_follow_up: bool,
    ) -> Optional[IntentResolutionResult]:
        """Detect Blender 3D / Blender MCP requests (creating 3D objects, materials, scene info, renders)."""
        if not clean or is_neg:
            return None
        c_norm = IntentResolver._clean_gui_clause(clean) or clean
        cl = c_norm.lower().strip()
        if "blender" not in cl:
            return None

        # Keep pure app-launch or window management commands handled by app_launch / window_control / app_close
        if re.match(r"^(?:open|launch|start|close|exit|quit|focus|switch\s+to|minimize|maximize|snap)\s+(?:the\s+)?blender(?:\s+app)?[\.\!\?]*$", cl):
            return None

        # Any modeling, scene, render, material, scripting, or MCP reference in Blender
        action_tokens = (
            "create", "make", "add", "build", "draw", "model", "sculpt", "generate",
            "render", "scene", "object", "mesh", "cube", "sphere", "cylinder", "cone",
            "torus", "house", "snowman", "monkey", "suzanne", "light", "camera",
            "color", "material", "metallic", "emission", "glow", "move", "rotate",
            "scale", "smooth", "subdivide", "mcp", "bpy", "script", "code", "inspect", "list",
            "design", "execute", "run", "write", "work", "something",
        )
        if any(re.search(rf"\b{re.escape(tok)}\b", cl) for tok in action_tokens):
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="mcp.blender",
                original_request=original,
                normalized_request=cl,
                resolved_goal=f"Execute Blender MCP action: {c_norm}",
                detected_language=detected_lang,
                confidence=0.97,
                entities=[Entity(name="app_name", type="application", value="Blender", raw_text="Blender")],
                slots={"prompt": c_norm},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="blender_command",
                suggested_specialist="SystemAutomationSpecialist",
            )
        return None

    @staticmethod
    def _extract_screen_and_media_directive(
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: Dict[str, Any],
        is_neg: bool,
        is_follow_up: bool,
    ) -> Optional[IntentResolutionResult]:
        """Detects desktop Screen Vision ('what is on my screen', 'take a screenshot') and Windows Media/Volume controls."""
        if not clean or is_neg:
            return None
        cl = clean.lower().strip()

        # 1. Screen Vision / Screenshot
        is_screen = (
            any(
                phrase in cl
                for phrase in (
                    "what is on my screen",
                    "what's on my screen",
                    "whats on my screen",
                    "look at my screen",
                    "check my screen",
                    "read my screen",
                    "analyze my screen",
                    "analyse my screen",
                    "describe my screen",
                    "explain my screen",
                    "what error is on my screen",
                    "take a screenshot",
                    "take screenshot",
                    "capture screen",
                    "capture my screen",
                    "screenshot",
                )
            )
            or bool(re.search(r"\b(?:what|explain|read|summarize|describe|fix)\b.*\b(?:on\s+(?:the\s+|my\s+)?screen)\b", cl))
        )
        if is_screen:
            analyze = not (cl in ("take a screenshot", "take screenshot", "screenshot", "capture screen", "capture my screen"))
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.inspect_screen",
                original_request=original,
                normalized_request=cl,
                resolved_goal="Capture and analyze current Windows screen.",
                detected_language=detected_lang,
                confidence=0.97,
                slots={"question": clean, "analyze": analyze},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="inspect_screen",
                suggested_specialist="SystemAutomationSpecialist",
            )

        # 2. Windows Volume & Media Controls
        vol_steps = 5
        m_num = re.search(r"\b(\d{1,2})\b", cl)
        if m_num:
            vol_steps = max(1, min(20, int(m_num.group(1))))

        media_cmd = None
        if any(p in cl for p in ("volume up", "increase volume", "turn up volume", "louder", "raise volume", "sound up")):
            media_cmd = "volume_up"
        elif any(p in cl for p in ("volume down", "decrease volume", "turn down volume", "lower volume", "quieter", "sound down")):
            media_cmd = "volume_down"
        elif re.search(r"\bunmute\b", cl):
            media_cmd = "unmute"
        elif re.search(r"\bmute\b", cl) and any(w in cl for w in ("mute", "audio", "sound", "volume", "pc", "speaker")):
            media_cmd = "mute"
        elif any(p in cl for p in ("next song", "next track", "skip song", "skip track")):
            media_cmd = "next_track"
        elif any(p in cl for p in ("previous song", "previous track", "prev song", "prev track", "last song")):
            media_cmd = "prev_track"
        elif any(p in cl for p in ("play pause", "play/pause", "pause music", "pause song", "pause media", "pause video", "resume music", "resume song", "play music")):
            media_cmd = "play_pause"
        elif any(p in cl for p in ("stop music", "stop song", "stop media")):
            media_cmd = "stop"

        if media_cmd:
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.media_control",
                original_request=original,
                normalized_request=cl,
                resolved_goal=f"Execute Windows media control '{media_cmd}'.",
                detected_language=detected_lang,
                confidence=0.97,
                slots={"command": media_cmd, "steps": vol_steps},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="media_control",
                suggested_specialist="SystemAutomationSpecialist",
            )

        return None

    @staticmethod
    def _extract_window_clipboard_web_directive(
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: Dict[str, Any],
        is_neg: bool,
        is_follow_up: bool,
    ) -> Optional[IntentResolutionResult]:
        """Detects window management, clipboard actions, YouTube playback, and live web search."""
        if not clean or is_neg:
            return None
        cl = clean.lower().strip()
        stripped = re.sub(r"^(?:please\s+|can\s+you\s+|could\s+you\s+)", "", clean, flags=re.IGNORECASE).strip()
        sl = stripped.lower()

        # 1. Direct YouTube Video/Music Play ("play lofi beats on youtube", "youtube beliver", "watch X on youtube")
        m_yt = re.match(
            r"^(?:play|watch|stream|open)\s+(?P<q>.+?)\s+(?:on|in)\s+youtube(?:\s+(?:on|in)\s+(?P<browser>google\s+chrome|chrome|microsoft\s+edge|edge|firefox|brave))?[\.\!\?]*$",
            stripped,
            re.IGNORECASE,
        ) or re.match(
            r"^youtube\s+(?:play\s+)?(?P<q>.+?)[\.\!\?]*$",
            stripped,
            re.IGNORECASE,
        )
        if m_yt:
            yt_q = (m_yt.group("q") or "").strip()
            # Avoid stealing bare "open youtube" or "open youtube on chrome"
            if yt_q and yt_q.lower() not in ("youtube", "music", "video"):
                raw_br = m_yt.groupdict().get("browser") or "Chrome"
                browser_name = IntentResolver._canonical_browser_name(raw_br)
                return IntentResolutionResult(
                    intent_type=IntentType.APP_LAUNCH,
                    intent_id="gui.play_youtube",
                    original_request=original,
                    normalized_request=cl,
                    resolved_goal=f"Play '{yt_q}' on YouTube in {browser_name}.",
                    detected_language=detected_lang,
                    confidence=0.97,
                    slots={"query": yt_q, "app_name": browser_name},
                    is_negated=False,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="play_youtube",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        # 2. Clipboard Controls ("read clipboard", "what is in my clipboard", "summarize clipboard", "copy <text>")
        if (
            any(
                p in sl
                for p in (
                    "what is in my clipboard",
                    "what's in my clipboard",
                    "whats in my clipboard",
                    "read clipboard",
                    "read my clipboard",
                    "show clipboard",
                    "check clipboard",
                )
            )
        ):
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.clipboard_control",
                original_request=original,
                normalized_request=cl,
                resolved_goal="Read current Windows clipboard contents.",
                detected_language=detected_lang,
                confidence=0.97,
                slots={"command": "read", "text": ""},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="clipboard_control",
                suggested_specialist="SystemAutomationSpecialist",
            )

        if any(
            p in sl
            for p in (
                "summarize clipboard",
                "summarize my clipboard",
                "explain clipboard",
                "explain my clipboard",
                "explain what i copied",
                "summarize what i copied",
            )
        ):
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.clipboard_control",
                original_request=original,
                normalized_request=cl,
                resolved_goal="Summarize Windows clipboard contents with AI.",
                detected_language=detected_lang,
                confidence=0.97,
                slots={"command": "summarize", "text": ""},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="clipboard_control",
                suggested_specialist="SystemAutomationSpecialist",
            )

        m_copy = re.match(
            r"^copy\s+(?:this\s*(?:to\s+(?:my\s+)?clipboard)?\s*:\s*|text\s*:\s*)?(?P<text>.+?)(?:\s+to\s+(?:my\s+)?clipboard)?[\.\!\?]*$",
            stripped,
            re.IGNORECASE,
        )
        if m_copy and not sl.startswith("copy file"):
            copy_text = (m_copy.group("text") or "").strip().strip('"\'')
            if copy_text:
                return IntentResolutionResult(
                    intent_type=IntentType.ACTION,
                    intent_id="gui.clipboard_control",
                    original_request=original,
                    normalized_request=cl,
                    resolved_goal="Copy text to Windows clipboard.",
                    detected_language=detected_lang,
                    confidence=0.96,
                    slots={"command": "copy", "text": copy_text},
                    is_negated=False,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="clipboard_control",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        # 3. Window Management ("list open windows", "switch to Chrome", "snap Notepad left", "minimize Chrome", "maximize Paint")
        if any(
            p in sl
            for p in (
                "list open windows",
                "list windows",
                "what windows are open",
                "which windows are open",
                "show open windows",
                "what apps are open",
            )
        ):
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.window_control",
                original_request=original,
                normalized_request=cl,
                resolved_goal="List currently open desktop windows.",
                detected_language=detected_lang,
                confidence=0.97,
                slots={"command": "list", "target": ""},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="window_control",
                suggested_specialist="SystemAutomationSpecialist",
            )

        if any(p in sl for p in ("minimize all", "minimize everything", "show desktop")):
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.window_control",
                original_request=original,
                normalized_request=cl,
                resolved_goal="Minimize all desktop windows.",
                detected_language=detected_lang,
                confidence=0.97,
                slots={"command": "minimize_all", "target": ""},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="window_control",
                suggested_specialist="SystemAutomationSpecialist",
            )

        m_snap = re.match(
            r"^(?:snap|tile|move)\s+(?P<target>.+?)\s+(?:window\s+)?(?:to\s+(?:the\s+)?)?(?P<side>left|right)[\.\!\?]*$",
            stripped,
            re.IGNORECASE,
        )
        if m_snap:
            w_cmd = "snap_left" if m_snap.group("side").lower() == "left" else "snap_right"
            w_target = (m_snap.group("target") or "").strip()
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="gui.window_control",
                original_request=original,
                normalized_request=cl,
                resolved_goal=f"Snap '{w_target}' window {m_snap.group('side').lower()}.",
                detected_language=detected_lang,
                confidence=0.97,
                slots={"command": w_cmd, "target": w_target},
                is_negated=False,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="window_control",
                suggested_specialist="SystemAutomationSpecialist",
            )

        m_win = re.match(
            r"^(?P<verb>switch\s+to|focus(?:\s+on)?|bring|minimize|minimise|maximize|maximise)\s+(?P<target>.+?)(?:\s+to\s+front|\s+window)?[\.\!\?]*$",
            stripped,
            re.IGNORECASE,
        )
        if m_win:
            v = m_win.group("verb").lower()
            w_target = (m_win.group("target") or "").strip()
            w_cmd = "focus" if ("switch" in v or "focus" in v or "bring" in v) else ("minimize" if "minim" in v else "maximize")
            if w_target:
                return IntentResolutionResult(
                    intent_type=IntentType.ACTION,
                    intent_id="gui.window_control",
                    original_request=original,
                    normalized_request=cl,
                    resolved_goal=f"{w_cmd.capitalize()} '{w_target}' window.",
                    detected_language=detected_lang,
                    confidence=0.96,
                    slots={"command": w_cmd, "target": w_target},
                    is_negated=False,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="window_control",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        # 4. Explicit Live Web Search ("search web for ...", "google ...", "search online ...", "latest news on ...")
        m_web = (
            re.match(
                r"^(?:search\s+(?:the\s+)?(?:web|internet|online|google)\s+(?:for|about)?|web\s+search\s+(?:for)?|google(?:\s+for)?)\s+(?P<q>.+?)[\.\!\?]*$",
                stripped,
                re.IGNORECASE,
            )
            or re.match(
                r"^(?:look\s+up|search\s+for)\s+(?P<q>.+?)\s+(?:online|on\s+(?:the\s+)?web|on\s+google)[\.\!\?]*$",
                stripped,
                re.IGNORECASE,
            )
            or re.match(
                r"^(?:what\s+(?:is|are)\s+the\s+)?(?:latest|breaking|today'?s|current)\s+(?:news(?:\s+(?:on|about))?|updates?(?:\s+(?:on|about))?)\s*(?P<q>.+?)[\.\!\?]*$",
                stripped,
                re.IGNORECASE,
            )
        )
        if m_web and "memory" not in sl:
            web_q = (m_web.group("q") or "").strip()
            if not web_q and "news" in sl:
                web_q = "latest world tech news"
            if web_q:
                open_browser = sl.startswith("google ")
                return IntentResolutionResult(
                    intent_type=IntentType.SEARCH,
                    intent_id="web.search",
                    original_request=original,
                    normalized_request=cl,
                    resolved_goal=f"Search live web for '{web_q}'.",
                    detected_language=detected_lang,
                    confidence=0.96,
                    slots={"query": web_q, "open_browser": open_browser, "app_name": "Chrome"},
                    is_negated=False,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="web_search",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        return None

    @staticmethod
    def _split_whatsapp_recipients(raw_recipient: str) -> List[str]:
        """Splits multi-recipient strings ('Rahul, Priya and +9198...') into clean ordered recipients."""
        cleaned = re.sub(r"\s+(?:on|in|via)\s+whatsapp$", "", (raw_recipient or "").strip(), flags=re.IGNORECASE).strip()
        if not cleaned:
            return []
        cleaned = re.sub(r"^(?:both|to)\s+", "", cleaned, flags=re.IGNORECASE).strip()
        parts = re.split(r"\s*(?:,|&|\ba+nd\b)\s*", cleaned, flags=re.IGNORECASE)
        recipients: List[str] = []
        seen = set()
        for p in parts:
            cand = re.sub(r"\s+", " ", p.strip(" .!?:;\"'"))
            if not cand or cand.lower() in ("and", "aand", "both", "them"):
                continue
            key = cand.lower()
            if key not in seen:
                seen.add(key)
                recipients.append(cand)
        return recipients

    @staticmethod
    def _extract_whatsapp_directive(
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: Dict[str, Any],
        is_neg: bool,
        is_follow_up: bool,
    ) -> Optional[IntentResolutionResult]:
        """Detects WhatsApp formal messaging commands (single or multiple recipients) like 'send message to Rahul and Priya saying ...'."""
        if not clean or re.search(r"\b(?:sms|email|mail)\b", clean, re.IGNORECASE):
            return None

        # Strip trailing 'on whatsapp' / 'in whatsapp' / 'via whatsapp' qualifier if present
        norm = re.sub(r"\s+(?:on|in|via|using)\s+whatsapp[\.\!\?]*$", "", clean, flags=re.IGNORECASE).strip()

        recipient_raw = ""
        raw_message = ""
        recip_pat = r"(?P<recipient>[A-Za-z0-9+][A-Za-z0-9\s,&+\-]{0,95}?)"

        # Pattern 1: Explicit connector ("saying", "that", "about", "tell him/her/them", ":")
        m1 = re.match(
            rf"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:send\s+(?:a\s+|an\s+)?(?:formal\s+)?(?:whatsapp\s+)?(?:message|msg|text)|message|text|whatsapp)\s+(?:to\s+)?{recip_pat}\s+(?:on\s+whatsapp\s+)?(?:saying(?:\s+that)?|that|about|for|tell(?:ing)?\s+(?:him|her|them)(?:\s+that)?|:)\s+(?P<message>.+)$",
            norm,
            re.IGNORECASE,
        )
        if m1:
            recipient_raw = m1.group("recipient").strip()
            raw_message = m1.group("message").strip()
        else:
            # Pattern 2: Explicit WhatsApp phrase without connector ("send whatsapp to Rahul I am late")
            m2 = re.match(
                r"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:send\s+(?:a\s+)?whatsapp(?:\s+(?:message|msg|text))?\s+to|whatsapp(?:\s+(?:message|msg|text))?\s+(?:to\s+)?)\s*(?P<recipient>[A-Za-z0-9+][A-Za-z0-9+]{0,25})\s+(?P<message>.+)$",
                clean,
                re.IGNORECASE,
            )
            if m2:
                recipient_raw = m2.group("recipient").strip()
                raw_message = m2.group("message").strip()
            else:
                # Pattern 3: Recipient(s) only ("send message to Rahul and Priya") -> ask for message body
                m3 = re.match(
                    rf"^(?:please\s+|can\s+you\s+|could\s+you\s+)?send\s+(?:a\s+|an\s+)?(?:whatsapp\s+)?(?:message|msg|text)\s+to\s+{recip_pat}[\.\!\?]*$",
                    norm,
                    re.IGNORECASE,
                )
                if m3:
                    recipient_raw = m3.group("recipient").strip()
                    recipients = IntentResolver._split_whatsapp_recipients(recipient_raw)
                    if not recipients:
                        return None
                    recipient_display = ", ".join(recipients)
                    return IntentResolutionResult(
                        intent_type=IntentType.ACTION,
                        intent_id="messaging.whatsapp_send",
                        original_request=original,
                        normalized_request=clean.lower(),
                        resolved_goal=f"Send formal WhatsApp message to {recipient_display}.",
                        detected_language=detected_lang,
                        confidence=0.88,
                        entities=[Entity(name="recipient", type="person", value=r, raw_text=r, confidence=0.90) for r in recipients],
                        slots={"recipient": recipient_display, "recipients": recipients, "channel": "whatsapp"},
                        missing_slots=["message"],
                        ambiguity_detected=True,
                        ambiguity_reasons=["Message content was not specified."],
                        requires_clarification=True,
                        clarification_question=f"What message would you like me to send to {recipient_display} on WhatsApp?",
                        is_negated=is_neg,
                        is_follow_up=is_follow_up,
                        context_references=context_refs,
                        is_supported=True,
                        suggested_action="send_whatsapp",
                        suggested_specialist="SystemAutomationSpecialist",
                    )

        if not recipient_raw or not raw_message:
            return None

        recipients = IntentResolver._split_whatsapp_recipients(recipient_raw)
        if not recipients:
            return None
        recipient_display = ", ".join(recipients)

        return IntentResolutionResult(
            intent_type=IntentType.ACTION,
            intent_id="messaging.whatsapp_send",
            original_request=original,
            normalized_request=clean.lower(),
            resolved_goal=f"Format and send WhatsApp message to {recipient_display}",
            detected_language=detected_lang,
            confidence=0.95,
            entities=[
                *[Entity(name="recipient", type="person", value=r, raw_text=r, confidence=0.95) for r in recipients],
                Entity(name="message", type="text", value=raw_message, raw_text=raw_message, confidence=0.95),
            ],
            slots={
                "recipient": recipient_display,
                "recipients": recipients,
                "message": raw_message,
                "channel": "whatsapp",
            },
            is_negated=is_neg,
            is_follow_up=is_follow_up,
            context_references=context_refs,
            is_supported=True,
            suggested_action="send_whatsapp",
            suggested_specialist="SystemAutomationSpecialist",
        )

    @staticmethod
    def _extract_whatsapp_retry_directive(
        clean: str,
        original: str,
        detected_lang: str,
        context_refs: Dict[str, Any],
        is_neg: bool,
        is_follow_up: bool,
        user_id: str = "usr_local",
        conversation_context: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[IntentResolutionResult]:
        """Detects non-delivery complaints / retry requests ('didn't get the message', 'try again') and retries last send_whatsapp."""
        if not clean:
            return None
        low = clean.lower()
        retry_complaint = bool(
            re.search(
                r"\b(?:did\s+not\s+get|didn'?t\s+get|not\s+received|didn'?t\s+receive|not\s+sent|not\s+sended|"
                r"wasn'?t\s+sent|didn'?t\s+send|didnt\s+send|didn'?t\s+do\s+anything|didnt\s+do\s+anything|"
                r"try\s+again|resend|send\s+(?:it\s+)?again)\b",
                low,
            )
        )
        if not retry_complaint:
            return None

        mentions_msg = bool(re.search(r"\b(?:message|msg|text|whatsapp)\b", low))
        ctx_blob = " ".join(str(m.get("content") or "") for m in (conversation_context or [])[-6:]).lower()
        has_recent_wa_ctx = "whatsapp" in ctx_blob
        if not (mentions_msg or has_recent_wa_ctx or "try again" in low or "resend" in low):
            return None

        recipient = ""
        raw_message = ""
        try:
            import json
            from backend.core.database import get_db

            uid_list = [user_id]
            if user_id in ("usr_commander_seed", "commander", "local_guest"):
                uid_list = ["usr_commander_seed", "local_guest"]
            placeholders = ",".join("?" for _ in uid_list)
            with get_db() as conn:
                row = conn.execute(
                    f"""
                    SELECT ts.parameters_json
                    FROM task_steps ts
                    JOIN task_executions te ON ts.task_id = te.id
                    WHERE ts.action = 'send_whatsapp' AND te.user_id IN ({placeholders})
                    ORDER BY ts.rowid DESC LIMIT 1
                    """,
                    tuple(uid_list),
                ).fetchone()
                if row and row["parameters_json"]:
                    params = json.loads(row["parameters_json"])
                    recipient = str(params.get("recipient") or "").strip()
                    raw_message = str(params.get("message") or "").strip()
                    prev_recipients = params.get("recipients")
        except Exception:
            prev_recipients = None
            pass

        if not (recipient and raw_message):
            return None

        recipients = (
            [str(r).strip() for r in prev_recipients if str(r).strip()]
            if isinstance(prev_recipients, list) and prev_recipients
            else IntentResolver._split_whatsapp_recipients(recipient)
        )
        return IntentResolutionResult(
            intent_type=IntentType.ACTION,
            intent_id="messaging.whatsapp_send",
            original_request=original,
            normalized_request=low,
            resolved_goal=f"Retry sending WhatsApp message to {recipient}",
            detected_language=detected_lang,
            confidence=0.95,
            entities=[
                *[Entity(name="recipient", type="person", value=r, raw_text=r, confidence=0.95) for r in (recipients or [recipient])],
                Entity(name="message", type="text", value=raw_message, raw_text=raw_message, confidence=0.95),
            ],
            slots={
                "recipient": recipient,
                "recipients": recipients or [recipient],
                "message": raw_message,
                "channel": "whatsapp",
                "is_retry": True,
            },
            is_negated=False,
            is_follow_up=True,
            context_references=context_refs,
            is_supported=True,
            suggested_action="send_whatsapp",
            suggested_specialist="SystemAutomationSpecialist",
        )

    def _match_deterministic_intent(
        self,
        original: str,
        resolved_goal: str,
        detected_lang: str,
        is_neg: bool,
        is_follow_up: bool,
        context_refs: Dict[str, Any],
        conversation_context: Optional[List[Dict[str, Any]]],
        user_tz: str = "UTC",
        user_id: str = "usr_local",
    ) -> IntentResolutionResult:
        """Core taxonomy pattern matching engine."""
        clean = resolved_goal.strip()
        clean_lower = clean.lower()

        # ── A. General Conversation (Greetings, Thanks, Status) ───────────────
        # ── Multi-Agent / Supervisor Workflows (Phase 11) ─────────────────────
        if (
            clean_lower.startswith(("workflow:", "supervisor:", "multi-agent:", "multiagent:"))
            or "coordinate workflow" in clean_lower
            or "multi-agent workflow" in clean_lower
            or (
                (" and " in clean_lower or " then " in clean_lower)
                and any(w in clean_lower for w in ("research", "search", "telemetry", "metric", "system status", "investigate"))
                and any(w in clean_lower for w in ("save note", "create note", "take note", "note with", "reminder", "create task", "add task"))
            )
        ):
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="orchestration.multi_agent.workflow",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Coordinate multi-agent workflow: {clean}",
                detected_language=detected_lang,
                confidence=0.95,
                slots={"prompt": clean},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="coordinate_multi_agent_workflow",
                suggested_specialist="SupervisorSpecialist",
            )

        greeting_patterns = [
            r"^(?:(?:hi|hello|hey|namaste|namaskar|नमस्कार|नमस्ते)[\s,]+)?(?:how\s+are\s+you|how's\s+it\s+going|good\s+morning|good\s+evening|good\s+afternoon|तू\s+कसा\s+आहेस|तू\s+कशी\s+आहेस|आप\s+कैसे\s+हैं|तुम\s+कैसे\s+हो)[\.\!\?]*$",
            r"^(?:hi|hello|hey|namaste|namaskar|good\s+morning|good\s+evening|good\s+afternoon|नमस्कार|नमस्ते|प्रणाम)[\.\!\?,]*$",
            r"^(?:thanks|thank\s+you|dhanyawad|shukriya|धन्यवाद|आभार|शुक्रिया)[\.\!\?]*$",
        ]
        for pat in greeting_patterns:
            if re.match(pat, clean_lower):
                return IntentResolutionResult(
                    intent_type=IntentType.CONVERSATION,
                    intent_id="general.conversation",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Engage in general polite conversation.",
                    detected_language=detected_lang,
                    confidence=0.96,
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                )

        # ── B. Memory: Remember Directives & Contact Saves ───────────────────
        remember_match = re.search(
            r"^(?:remember(?:\s+that)?|save\s+(?:memory|contact|number|phone)(?:\s+(?:that|as|for))?|add\s+contact(?:\s+(?:for|as))?|store\s+contact(?:\s+(?:for|as))?|keep\s+in\s+mind\s+that|कृपया\s+लक्षात\s+ठेवा\s+की|लक्षात\s+ठेवा\s+की|याद\s+रखना\s+कि|याद\s+रखो\s+कि)\s+(.+)$",
            clean,
            flags=re.IGNORECASE,
        )
        contact_fact_content: Optional[str] = None
        if remember_match:
            contact_fact_content = remember_match.group(1).strip()
        elif not re.match(r"^(?:send|whatsapp|message|msg|text|call)\b", clean_lower):
            from backend.core.memory.service import extract_contact_from_text
            if extract_contact_from_text(clean):
                contact_fact_content = clean

        if contact_fact_content:
            return IntentResolutionResult(
                intent_type=IntentType.MEMORY,
                intent_id="memory.remember",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Remember user fact: {contact_fact_content}",
                detected_language=detected_lang,
                confidence=0.98,
                entities=[Entity(name="memory_content", type="fact", value=contact_fact_content, raw_text=contact_fact_content)],
                slots={"content": contact_fact_content},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="create_memory",
                suggested_specialist="MemorySpecialist",
            )

        # Check for do-not-remember directive
        if is_neg and any(w in clean_lower for w in ("remember", "लक्षात", "याद")):
            return IntentResolutionResult(
                intent_type=IntentType.MEMORY,
                intent_id="memory.forget",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal="Do not remember or store this information.",
                detected_language=detected_lang,
                confidence=0.98,
                is_negated=True,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
            )

        # Memory recall
        if any(
            w in clean_lower
            for w in (
                "what did i do",
                "previous tasks",
                "what did i ask you to remember",
                "what do you remember",
                "search memory",
                "search my memory",
                "check memory",
                "check my memory",
                "show my memories",
                "what did i just say",
                "what was my last task",
                "मागील कामे",
                "इतिहास",
                "पिछला काम",
                "आठवते का",
            )
        ):
            return IntentResolutionResult(
                intent_type=IntentType.MEMORY,
                intent_id="memory.recall",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal="Search personal conversation and task memory.",
                detected_language=detected_lang,
                confidence=0.92,
                slots={"query": original},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="search_memory",
                suggested_specialist="MemorySpecialist",
            )

        # ── B1.5. WhatsApp Formal Messaging ("send message to Rahul saying ...") ─
        wa_directive = self._extract_whatsapp_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
        )
        if wa_directive:
            return wa_directive

        wa_retry = self._extract_whatsapp_retry_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
            user_id=user_id,
            conversation_context=conversation_context,
        )
        if wa_retry:
            return wa_retry

        # ── B1.5 Window, Clipboard, YouTube Play & Live Web Search Directives ─
        wcw_directive = self._extract_window_clipboard_web_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
        )
        if wcw_directive:
            return wcw_directive

        # ── B2. Browser URL / Search Directives ("open youtube on chrome") ───
        url_directive = self._extract_browser_url_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
        )
        if url_directive:
            return url_directive

        # ── B3. Desktop GUI Automation (Notepad Typing & Paint Drawing) ───────
        gui_directive = self._extract_gui_automation_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
        )
        if gui_directive:
            return gui_directive

        # ── B3.5 Blender 3D MCP Directives ───────────────────────────────────
        blender_directive = self._extract_blender_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
        )
        if blender_directive:
            return blender_directive

        # ── B3.75 Microsoft Office Automation (Word, Excel, PowerPoint) ──────
        office_directive = self._extract_office_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
        )
        if office_directive:
            return office_directive

        # ── B4. Screen Vision & Windows Media/Volume Controls ─────────────────
        screen_media_directive = self._extract_screen_and_media_directive(
            clean=clean,
            original=original,
            detected_lang=detected_lang,
            context_refs=context_refs,
            is_neg=is_neg,
            is_follow_up=is_follow_up,
        )
        if screen_media_directive:
            return screen_media_directive

        # ── C. Application Launching & Closing ────────────────────────────────
        app_entity = extract_app_entity(clean)

        # Check for application launch intent
        is_launch_phrase = any(w in clean_lower for w in ("open", "launch", "start", "run", "उघडा", "सुरू करा", "खोलो", "चालू करो", "ughada", "kholo"))
        is_close_phrase = any(w in clean_lower for w in ("close", "terminate", "kill", "exit", "quit", "बंद करा", "बंद करो", "हटाओ", "band kara", "band karo"))

        if is_launch_phrase and not is_close_phrase:
            if app_entity:
                canonical, raw, conf = app_entity
                goal_text = f"Open {canonical}" if detected_lang == "en" else (f"{canonical} उघडा" if detected_lang == "mr" else f"{canonical} खोलो")
                return IntentResolutionResult(
                    intent_type=IntentType.APP_LAUNCH,
                    intent_id="app.launch",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal=goal_text if context_refs else original,
                    detected_language=detected_lang,
                    confidence=conf,
                    entities=[Entity(name="app_name", type="application", value=canonical, raw_text=raw, confidence=conf)],
                    slots={"app_name": canonical},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="open_app",
                    suggested_specialist="SystemAutomationSpecialist",
                )
            else:
                # User said "Open" or "Launch" with no target app! Missing required slot
                clarify_q = self._get_clarification_question("app_name", detected_lang)
                return IntentResolutionResult(
                    intent_type=IntentType.APP_LAUNCH,
                    intent_id="app.launch",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Launch application (target unspecified).",
                    detected_language=detected_lang,
                    confidence=0.60,
                    missing_slots=["app_name"],
                    ambiguity_detected=True,
                    ambiguity_reasons=["Target application was not specified."],
                    requires_clarification=True,
                    clarification_question=clarify_q,
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="open_app",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        if is_close_phrase:
            if app_entity:
                canonical, raw, conf = app_entity
                goal_text = f"Close {canonical}" if detected_lang == "en" else (f"{canonical} बंद करा" if detected_lang == "mr" else f"{canonical} बंद करो")
                return IntentResolutionResult(
                    intent_type=IntentType.APP_CLOSE,
                    intent_id="app.close",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal=goal_text if context_refs else original,
                    detected_language=detected_lang,
                    confidence=conf,
                    entities=[Entity(name="app_name", type="application", value=canonical, raw_text=raw, confidence=conf)],
                    slots={"app_name": canonical},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="close_app",
                    suggested_specialist="SystemAutomationSpecialist",
                )
            else:
                clarify_q = (
                    "Which application would you like me to close?"
                    if detected_lang == "en"
                    else ("तुम्हाला कोणते ॲप्लिकेशन बंद करायचे आहे?" if detected_lang == "mr" else "आप कौन सा एप्लिकेशन बंद करना चाहते हैं?")
                )
                return IntentResolutionResult(
                    intent_type=IntentType.APP_CLOSE,
                    intent_id="app.close",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Close application (target unspecified).",
                    detected_language=detected_lang,
                    confidence=0.60,
                    missing_slots=["app_name"],
                    ambiguity_detected=True,
                    ambiguity_reasons=["Application to close was not specified."],
                    requires_clarification=True,
                    clarification_question=clarify_q,
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="close_app",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        # Check if user asked whether an app is installed (e.g. "is notepad installed", "check app chrome")
        if app_entity and any(w in clean_lower for w in ("installed", "check app", "उपलब्ध", "इंस्टॉल")):
            canonical, raw, conf = app_entity
            return IntentResolutionResult(
                intent_type=IntentType.APP_CHECK,
                intent_id="app.check",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Check if '{canonical}' is installed.",
                detected_language=detected_lang,
                confidence=0.95,
                entities=[Entity(name="app_name", type="application", value=canonical, raw_text=raw, confidence=conf)],
                slots={"app_name": canonical},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="check_app",
                suggested_specialist="SystemAutomationSpecialist",
            )

        # Check if user mentioned only an app name (e.g. "Notepad", "Calculator")
        if (
            app_entity
            and len(clean.split()) <= 2
            and not re.search(r"\b(?:list|show|check|find|read|delete|write|file|files)\b", clean_lower)
        ):
            canonical, raw, conf = app_entity
            return IntentResolutionResult(
                intent_type=IntentType.APP_LAUNCH,
                intent_id="app.launch",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Launch application {canonical}.",
                detected_language=detected_lang,
                confidence=conf * 0.9,
                entities=[Entity(name="app_name", type="application", value=canonical, raw_text=raw, confidence=conf)],
                slots={"app_name": canonical},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="open_app",
                suggested_specialist="SystemAutomationSpecialist",
            )

        # ── D. Productivity: Tasks, Reminders, Notes, Briefings ───────────────
        # Note (colon-prefixed or natural language: "Create a note titled X with content Y", "Take a note ...", etc.)
        m_note_nat = re.match(
            r"^(?:please\s+)?(?:create|make|take|write|add|save|jot(?:\s+down)?)\s+(?:a\s+|an\s+|new\s+)?note\s+(?:titled|called|named|heading)\s+[\"']?(.+?)[\"']?\s+(?:with\s+(?:content|body|text)|saying|content)\s*[:\-]?\s*(.+)$",
            clean,
            re.IGNORECASE,
        )
        m_note_simple = (
            re.search(r"^(?:note|quick note|save note|नोंद|टीप|नोट लिखो|नोट बनाओ)\s*[:\s]\s*(.+)$", clean, re.IGNORECASE)
            or re.match(
                r"^(?:please\s+)?(?:create|make|take|write|add|save)\s+(?:a\s+|an\s+|new\s+)?note\s*(?:about|on|for|saying|titled|called|:)?\s*(.+)$",
                clean,
                re.IGNORECASE,
            )
        )
        if m_note_nat:
            note_title = m_note_nat.group(1).strip().strip("\"'")
            note_content = m_note_nat.group(2).strip()
            return IntentResolutionResult(
                intent_type=IntentType.PRODUCTIVITY,
                intent_id="productivity.create_note",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Save note '{note_title}': {note_content}",
                detected_language=detected_lang,
                confidence=0.96,
                entities=[
                    Entity(name="note_title", type="text", value=note_title, raw_text=note_title),
                    Entity(name="note_content", type="text", value=note_content, raw_text=note_content),
                ],
                slots={"title": note_title, "content": note_content},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="create_note",
                suggested_specialist="ProductivitySpecialist",
            )
        if m_note_simple:
            note_text = m_note_simple.group(1).strip()
            # Handle inline "Title: content" or "Title - content"
            if ":" in note_text and len(note_text.split(":", 1)[0].strip()) <= 50:
                p_title, p_content = note_text.split(":", 1)
                note_title = p_title.strip() or note_text[:40]
                note_content = p_content.strip() or note_text
            else:
                note_title = note_text[:40]
                note_content = note_text
            return IntentResolutionResult(
                intent_type=IntentType.PRODUCTIVITY,
                intent_id="productivity.create_note",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Save note: {note_text}",
                detected_language=detected_lang,
                confidence=0.96,
                entities=[Entity(name="note_title", type="text", value=note_title, raw_text=note_text)],
                slots={"title": note_title, "content": note_content},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="create_note",
                suggested_specialist="ProductivitySpecialist",
            )

        # Automation Control: Pause / Resume
        if any(w in clean_lower for w in ("automation", "ऑटोमेशन")):
            if any(w in clean_lower for w in ("pause", "थांबवा", "रोक", "बंद")):
                return IntentResolutionResult(
                    intent_type=IntentType.AUTOMATION,
                    intent_id="automation.pause",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Pause scheduled automation execution.",
                    detected_language=detected_lang,
                    confidence=0.92,
                    slots={"action": "pause"},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="pause_automation",
                    suggested_specialist="SystemAutomationSpecialist",
                )
            if any(w in clean_lower for w in ("resume", "सुरू", "शुरू", "चालू")):
                return IntentResolutionResult(
                    intent_type=IntentType.AUTOMATION,
                    intent_id="automation.resume",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Resume scheduled automation execution.",
                    detected_language=detected_lang,
                    confidence=0.92,
                    slots={"action": "resume"},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="resume_automation",
                    suggested_specialist="SystemAutomationSpecialist",
                )

        # Reminder Follow-Up Answer (if prior assistant turn asked what to remind about)
        reminder_clarify_follow_up = False
        if conversation_context and not is_neg and not any(w in clean_lower for w in ("cancel", "stop", "nevermind")):
            for turn in reversed(conversation_context[-2:]):
                if isinstance(turn, dict) and turn.get("role") == "assistant":
                    last_a = str(turn.get("content") or turn.get("text") or "").lower()
                    if any(q in last_a for q in ("what would you like me to remind you about", "आठवण करून द्यायची", "किस बारे में रिमाइंडर")):
                        reminder_clarify_follow_up = True
                    break

        # Reminder Management
        if reminder_clarify_follow_up or any(w in clean_lower for w in ("remind", "reminder", "स्मरणपत्र", "आठवण", "याद दिलाना", "याद दिलाओ")):
            # A. List Reminders: "show my reminders", "what reminders do I have today?", "upcoming reminders"
            if not reminder_clarify_follow_up and any(w in clean_lower for w in ("show", "list", "upcoming", "what", "माझे", "दाखवा", "दिखाओ", "काय")):
                return IntentResolutionResult(
                    intent_type=IntentType.PRODUCTIVITY,
                    intent_id="productivity.list_reminders",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Query scheduled and upcoming reminders.",
                    detected_language=detected_lang,
                    confidence=0.95,
                    slots={"status": "UPCOMING"},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="list_reminders",
                    suggested_specialist="ProductivitySpecialist",
                )

            # B. Cancel Reminder: "cancel my evening reminder", "delete reminder"
            if not reminder_clarify_follow_up and any(w in clean_lower for w in ("cancel", "delete", "remove", "रद्द", "काढून टाका", "हटाओ")):
                target = re.sub(r"^(?:cancel|delete|remove|रद्द\s+करा|हटाओ)\s*(?:my|the)?\s*", "", clean, flags=re.IGNORECASE).strip()
                target = re.sub(r"\s*(?:reminder|स्मरणपत्र|याद)\s*$", "", target, flags=re.IGNORECASE).strip()
                return IntentResolutionResult(
                    intent_type=IntentType.PRODUCTIVITY,
                    intent_id="productivity.cancel_reminder",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal=f"Cancel scheduled reminder: {target or 'unspecified'}",
                    detected_language=detected_lang,
                    confidence=0.92,
                    slots={"title": target},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="cancel_reminder",
                    suggested_specialist="ProductivitySpecialist",
                )

            # C. Create Reminder: extract title, recurrence, and temporal expression
            rec_type, rec_rule = extract_recurrence(clean)
            due_iso = parse_natural_due_date(clean, tz_name=user_tz)
            due_raw = extract_due_date(clean)

            # Clean reminder title
            rel_time_pat = r"(?:in|after)\s+(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|forty-five|half\s+(?:an?\s+)?)\s*(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)\b(?:\s+from\s+now)?"
            clean_sub = re.sub(
                r"^(?:(?:hey|ok)\s+fusion[\s,]+)?(?:please\s+|can\s+you\s+)?(?:remind\s+me(?:\s+\b(?:to|for|about)\b)?|(?:create|set|add)\s+(?:a\s+|an\s+|new\s+)?reminder(?:\s+\b(?:to|for|about)\b)?|remind|reminder)\s*",
                "",
                clean,
                flags=re.IGNORECASE,
            ).strip()
            # Strip leading recurrence/time phrases: e.g. "every Monday at 7 AM to revise DSA", "in 2 minutes to drink water"
            rem_title = re.sub(
                rf"^(?:every\s+[a-zA-Z]+|daily|weekly|tomorrow|today|tonight|\bat\s+\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)?\b|\b\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)\b|{rel_time_pat}|\s+)+",
                "",
                clean_sub,
                flags=re.IGNORECASE,
            ).strip()
            rem_title = re.sub(r"^(?:to|for|about)\b\s*", "", rem_title, flags=re.IGNORECASE).strip()
            # Strip trailing recurrence/time phrases: e.g. "study at 8 PM", "drink water in 2 minutes"
            rem_title = re.sub(
                rf"(?:\s+{rel_time_pat}|\s+at\s+\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)?|\s+tomorrow|\s+today|\s+tonight|\s+every\s+[a-zA-Z]+)+$",
                "",
                rem_title,
                flags=re.IGNORECASE,
            ).strip()

            rem_title = rem_title.strip(" .,-!?;:")
            if rem_title.lower() in ("", "me"):
                rem_title = ""
            if not rem_title:
                if due_iso or due_raw:
                    rem_title = "Scheduled Reminder"
                else:
                    clarify_q = (
                        "What would you like me to remind you about?"
                        if detected_lang == "en"
                        else ("तुम्हाला कशाची आठवण करून द्यायची आहे?" if detected_lang == "mr" else "आप किस बारे में रिमाइंडर सेट करना चाहते हैं?")
                    )
                    return IntentResolutionResult(
                        intent_type=IntentType.PRODUCTIVITY,
                        intent_id="productivity.create_reminder",
                        original_request=original,
                        normalized_request=clean_lower,
                        resolved_goal="Set a reminder (subject unspecified).",
                        detected_language=detected_lang,
                        confidence=0.65,
                        missing_slots=["title"],
                        ambiguity_detected=True,
                        ambiguity_reasons=["Reminder subject is missing."],
                        requires_clarification=True,
                        clarification_question=clarify_q,
                        is_negated=is_neg,
                        is_follow_up=is_follow_up,
                        context_references=context_refs,
                        is_supported=True,
                        suggested_action="create_reminder",
                        suggested_specialist="ProductivitySpecialist",
                    )
            return IntentResolutionResult(
                intent_type=IntentType.PRODUCTIVITY,
                intent_id="productivity.create_reminder",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Create reminder: {rem_title} (due: {due_iso or due_raw or 'unspecified'}, recurrence: {rec_type})",
                detected_language=detected_lang,
                confidence=0.96,
                entities=[Entity(name="reminder_title", type="text", value=rem_title, raw_text=rem_title)],
                slots={
                    "title": rem_title,
                    "due_at": due_iso or due_raw,
                    "recurrence_type": rec_type,
                    "recurrence_rule": rec_rule,
                    "timezone": user_tz,
                },
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="create_reminder",
                suggested_specialist="ProductivitySpecialist",
            )

        # Task
        if any(w in clean_lower for w in ("add task", "create task", "new task", "todo", "काम जोडा", "टास्क बनाओ", "काम करा")):
            due = extract_due_date(clean)
            task_title = re.sub(r"(?:add\s+task|create\s+task|new\s+task|todo|schedule\s+task)\s*(?:to|for)?\s*", "", clean, flags=re.IGNORECASE).strip()
            return IntentResolutionResult(
                intent_type=IntentType.PRODUCTIVITY,
                intent_id="productivity.create_task",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Add task: {task_title or clean}",
                detected_language=detected_lang,
                confidence=0.94,
                slots={"title": task_title or clean, "due_at": due},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="create_task",
                suggested_specialist="ProductivitySpecialist",
            )

        # Study / Schedule Planning
        if any(w in clean_lower for w in ("study schedule", "study plan", "plan my study", "plan schedule", "revision schedule", "अभ्यास वेळापत्रक", "पढ़ाई का शेड्यूल")):
            return IntentResolutionResult(
                intent_type=IntentType.PRODUCTIVITY,
                intent_id="productivity.plan_schedule",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Plan schedule: {clean}",
                detected_language=detected_lang,
                confidence=0.92,
                slots={"goal": clean, "topic": "study schedule"},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="plan_schedule",
                suggested_specialist="ProductivitySpecialist",
            )

        # Briefing / Agenda
        if any(w in clean_lower for w in ("agenda", "briefing", "daily briefing", "आजचे काम", "वेळापत्रक", "आज का काम", "कार्यसूची")) or clean_lower.strip() in ("schedule", "today schedule", "my schedule", "what is my schedule", "show schedule"):
            return IntentResolutionResult(
                intent_type=IntentType.PRODUCTIVITY,
                intent_id="productivity.daily_briefing",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal="Retrieve operational agenda and daily briefing.",
                detected_language=detected_lang,
                confidence=0.95,
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="get_daily_briefing",
                suggested_specialist="ProductivitySpecialist",
            )

        # ── E. File Operations ────────────────────────────────────────────────
        if re.search(r"\b(?:list|show)\s+(?:all\s+|my\s+|sandbox\s+|workspace\s+)?files\b", clean_lower):
            return IntentResolutionResult(
                intent_type=IntentType.FILE_OPERATION,
                intent_id="file.list",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal="List files in workspace.",
                detected_language=detected_lang,
                confidence=0.95,
                slots={"path": ""},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="list_files",
                suggested_specialist="SystemAutomationSpecialist",
            )

        m_fwrite = re.match(
            r"^(?:please\s+)?(?:write|create|save)\s+(?:a\s+)?file\s+(?:named\s+|called\s+)?([a-zA-Z0-9_\-./\\]+)(?:\s+(?:with\s+(?:content|text)|saying)\s+(.+))?$",
            clean,
            re.IGNORECASE,
        )
        if m_fwrite:
            fpath = m_fwrite.group(1).strip()
            fcontent = (m_fwrite.group(2) or "").strip()
            return IntentResolutionResult(
                intent_type=IntentType.FILE_OPERATION,
                intent_id="file.write",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Write file '{fpath}'.",
                detected_language=detected_lang,
                confidence=0.95,
                entities=[Entity(name="filepath", type="file", value=fpath, raw_text=fpath)],
                slots={"filepath": fpath, "content": fcontent},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="write_file",
                suggested_specialist="SystemAutomationSpecialist",
            )

        file_path = extract_file_path(clean)
        if any(w in clean_lower for w in ("read", "view", "वाचा", "पढ़ो")) and (file_path or "file" in clean_lower):
            if not file_path:
                clarify_q = "Which file would you like to read?" if detected_lang == "en" else "तुम्हाला कोणती फाइल वाचायची आहे?"
                return IntentResolutionResult(
                    intent_type=IntentType.FILE_OPERATION,
                    intent_id="file.read",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Read file (path unspecified).",
                    detected_language=detected_lang,
                    confidence=0.65,
                    missing_slots=["filepath"],
                    ambiguity_detected=True,
                    ambiguity_reasons=["Filepath is missing."],
                    requires_clarification=True,
                    clarification_question=clarify_q,
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="read_file",
                    suggested_specialist="SystemAutomationSpecialist",
                )
            return IntentResolutionResult(
                intent_type=IntentType.FILE_OPERATION,
                intent_id="file.read",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Read file '{file_path}'.",
                detected_language=detected_lang,
                confidence=0.95,
                entities=[Entity(name="filepath", type="file", value=file_path, raw_text=file_path)],
                slots={"filepath": file_path},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="read_file",
                suggested_specialist="SystemAutomationSpecialist",
            )

        if any(w in clean_lower for w in ("delete file", "remove file", "फाइल हटवा", "फाइल हटाओ")) or (file_path and "delete" in clean_lower):
            if not file_path:
                clarify_q = "Which file would you like to delete?" if detected_lang == "en" else "तुम्हाला कोणती फाइल हटवायची आहे?"
                return IntentResolutionResult(
                    intent_type=IntentType.FILE_OPERATION,
                    intent_id="file.delete",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal="Delete file (path unspecified).",
                    detected_language=detected_lang,
                    confidence=0.65,
                    missing_slots=["filepath"],
                    ambiguity_detected=True,
                    ambiguity_reasons=["Filepath to delete is missing."],
                    requires_clarification=True,
                    clarification_question=clarify_q,
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="delete_file",
                    suggested_specialist="SystemAutomationSpecialist",
                )
            return IntentResolutionResult(
                intent_type=IntentType.FILE_OPERATION,
                intent_id="file.delete",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Delete file '{file_path}'.",
                detected_language=detected_lang,
                confidence=0.95,
                entities=[Entity(name="filepath", type="file", value=file_path, raw_text=file_path)],
                slots={"filepath": file_path},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="delete_file",
                suggested_specialist="SystemAutomationSpecialist",
            )

        # ── F. System Telemetry ───────────────────────────────────────────────
        if any(w in clean_lower for w in ("system status", "system telemetry", "cpu usage", "ram usage", "battery", "संगणक स्थिती", "सिस्टम स्थिति")):
            return IntentResolutionResult(
                intent_type=IntentType.ACTION,
                intent_id="system.telemetry",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal="Query system hardware telemetry.",
                detected_language=detected_lang,
                confidence=0.95,
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="get_system_telemetry",
                suggested_specialist="SystemAutomationSpecialist",
            )

        # ── G. Research & Comparison ──────────────────────────────────────────
        if any(w in clean_lower for w in ("compare", "तुलना करा", "तुलना करो", "फरक सांगा", "अंतर बताओ")):
            m_comp = re.search(r"(?:compare|तुलना करा|तुलना करो|फरक सांगा)\s+(.+)", clean, re.IGNORECASE)
            topic = m_comp.group(1).strip() if m_comp else clean
            return IntentResolutionResult(
                intent_type=IntentType.SEARCH,
                intent_id="search.compare",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Research and compare: {topic}",
                detected_language=detected_lang,
                confidence=0.92,
                entities=[Entity(name="topic", type="query", value=topic, raw_text=topic)],
                slots={"topic": topic},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="compare_products",
                suggested_specialist="ResearchComparisonSpecialist",
            )

        # ── H. Math & Arithmetic Calculation ──────────────────────────────────
        math_regex = re.compile(
            r"^(?:what\s+is|calculate|compute|solve|how\s+much\s+is)?\s*"
            r"(\d+(?:\.\d+)?\s*(?:[\+\-\*\/\^]|plus|minus|multiplied\s+by|times|into|divided\s+by|by|%|\bof\b|गुणिले|भागिले|अधिक|वजा|गुणा|भाग|जोड़|घटा)\s*\d+(?:\.\d+)?.*)$|"
            r"^(\d+(?:\.\d+)?\s*(?:[\+\-\*\/\^]|plus|minus|multiplied\s+by|times|into|divided\s+by)\s*\d+(?:\.\d+)?.*)$|"
            r"^(.+?)\s*(?:किती\s+होतात|कितना\s+होगा|कितने\s+हुए)[\.\?\!]?$",
            re.IGNORECASE,
        )
        m_math = math_regex.match(clean)
        if m_math:
            math_expr = (m_math.group(1) or m_math.group(2) or m_math.group(3) or clean).strip()
            if re.search(r"\d", math_expr) and any(op in math_expr.lower() for op in ("*", "/", "+", "-", "multiplied", "times", "divided", "plus", "minus", "%", "गुणिले", "भागिले", "अधिक", "वजा", "गुणा", "भाग")):
                return IntentResolutionResult(
                    intent_type=IntentType.QUESTION,
                    intent_id="math.calculate",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal=f"Calculate: {math_expr}",
                    detected_language=detected_lang,
                    confidence=0.96,
                    slots={"expression": math_expr},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="calculate_math",
                    suggested_specialist="ResearchComparisonSpecialist",
                )

        # ── I. Research & Information Retrieval ───────────────────────────────
        research_regex = re.compile(
            r"^(?:find\s+information\s+(?:about|on)|search\s+(?:for|about)|look\s+up|research|tell\s+me\s+about|information\s+(?:about|on))\s+(.+)$|"
            r"^(.+?)\s*(?:बद्दल\s+माहिती\s+सांगा|के\s+बारे\s+में\s+जानकारी\s+दो|की\s+जानकारी)[\.\?\!]?$",
            re.IGNORECASE,
        )
        m_res = research_regex.match(clean)
        if m_res:
            r_topic = (m_res.group(1) or m_res.group(2) or "").strip()
            return IntentResolutionResult(
                intent_type=IntentType.SEARCH,
                intent_id="search.research",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Research topic: {r_topic}",
                detected_language=detected_lang,
                confidence=0.94,
                entities=[Entity(name="topic", type="query", value=r_topic, raw_text=r_topic)],
                slots={"topic": r_topic, "query": r_topic},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="research_topic",
                suggested_specialist="ResearchComparisonSpecialist",
            )

        # ── J. Schedule & Study Planning ──────────────────────────────────────
        if any(w in clean_lower for w in ("study schedule", "study plan", "plan my study", "plan my schedule", "revision schedule", "अभ्यास वेळापत्रक", "पढ़ाई का शेड्यूल")):
            return IntentResolutionResult(
                intent_type=IntentType.PRODUCTIVITY,
                intent_id="productivity.plan_schedule",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Plan schedule: {clean}",
                detected_language=detected_lang,
                confidence=0.92,
                slots={"topic": "study schedule"},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="plan_schedule",
                suggested_specialist="ProductivitySpecialist",
            )

        # ── K. Information Questions (What is X, Who is Y, etc.) ──────────────
        m_explain_indirect = re.match(
            r"^(?:explain|describe|tell\s+me)\s+(?:what|who|how|why)\s+(.+?)(?:\s+(?:is|are|does|do))?[\.\?\!]?$",
            clean,
            re.IGNORECASE,
        )
        if m_explain_indirect:
            q_topic = m_explain_indirect.group(1).strip()
            return IntentResolutionResult(
                intent_type=IntentType.QUESTION,
                intent_id="general.question",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Provide information about: {q_topic}",
                detected_language=detected_lang,
                confidence=0.92,
                entities=[Entity(name="topic", type="query", value=q_topic, raw_text=q_topic)],
                slots={"query": q_topic, "topic": q_topic},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="research_topic",
                suggested_specialist="ResearchComparisonSpecialist",
            )

        question_patterns = [
            r"^(?:what\s+is|what\s+are|who\s+is|who\s+are|how\s+does|how\s+do|why\s+is|why\s+do|explain|tell\s+me\s+about)\s+(.+)$",
            r"^(.+?)\s*(?:काय\s+आहे|म्हणजे\s+काय|कसे\s+काम\s+करते)[\.\?\!]?$",
            r"^(.+?)\s*(?:क्या\s+है|किसे\s+कहते\s+हैं|कैसे\s+काम\s+करता\s+है)[\.\?\!]?$",
        ]
        for pat in question_patterns:
            m_q = re.match(pat, clean, re.IGNORECASE)
            if m_q:
                q_topic = m_q.group(1).strip()
                return IntentResolutionResult(
                    intent_type=IntentType.QUESTION,
                    intent_id="general.question",
                    original_request=original,
                    normalized_request=clean_lower,
                    resolved_goal=f"Provide information about: {q_topic}",
                    detected_language=detected_lang,
                    confidence=0.92,
                    entities=[Entity(name="topic", type="query", value=q_topic, raw_text=q_topic)],
                    slots={"query": q_topic, "topic": q_topic},
                    is_negated=is_neg,
                    is_follow_up=is_follow_up,
                    context_references=context_refs,
                    is_supported=True,
                    suggested_action="research_topic",
                    suggested_specialist="ResearchComparisonSpecialist",
                )

        # ── Default Fallback: Action or Interrogative ──────────────────────────
        conversational_prefixes = (
            "what", "how", "why", "who", "where", "when", "can you", "could you",
            "would you", "will you", "is ", "are ", "do you", "does ", "did ",
            "check if", "explain", "describe", "tell me", "hi", "hello", "hey",
            "thanks", "thank you",
        )
        if clean.endswith("?") or any(clean_lower.startswith(w) for w in conversational_prefixes):
            return IntentResolutionResult(
                intent_type=IntentType.QUESTION,
                intent_id="general.question",
                original_request=original,
                normalized_request=clean_lower,
                resolved_goal=f"Answer question: {clean}",
                detected_language=detected_lang,
                confidence=0.80,
                slots={"query": clean, "topic": clean},
                is_negated=is_neg,
                is_follow_up=is_follow_up,
                context_references=context_refs,
                is_supported=True,
                suggested_action="research_topic",
                suggested_specialist="ResearchComparisonSpecialist",
            )

        return IntentResolutionResult(
            intent_type=IntentType.ACTION,
            intent_id="general.action",
            original_request=original,
            normalized_request=clean_lower,
            resolved_goal=clean,
            detected_language=detected_lang,
            confidence=0.50,
            is_negated=is_neg,
            is_follow_up=is_follow_up,
            context_references=context_refs,
            is_supported=True,
            suggested_action="execute_general",
            suggested_specialist="SystemAutomationSpecialist",
        )

    @staticmethod
    def _strip_wake_prefix(text: str) -> str:
        """Removes leading spoken wake phrases ('rise', 'hey fusion', etc.) while preserving the directive."""
        cleaned = (text or "").strip()
        wake_pat = re.compile(
            r"^(?:hey\s+fusion|hello\s+fusion|ok\s+fusion|fusion\s+ai|fusion|"
            r"hey\s+rise|arise|rise|"
            r"हे\s+फ्युजन|हेलो\s+फ्यूजन|फ्युजन|फ्यूजन|राइज|राइज़)"
            r"(?:[\s,!?:.\-]+|$)",
            re.IGNORECASE,
        )
        for _ in range(3):
            updated = wake_pat.sub("", cleaned, count=1).strip()
            if updated == cleaned:
                break
            cleaned = updated
        return cleaned

    def _get_clarification_question(self, missing_slot: str, lang: str) -> str:
        if missing_slot == "app_name":
            if lang == "mr":
                return "तुम्हाला कोणते ॲप्लिकेशन उघडायचे आहे?"
            elif lang == "hi":
                return "आप कौन सा एप्लिकेशन खोलना चाहते हैं?"
            return "Which application would you like me to open?"

        if missing_slot == "filepath":
            if lang == "mr":
                return "कृपया फाइलचे नाव किंवा मार्ग सांगा."
            elif lang == "hi":
                return "कृपया फ़ाइल का नाम या पाथ बताएं।"
            return "Please specify the file name or path."

        if missing_slot == "title":
            if lang == "mr":
                return "कृपया कामाचा किंवा आठवणीचा विषय सांगा."
            elif lang == "hi":
                return "कृपया कार्य या रिमाइंडर का विषय बताएं।"
            return "What is the subject or title for this item?"

        return "Could you please provide more details for this request?"

    def _detect_user_timezone(self, user_id: str) -> str:
        """
        Detects user configured timezone, or falls back to system timezone / Asia/Kolkata / UTC.
        """
        try:
            from backend.core.database import get_db
            with get_db() as conn:
                row = conn.execute("SELECT timezone FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
                if row and row[0]:
                    return row[0]
        except Exception:
            pass

        import os
        env_tz = os.environ.get("TZ") or os.environ.get("USER_TIMEZONE")
        if env_tz:
            return env_tz

        try:
            import time
            if hasattr(time, "tzname") and time.tzname and time.tzname[0]:
                sys_tz = time.tzname[0]
                if sys_tz in ("India Standard Time", "IST"):
                    return "Asia/Kolkata"
        except Exception:
            pass

        return "UTC"

    def _attempt_model_assisted_resolution(
        self,
        prompt: str,
        context: Optional[List[Dict[str, Any]]],
        lang: str,
        deterministic_fallback: IntentResolutionResult,
        user_id: str = "usr_default",
        memory_context: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[IntentResolutionResult]:
        """
        Model-assisted structured intent classification & conversational resolution via UnifiedModelGateway.
        Parses strict JSON into allowlisted safe specialist actions or a concise direct_reply.
        """
        mem_lines: List[str] = []
        if memory_context:
            for item in memory_context[:6]:
                content = str(item.get("content") or "").strip()
                if content:
                    cat = item.get("category") or "fact"
                    mem_lines.append(f"- [{cat}] {content[:200]}")
        mem_block = ("\nKnown user facts & recent history:\n" + "\n".join(mem_lines)) if mem_lines else ""

        system_instruction = (
            "You are FUSION-AI's fast command & reasoning router on Windows. "
            "Given the user's spoken or typed directive, output ONLY a single valid JSON object (no markdown fences) with keys:\n"
            '{\n'
            '  "action": "send_whatsapp|open_url|open_app|close_app|check_app|type_in_app|draw_in_paint|compound_gui|inspect_screen|media_control|window_control|clipboard_control|play_youtube|web_search|get_system_stats|list_apps|create_task|list_tasks|complete_task|create_note|create_reminder|list_reminders|get_daily_briefing|plan_schedule|save_memory|search_memory|list_files|read_file|write_file|delete_file|calculate_math|compare_products|research_topic|coordinate_multi_agent_workflow|direct_reply",\n'
            '  "app_name": "name if opening/closing/checking/typing in an app (e.g. Notepad, Chrome, Paint)",\n'
            '  "recipient": "contact name or phone number when action is send_whatsapp",\n'
            '  "message": "message intent/content when action is send_whatsapp",\n'
            '  "text": "text to type/paste when action is type_in_app (use empty string for generic/anything)",\n'
            '  "shape": "object or shape to draw in MS Paint when action is draw_in_paint (e.g. house, star, car)",\n'
            '  "steps": "optional array of {action, parameters} objects when action is compound_gui",\n'
            '  "url": "https URL when action is open_url",\n'
            '  "query": "search/site label when action is open_url, research_topic, compare_products, or search_memory",\n'
            '  "expression": "math expression if calculate_math",\n'
            '  "title": "title if task/note/reminder",\n'
            '  "content": "content if create_note, write_file, or save_memory",\n'
            '  "filepath": "filename/relative path if read_file, write_file, or delete_file",\n'
            '  "path": "relative subfolder if list_files",\n'
            '  "goal": "goal description if plan_schedule",\n'
            '  "due_at": "natural time if create_reminder or create_task",\n'
            '  "direct_reply": "short, helpful, voice-ready answer using memory/conversation context if action is direct_reply",\n'
            '  "resolved_goal": "concise goal description",\n'
            '  "confidence": 0.90\n'
            '}\n'
            "Rules:\n"
            "- Use send_whatsapp whenever the user wants to send a message on WhatsApp to a person (extract recipient name and raw message text).\n"
            "- Use open_url whenever the user asks to open a website, URL, or search query inside Chrome/Edge/a browser (e.g. 'open youtube on chrome' -> action='open_url', app_name='Chrome', url='https://www.youtube.com', query='youtube').\n"
            "- Use open_app when user wants to launch a standalone desktop app.\n"
            "- Use save_memory when user wants you to remember a fact/preference; use search_memory to search past tasks/memories; or use direct_reply if Known user facts already answer their question directly.\n"
            "- Use direct_reply for conversation, status checks ('is AI working'), follow-up recall ('what is my name', 'what did I say'), jokes, advice, or explanations."
            + mem_block
        )
        try:
            from backend.core.llm.types import ModelRequest
            req = ModelRequest(
                prompt=prompt,
                system_instruction=system_instruction,
                user_id=user_id,
                language=lang,
                conversation_context=context,
                memory_context=memory_context,
                temperature=0.1,
                max_tokens=1024,
                allow_fallback=True,
            )
            resp = self.gateway.generate(req)
            sd = resp.structured_data if isinstance(resp.structured_data, dict) else None
            data = sd if (sd and ("action" in sd or "intent_type" in sd)) else None
            if not data and resp.text:
                raw_txt = resp.text.strip()
                raw_txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_txt, flags=re.IGNORECASE | re.DOTALL).strip()
                try:
                    data = json.loads(raw_txt)
                except Exception:
                    m = re.search(r"\{[\s\S]*\}", raw_txt)
                    if m:
                        data = json.loads(m.group(0))

            if not data or not isinstance(data, dict):
                return deterministic_fallback

            # Support legacy mock test payloads that return intent_type directly
            if "action" not in data and "intent_type" in data:
                val_type = str(data["intent_type"]).lower()
                matched_enum = next((t for t in IntentType if t.value == val_type), IntentType.ACTION)
                return IntentResolutionResult(
                    intent_type=matched_enum,
                    intent_id=data.get("intent_id", f"{matched_enum.value}.general"),
                    original_request=prompt,
                    normalized_request=prompt.lower(),
                    resolved_goal=data.get("resolved_goal", prompt),
                    detected_language=lang,
                    confidence=float(data.get("confidence", 0.85)),
                    slots=data.get("slots", {}),
                    requires_clarification=bool(data.get("requires_clarification", False)),
                    clarification_question=data.get("clarification_question"),
                    classification_source="model_assisted",
                    is_supported=deterministic_fallback.is_supported,
                )

            action = str(data.get("action") or "").strip().lower()
            confidence = max(0.85, min(0.98, float(data.get("confidence", 0.90))))
            resolved_goal = str(data.get("resolved_goal") or prompt).strip()
            provider_name = getattr(resp, "provider", "groq") or "groq"

            ACTION_ROUTE = {
                "send_whatsapp": (IntentType.ACTION, "messaging.whatsapp_send", "SystemAutomationSpecialist"),
                "open_url": (IntentType.APP_LAUNCH, "app.launch_url", "SystemAutomationSpecialist"),
                "open_app": (IntentType.APP_LAUNCH, "app.launch", "SystemAutomationSpecialist"),
                "close_app": (IntentType.APP_CLOSE, "app.close", "SystemAutomationSpecialist"),
                "check_app": (IntentType.APP_CHECK, "app.check", "SystemAutomationSpecialist"),
                "type_in_app": (IntentType.ACTION, "gui.type_in_app", "SystemAutomationSpecialist"),
                "draw_in_paint": (IntentType.ACTION, "gui.draw_in_paint", "SystemAutomationSpecialist"),
                "compound_gui": (IntentType.ACTION, "gui.compound", "SystemAutomationSpecialist"),
                "inspect_screen": (IntentType.ACTION, "gui.inspect_screen", "SystemAutomationSpecialist"),
                "media_control": (IntentType.ACTION, "gui.media_control", "SystemAutomationSpecialist"),
                "window_control": (IntentType.ACTION, "gui.window_control", "SystemAutomationSpecialist"),
                "clipboard_control": (IntentType.ACTION, "gui.clipboard_control", "SystemAutomationSpecialist"),
                "play_youtube": (IntentType.APP_LAUNCH, "gui.play_youtube", "SystemAutomationSpecialist"),
                "web_search": (IntentType.SEARCH, "web.search", "SystemAutomationSpecialist"),
                "blender_command": (IntentType.ACTION, "mcp.blender", "SystemAutomationSpecialist"),
                "get_system_stats": (IntentType.ACTION, "system.telemetry", "SystemAutomationSpecialist"),
                "list_apps": (IntentType.APP_CHECK, "app.list", "SystemAutomationSpecialist"),
                "create_task": (IntentType.PRODUCTIVITY, "productivity.create_task", "ProductivitySpecialist"),
                "list_tasks": (IntentType.PRODUCTIVITY, "productivity.list_tasks", "ProductivitySpecialist"),
                "complete_task": (IntentType.PRODUCTIVITY, "productivity.complete_task", "ProductivitySpecialist"),
                "create_note": (IntentType.PRODUCTIVITY, "productivity.create_note", "ProductivitySpecialist"),
                "create_reminder": (IntentType.PRODUCTIVITY, "productivity.create_reminder", "ProductivitySpecialist"),
                "list_reminders": (IntentType.PRODUCTIVITY, "productivity.list_reminders", "ProductivitySpecialist"),
                "get_daily_briefing": (IntentType.PRODUCTIVITY, "productivity.daily_briefing", "ProductivitySpecialist"),
                "plan_schedule": (IntentType.PRODUCTIVITY, "productivity.plan_schedule", "ProductivitySpecialist"),
                "save_memory": (IntentType.MEMORY, "memory.save", "MemorySpecialist"),
                "search_memory": (IntentType.MEMORY, "memory.recall", "MemorySpecialist"),
                "list_files": (IntentType.FILE_OPERATION, "file.list", "SystemAutomationSpecialist"),
                "read_file": (IntentType.FILE_OPERATION, "file.read", "SystemAutomationSpecialist"),
                "write_file": (IntentType.FILE_OPERATION, "file.write", "SystemAutomationSpecialist"),
                "delete_file": (IntentType.FILE_OPERATION, "file.delete", "SystemAutomationSpecialist"),
                "calculate_math": (IntentType.QUESTION, "math.calculate", "ResearchComparisonSpecialist"),
                "compare_products": (IntentType.SEARCH, "search.compare", "ResearchComparisonSpecialist"),
                "research_topic": (IntentType.QUESTION, "general.question", "ResearchComparisonSpecialist"),
                "coordinate_multi_agent_workflow": (IntentType.ACTION, "orchestration.multi_agent", "SupervisorSpecialist"),
                "direct_reply": (IntentType.QUESTION, "general.question", "ResearchComparisonSpecialist"),
            }
            if action not in ACTION_ROUTE:
                return deterministic_fallback

            intent_type, intent_id, specialist = ACTION_ROUTE[action]
            slots: Dict[str, Any] = {}
            suggested_action = "research_topic" if action == "direct_reply" else action

            if action == "send_whatsapp":
                raw_recip_val = data.get("recipients") or data.get("recipient") or ""
                if isinstance(raw_recip_val, list):
                    recipients = [str(r).strip() for r in raw_recip_val if str(r).strip()]
                else:
                    recipients = self._split_whatsapp_recipients(str(raw_recip_val))
                msg_text = str(data.get("message") or data.get("text") or "").strip()
                if not recipients or not msg_text:
                    return deterministic_fallback
                slots = {
                    "recipient": ", ".join(recipients),
                    "recipients": recipients,
                    "message": msg_text,
                    "channel": "whatsapp",
                }
            elif action == "open_url":
                from backend.core.device.app_launcher import AppLauncher
                browser_name = self._canonical_browser_name(str(data.get("app_name") or "Chrome"))
                raw_url = str(data.get("url") or "").strip()
                raw_query = str(data.get("query") or raw_url or prompt).strip()
                resolved_url = AppLauncher.resolve_web_url(raw_url or raw_query)
                if not resolved_url:
                    return deterministic_fallback
                slots = {"app_name": browser_name, "url": resolved_url, "query": raw_query}
            elif action in ("open_app", "close_app", "check_app"):
                app_name = str(data.get("app_name") or "").strip()
                if not app_name:
                    return deterministic_fallback
                slots["app_name"] = app_name
            elif action == "type_in_app":
                slots["app_name"] = str(data.get("app_name") or "Notepad").strip()
                slots["text"] = str(data.get("text") or "").strip()
            elif action == "draw_in_paint":
                slots["shape"] = str(data.get("shape") or "house").strip()
            elif action == "compound_gui":
                raw_steps = data.get("steps")
                if not isinstance(raw_steps, list) or not raw_steps:
                    return deterministic_fallback
                slots["steps"] = raw_steps
            elif action == "inspect_screen":
                slots["question"] = str(data.get("query") or prompt).strip()
                slots["analyze"] = True
            elif action == "media_control":
                slots["command"] = str(data.get("command") or data.get("query") or "play_pause").strip()
                slots["steps"] = int(data.get("steps") or 5)
            elif action == "window_control":
                slots["command"] = str(data.get("command") or "list").strip()
                slots["target"] = str(data.get("app_name") or data.get("target") or data.get("query") or "").strip()
            elif action == "clipboard_control":
                slots["command"] = str(data.get("command") or "read").strip()
                slots["text"] = str(data.get("text") or data.get("content") or "").strip()
            elif action == "play_youtube":
                slots["query"] = str(data.get("query") or prompt).strip()
                slots["app_name"] = self._canonical_browser_name(str(data.get("app_name") or "Chrome"))
            elif action == "web_search":
                slots["query"] = str(data.get("query") or prompt).strip()
                slots["open_browser"] = bool(data.get("open_browser", False))
                slots["app_name"] = self._canonical_browser_name(str(data.get("app_name") or "Chrome"))
            elif action == "calculate_math":
                expr = str(data.get("expression") or prompt).strip()
                slots["expression"] = expr
            elif action in ("create_task", "complete_task"):
                slots["title"] = str(data.get("title") or prompt).strip()
                if data.get("due_at"):
                    slots["due_at"] = str(data.get("due_at")).strip()
            elif action == "create_note":
                slots["title"] = str(data.get("title") or "Quick Note").strip()
                slots["content"] = str(data.get("content") or prompt).strip()
            elif action == "create_reminder":
                slots["title"] = str(data.get("title") or prompt).strip()
                if data.get("due_at"):
                    slots["due_at"] = str(data.get("due_at")).strip()
            elif action == "plan_schedule":
                slots["goal"] = str(data.get("goal") or prompt).strip()
            elif action == "save_memory":
                slots["content"] = str(data.get("content") or prompt).strip()
                slots["title"] = str(data.get("title") or "User Fact").strip()
            elif action == "search_memory":
                slots["query"] = str(data.get("query") or prompt).strip()
            elif action == "list_files":
                slots["path"] = str(data.get("path") or "").strip()
            elif action in ("read_file", "delete_file"):
                fp = str(data.get("filepath") or data.get("path") or "").strip()
                if not fp:
                    return deterministic_fallback
                slots["filepath"] = fp
            elif action == "write_file":
                fp = str(data.get("filepath") or data.get("path") or "note.txt").strip()
                slots["filepath"] = fp
                slots["content"] = str(data.get("content") or prompt).strip()
            elif action == "compare_products":
                slots["topic"] = str(data.get("query") or prompt).strip()
            elif action == "direct_reply":
                reply = str(data.get("direct_reply") or resp.text or "").strip()
                if not reply:
                    return deterministic_fallback
                slots = {"query": prompt, "topic": prompt, "direct_reply": reply, "provider": provider_name}
            elif action == "research_topic":
                q = str(data.get("query") or prompt).strip()
                slots = {"query": q, "topic": q}
            elif action == "coordinate_multi_agent_workflow":
                slots = {"prompt": prompt}

            return IntentResolutionResult(
                intent_type=intent_type,
                intent_id=intent_id,
                original_request=prompt,
                normalized_request=prompt.lower(),
                resolved_goal=resolved_goal,
                detected_language=lang,
                confidence=confidence,
                slots=slots,
                is_negated=False,
                classification_source="model_assisted",
                is_supported=True,
                suggested_action=suggested_action,
                suggested_specialist=specialist,
            )
        except Exception as e:
            logger.debug(f"Model-assisted parsing failed ({e}); falling back to deterministic result.")

        return deterministic_fallback


_GLOBAL_INTENT_RESOLVER: Optional[IntentResolver] = None


def get_intent_resolver(gateway=None) -> IntentResolver:
    """Returns the singleton IntentResolver instance."""
    global _GLOBAL_INTENT_RESOLVER
    if _GLOBAL_INTENT_RESOLVER is None:
        _GLOBAL_INTENT_RESOLVER = IntentResolver(gateway=gateway)
    elif gateway is not None and _GLOBAL_INTENT_RESOLVER.gateway is None:
        _GLOBAL_INTENT_RESOLVER.gateway = gateway
    return _GLOBAL_INTENT_RESOLVER
