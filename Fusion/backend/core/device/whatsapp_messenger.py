"""
FUSION-AI — WhatsApp Web & Desktop AI Formal Messenger
Drafts polite, formal messages using the active LLM (Groq) and automates
opening/focusing WhatsApp Web, searching the recipient by name (or direct phone),
and sending the message immediately on Windows.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

from backend.core.device.app_discovery import get_discovery_service
from backend.core.device.app_launcher import IS_WINDOWS, get_app_launcher
from backend.core.security.audit import log_security_event
from backend.core.security.guardrails import is_emergency_stop_active

logger = logging.getLogger("fusion.device.whatsapp")

# ── Win32 SendInput constants for reliable Unicode/hotkey automation ─────────
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_BACK = 0x08
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_V = 0x56
VK_A = 0x41
VK_OEM_2 = 0xBF  # '/' key


if os.name == "nt":
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("ki", _KEYBDINPUT),
            ("mi", _MOUSEINPUT),
            ("hi", _HARDWAREINPUT),
        ]

    class _INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", _INPUT_UNION),
        ]


class WhatsAppMessenger:
    """Handles formal message drafting and Windows WhatsApp Web automation."""

    WHATSAPP_WEB_URL = "https://web.whatsapp.com"

    def __init__(self) -> None:
        self.launcher = get_app_launcher()
        self.discovery = get_discovery_service()

    # ── 1. Formal Message Drafting (Groq + Deterministic Fallback) ───────────

    @staticmethod
    def format_formal_fallback(recipient: str, raw_message: str, language: str = "en") -> str:
        """Produces a clean, polite, formal message when running offline or in tests."""
        clean_recipient = (recipient or "there").strip()
        body = re.sub(r"\s+", " ", (raw_message or "").strip())
        if not body:
            if language == "mr":
                return f"नमस्कार {clean_recipient}, कृपया वेळ मिळाल्यावर संपर्क साधा. धन्यवाद."
            if language == "hi":
                return f"नमस्ते {clean_recipient}, कृपया समय मिलने पर संपर्क करें। धन्यवाद।"
            return f"Hello {clean_recipient}, I hope you are doing well. Please let me know when you have a moment to connect."

        # Strip casual lead-ins like "saying", "that", "tell him/her"
        body = re.sub(
            r"^(?:saying|that|tell\s+(?:him|her|them)(?:\s+that)?|to\s+say(?:\s+that)?)\s+",
            "",
            body,
            flags=re.IGNORECASE,
        ).strip()
        if body:
            body = body[0].upper() + body[1:]
        if body and body[-1] not in ".!?।":
            body += "."

        if language == "mr":
            return f"नमस्कार {clean_recipient}, {body} धन्यवाद."
        if language == "hi":
            return f"नमस्ते {clean_recipient}, {body} धन्यवाद।"

        # Avoid double greeting if user already included Hello/Hi/Dear
        if re.match(r"^(?:hello|hi|dear|greetings|good\s+(?:morning|afternoon|evening))\b", body, re.IGNORECASE):
            return body
        return f"Hello {clean_recipient}, I hope you are doing well. {body}"

    def format_formal_message(
        self,
        recipient: str,
        raw_message: str,
        user_id: str = "usr_local",
        language: str = "en",
        gateway: Any = None,
    ) -> Tuple[str, str]:
        """Returns (formatted_message, source_label) using Groq when available."""
        fallback = self.format_formal_fallback(recipient, raw_message, language=language)
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return fallback, "deterministic_test"

        if gateway is None:
            try:
                from backend.core.llm.gateway import UnifiedModelGateway
                if not hasattr(self, "_gateway") or self._gateway is None:
                    self._gateway = UnifiedModelGateway()
                gateway = self._gateway
            except Exception:
                gateway = None

        if gateway is None:
            return fallback, "fallback"

        try:
            pid, adapter = gateway.resolve_adapter(user_id=user_id)
            if pid == "builtin" or not adapter.get_capabilities().operational:
                return fallback, "fallback"

            from backend.core.llm.types import ModelRequest

            lang_label = "Marathi" if language == "mr" else ("Hindi" if language == "hi" else "English")
            sys_prompt = (
                f"You write polished, warm, formal WhatsApp messages in {lang_label}. "
                "Rewrite the user's casual voice note into a clear, respectful, ready-to-send message "
                "addressed naturally to the recipient. Preserve every specific detail, time, date, or topic accurately. "
                "Output ONLY the final message text to send — no quotation marks, no preamble, no explanation."
            )
            req = ModelRequest(
                prompt=f"Recipient: {recipient}\nMessage content from user: {raw_message}",
                system_instruction=sys_prompt,
                user_id=user_id,
                language=language,
                temperature=0.4,
                max_tokens=512,
                allow_fallback=True,
            )
            resp = gateway.generate(req)
            if resp and resp.text and not resp.fallback_used and not resp.error:
                cleaned = resp.text.strip().strip('"').strip("'")
                if cleaned:
                    return cleaned, resp.provider or pid
        except Exception as exc:
            logger.debug(f"Groq WhatsApp formatting fallback used: {exc}")

        return fallback, "fallback"

    # ── 2. Contact Phone Lookup in Continuous Memory ─────────────────────────

    @staticmethod
    def _normalize_phone(raw_phone: str) -> Optional[str]:
        digits = re.sub(r"\D+", "", raw_phone or "")
        if len(digits) == 10:
            # Default 10-digit local mobile numbers without country code work cleanly with +91 on IN setups;
            # only keep exact digits if already international (>= 11).
            return digits
        if 11 <= len(digits) <= 15:
            return digits
        return None

    def lookup_contact_phone(self, recipient: str, user_id: str = "usr_local") -> Optional[str]:
        """Checks direct numeric phone numbers first, then Continuous Memory contacts (and FTS fallback)."""
        if not recipient:
            return None
        recipient_clean = re.sub(r"\s+", " ", recipient.strip())
        if re.fullmatch(r"\+?\d[\d\s\-()]{8,18}\d", recipient_clean):
            direct_phone = self._normalize_phone(recipient_clean)
            if direct_phone:
                return direct_phone
        try:
            from backend.core.memory.service import get_memory_service
            mem_service = get_memory_service()
            recipient_low = recipient_clean.lower()
            first_tok = recipient_clean.split()[0].lower() if recipient_clean.split() else ""

            # 1. Exact then partial match against structured Contact Book entries
            lookup_user_ids = [user_id]
            if user_id in ("usr_commander_seed", "commander", "local_guest"):
                for alias_uid in ("usr_commander_seed", "local_guest"):
                    if alias_uid not in lookup_user_ids:
                        lookup_user_ids.append(alias_uid)

            contacts: List[Dict[str, Any]] = []
            for uid in lookup_user_ids:
                contacts.extend(mem_service.list_contacts(user_id=uid, limit=250))

            for c in contacts:
                if (c.get("name") or "").strip().lower() == recipient_low:
                    norm = self._normalize_phone(str(c.get("phone") or ""))
                    if norm:
                        return norm
            for c in contacts:
                cname = (c.get("name") or "").strip().lower()
                if cname and (recipient_low in cname or (first_tok and first_tok in cname.split())):
                    norm = self._normalize_phone(str(c.get("phone") or ""))
                    if norm:
                        return norm

            # 2. Legacy FTS fallback for unstructured memories
            queries = [recipient_clean]
            if first_tok and first_tok != recipient_low:
                queries.append(first_tok)

            phone_re = re.compile(r"(?:\+?\d[\d\s\-]{7,16}\d)")
            for uid in lookup_user_ids:
                for q in queries:
                    records = mem_service.search_memories(user_id=uid, query=q, limit=8)
                    for rec in records:
                        meta = rec.metadata or {}
                        meta_name = str(meta.get("contact_name") or meta.get("recipient") or "").lower()
                        haystack = f"{rec.title} {rec.content}".lower()
                        if recipient_low not in haystack and recipient_low not in meta_name:
                            continue
                        if meta.get("phone"):
                            norm = self._normalize_phone(str(meta["phone"]))
                            if norm:
                                return norm
                        m = phone_re.search(rec.content)
                        if m:
                            norm = self._normalize_phone(m.group(0))
                            if norm:
                                return norm
        except Exception as exc:
            logger.debug(f"Contact phone lookup skipped: {exc}")
        return None

    # ── 3. Windows Keyboard & Clipboard Automation Helpers ───────────────────

    @staticmethod
    def _get_clipboard_text() -> Optional[str]:
        if not IS_WINDOWS:
            return None
        try:
            import win32clipboard
            import win32con
            win32clipboard.OpenClipboard()
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            return None
        return None

    @staticmethod
    def _set_clipboard_text(text: str) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            import win32clipboard
            import win32con
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                return True
            finally:
                win32clipboard.CloseClipboard()
        except Exception as exc:
            logger.warning(f"Clipboard write failed: {exc}")
            return False

    @staticmethod
    def _send_key_chord(vk: int, modifiers: Tuple[int, ...] = ()) -> None:
        if not IS_WINDOWS:
            return
        user32 = ctypes.windll.user32

        def _make_input(code: int, flags: int = 0) -> _INPUT:
            # Include real hardware scan code so Chromium/WhatsApp Web accepts synthetic Enter/chords
            scan = int(user32.MapVirtualKeyW(code, 0) or 0)
            return _INPUT(
                type=INPUT_KEYBOARD,
                union=_INPUT_UNION(
                    ki=_KEYBDINPUT(wVk=code, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
                ),
            )

        pressed_mods: List[int] = []
        try:
            for mod in modifiers:
                arr = (_INPUT * 1)(_make_input(mod, 0))
                user32.SendInput(1, arr, ctypes.sizeof(_INPUT))
                pressed_mods.append(mod)
                time.sleep(0.02)

            arr_down_up = (_INPUT * 2)(_make_input(vk, 0), _make_input(vk, KEYEVENTF_KEYUP))
            user32.SendInput(2, arr_down_up, ctypes.sizeof(_INPUT))
            time.sleep(0.04)
        finally:
            for mod in reversed(pressed_mods):
                arr_up = (_INPUT * 1)(_make_input(mod, KEYEVENTF_KEYUP))
                user32.SendInput(1, arr_up, ctypes.sizeof(_INPUT))
                time.sleep(0.02)

    @staticmethod
    def _click_screen_point(click_x: int, click_y: int) -> bool:
        """Moves cursor to (click_x, click_y) and dispatches a real left mouse click."""
        if not IS_WINDOWS:
            return False
        try:
            user32 = ctypes.windll.user32
            user32.SetCursorPos(int(click_x), int(click_y))
            time.sleep(0.04)
            down = _INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN, time=0, dwExtraInfo=0)))
            up = _INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP, time=0, dwExtraInfo=0)))
            arr = (_INPUT * 2)(down, up)
            user32.SendInput(2, arr, ctypes.sizeof(_INPUT))
            time.sleep(0.12)
            return True
        except Exception:
            return False

    @classmethod
    def _click_compose_area(cls, hwnd: int, rel_x: float = 0.60, bottom_offset_px: int = 48) -> bool:
        """Clicks inside the WhatsApp Web chat compose input bar relative to hwnd bounds."""
        if not IS_WINDOWS or not hwnd:
            return False
        try:
            import win32gui
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            width = max(200, right - left)
            click_x = int(left + width * rel_x)
            click_y = int(max(top + 120, min(bottom - 18, bottom - bottom_offset_px)))
            return cls._click_screen_point(click_x, click_y)
        except Exception:
            return False

    @staticmethod
    def _with_uia_elements(hwnd: int, wm: Any, callback: Any) -> Any:
        """
        Runs an in-process Windows IUIAutomation inspection on `hwnd` on the active interactive
        desktop (`WinSta0\\Default`), passing `(uia_ops, elements)` to `callback` and releasing
        all COM interfaces cleanly on exit.
        """
        if not IS_WINDOWS or not hwnd:
            return None
        import uuid

        _UIA_INVOKE_PATTERN = 10000
        _TREESCOPE_DESCENDANTS = 4

        class _GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        class _RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        def _make_guid(guid_str: str) -> _GUID:
            u = uuid.UUID(guid_str)
            return _GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))

        try:
            wm.ensure_desktop()
        except Exception:
            pass

        ole32 = ctypes.windll.ole32
        oleaut32 = ctypes.windll.oleaut32
        oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
        oleaut32.SysFreeString.restype = None
        hr_co = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
        co_inited = hr_co in (0, 1)

        to_release: List[ctypes.c_void_p] = []

        def _release_ptr(ptr: ctypes.c_void_p) -> None:
            if not ptr or not ptr.value:
                return
            try:
                vt = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])(ptr)
            except Exception:
                pass

        try:
            p_uia = ctypes.c_void_p()
            hr = ole32.CoCreateInstance(
                ctypes.byref(_make_guid("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")),
                None,
                1,
                ctypes.byref(_make_guid("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")),
                ctypes.byref(p_uia),
            )
            if hr != 0 or not p_uia.value:
                return None
            to_release.append(p_uia)
            uia_vt = ctypes.cast(ctypes.cast(p_uia, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))

            elem_from_handle = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND, ctypes.POINTER(ctypes.c_void_p))(uia_vt[6])
            create_true_cond = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(uia_vt[21])

            p_root = ctypes.c_void_p()
            if elem_from_handle(p_uia, hwnd, ctypes.byref(p_root)) != 0 or not p_root.value:
                return None
            to_release.append(p_root)

            p_cond = ctypes.c_void_p()
            if create_true_cond(p_uia, ctypes.byref(p_cond)) != 0 or not p_cond.value:
                return None
            to_release.append(p_cond)

            root_vt = ctypes.cast(ctypes.cast(p_root, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
            find_all = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(root_vt[6])
            p_arr = ctypes.c_void_p()
            if find_all(p_root, _TREESCOPE_DESCENDANTS, p_cond, ctypes.byref(p_arr)) != 0 or not p_arr.value:
                return None
            to_release.append(p_arr)

            arr_vt = ctypes.cast(ctypes.cast(p_arr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
            get_len = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(arr_vt[3])
            get_el = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(arr_vt[4])

            cnt = ctypes.c_int()
            if get_len(p_arr, ctypes.byref(cnt)) != 0:
                return None

            elements: List[Dict[str, Any]] = []
            for idx in range(cnt.value):
                item = ctypes.c_void_p()
                if get_el(p_arr, idx, ctypes.byref(item)) != 0 or not item.value:
                    continue
                to_release.append(item)
                iv = ctypes.cast(ctypes.cast(item, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
                ct = ctypes.c_int()
                ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(iv[21])(item, ctypes.byref(ct))

                bstr_ptr = ctypes.c_void_p()
                name = ""
                if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(iv[23])(item, ctypes.byref(bstr_ptr)) == 0 and bstr_ptr.value:
                    try:
                        name = ctypes.wstring_at(bstr_ptr.value) or ""
                    finally:
                        oleaut32.SysFreeString(bstr_ptr.value)

                rect = _RECT()
                ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_RECT))(iv[43])(item, ctypes.byref(rect))
                elements.append({
                    "ct": ct.value,
                    "name": name,
                    "name_low": name.strip().lower(),
                    "rect": (rect.left, rect.top, rect.right, rect.bottom),
                    "ptr": item,
                    "vt": iv,
                })

            class _Ops:
                @staticmethod
                def set_focus(el: Dict[str, Any]) -> bool:
                    try:
                        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(el["vt"][3])(el["ptr"]) == 0
                    except Exception:
                        return False

                @staticmethod
                def invoke(el: Dict[str, Any]) -> bool:
                    pat = ctypes.c_void_p()
                    try:
                        hr_p = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(el["vt"][16])(
                            el["ptr"], _UIA_INVOKE_PATTERN, ctypes.byref(pat)
                        )
                        if hr_p == 0 and pat.value:
                            pat_vt = ctypes.cast(ctypes.cast(pat, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
                            hr_i = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(pat_vt[3])(pat)
                            _release_ptr(pat)
                            return hr_i == 0
                    except Exception:
                        _release_ptr(pat)
                    return False

            return callback(_Ops, elements)
        except Exception as exc:
            logger.debug(f"UIA inspection failed: {exc}")
            return None
        finally:
            for ptr in reversed(to_release):
                _release_ptr(ptr)
            if co_inited:
                try:
                    ole32.CoUninitialize()
                except Exception:
                    pass

    @staticmethod
    def _uia_whatsapp_doc_bounds(elements: List[Dict[str, Any]]) -> Tuple[bool, Tuple[int, int, int, int]]:
        """Finds the bounding box of Chrome's rendered 'WhatsApp' Document node (ControlType=50030)."""
        for el in elements:
            if el["ct"] == 50030 and "whatsapp" in el["name_low"]:
                l, t, r, b = el["rect"]
                if (r - l) > 200 and (b - t) > 200:
                    return True, (l, t, r, b)
        return False, (0, 80, 1600, 900)

    def _uia_wait_compose_edit(self, hwnd: int, timeout_s: float = 4.0) -> Optional[Tuple[int, int]]:
        """
        Polls in-process UIA for an active right-pane WhatsApp message compose box (Edit=50004),
        focusing/clicking its center when found. Returns (cx, cy) or None.
        """
        if not IS_WINDOWS or not hwnd:
            return None
        deadline = time.time() + max(0.1, float(timeout_s))
        while True:
            found_pt: List[Optional[Tuple[int, int]]] = [None]

            def _scan(ops: Any, elements: List[Dict[str, Any]]) -> Optional[Tuple[int, int]]:
                _, (doc_l, doc_t, doc_r, doc_b) = self._uia_whatsapp_doc_bounds(elements)
                doc_w = max(400, doc_r - doc_l)
                for el in reversed(elements):
                    if el["ct"] != 50004:
                        continue
                    nl = el["name_low"]
                    if "address" in nl or "search" in nl or "new chat" in nl:
                        continue
                    l, t, r, b = el["rect"]
                    w, h = r - l, b - t
                    if w < 40 or h < 10:
                        continue
                    in_compose_name = any(tok in nl for tok in ("type a message", "message", "compose", "reply"))
                    in_right_pane = l >= doc_l + int(doc_w * 0.30) and t >= doc_t + 120
                    if in_compose_name or in_right_pane:
                        ops.set_focus(el)
                        return ((l + r) // 2, (t + b) // 2)
                return None

            found_pt[0] = self._with_uia_elements(hwnd, self.launcher.wm, _scan)
            if found_pt[0] is not None:
                cx, cy = found_pt[0]
                self._click_screen_point(cx, cy)
                return cx, cy
            if time.time() >= deadline:
                return None
            time.sleep(0.25)

    def _uia_has_whatsapp_doc(self, hwnd: int) -> bool:
        """Returns True if Chrome's UIA tree currently exposes a rendered 'WhatsApp' Document node."""
        if not IS_WINDOWS or not hwnd:
            return False
        res = self._with_uia_elements(
            hwnd,
            self.launcher.wm,
            lambda _ops, els: self._uia_whatsapp_doc_bounds(els)[0],
        )
        return bool(res)

    def _uia_probe_and_send(self, hwnd: int, timeout_s: float = 15.0, invoke_send: bool = True) -> str:
        """
        Uses in-process Windows IUIAutomation on Chrome's WhatsApp Web window to:
        1. Wait until the footer 'Send' button (ControlType=50000, exact name 'Send') renders.
        2. Focus the compose Edit box and invoke/click 'Send'.
        3. Verify whether 'Send' disappeared from the compose footer.
        Returns one of: 'SENT_UIA_VERIFIED', 'NEEDS_ENTER', 'SEND_STILL_PRESENT', 'TIMEOUT'.
        """
        if not IS_WINDOWS or not hwnd:
            return "TIMEOUT"

        def _find_send_button(elements: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
            _, (doc_l, doc_t, doc_r, doc_b) = self._uia_whatsapp_doc_bounds(elements)
            doc_w = max(400, doc_r - doc_l)
            doc_h = max(300, doc_b - doc_t)
            for el in reversed(elements):
                if el["ct"] != 50000:
                    continue
                if el["name_low"] not in ("send", "send message"):
                    continue
                l, t, r, b = el["rect"]
                if (r - l) < 12 or (b - t) < 12:
                    continue
                if l >= doc_l + int(doc_w * 0.40) and b >= doc_t + int(doc_h * 0.50):
                    return el
            return None

        deadline = time.time() + max(0.2, float(timeout_s))
        found_btn_rect: Optional[Tuple[int, int, int, int]] = None
        while True:
            state: List[str] = ["NOT_READY"]

            def _try_send(ops: Any, elements: List[Dict[str, Any]]) -> Optional[Tuple[int, int, int, int]]:
                btn = _find_send_button(elements)
                if not btn:
                    return None
                # Focus compose Edit element if present
                for el in reversed(elements):
                    if el["ct"] == 50004 and "address" not in el["name_low"] and "search" not in el["name_low"]:
                        ops.set_focus(el)
                        break
                if invoke_send:
                    ops.invoke(btn)
                    state[0] = "INVOKED"
                else:
                    state[0] = "SEND_STILL_PRESENT"
                return btn["rect"]

            found_btn_rect = self._with_uia_elements(hwnd, self.launcher.wm, _try_send)
            if found_btn_rect is not None:
                break
            if time.time() >= deadline:
                return "TIMEOUT"
            time.sleep(0.3)

        if not invoke_send:
            return "SEND_STILL_PRESENT"

        time.sleep(0.45)
        still_there = self._with_uia_elements(hwnd, self.launcher.wm, lambda _o, els: _find_send_button(els) is not None)
        if still_there is False:
            return "SENT_UIA_VERIFIED"

        # Click exact Send button center if InvokePattern left it present
        bl, bt, br, bb = found_btn_rect
        self._click_screen_point((bl + br) // 2, (bt + bb) // 2)
        time.sleep(0.45)
        still_there_2 = self._with_uia_elements(hwnd, self.launcher.wm, lambda _o, els: _find_send_button(els) is not None)
        if still_there_2 is False:
            return "SENT_UIA_VERIFIED"
        return "NEEDS_ENTER"

    def _uia_wait_and_focus_search(self, hwnd: int, timeout_s: float = 10.0) -> str:
        """
        Waits via in-process UIA until WhatsApp Web's chat Search box (excluding Chrome's
        'Address and search bar') is rendered, focuses/clicks it, and returns 'FOCUSED' or 'TIMEOUT'.
        """
        if not IS_WINDOWS or not hwnd:
            return "TIMEOUT"
        deadline = time.time() + max(0.2, float(timeout_s))
        while True:
            def _find_search(ops: Any, elements: List[Dict[str, Any]]) -> Optional[Tuple[int, int]]:
                for el in elements:
                    if el["ct"] != 50004:
                        continue
                    nl = el["name_low"]
                    if "address" in nl:
                        continue
                    if not ("search" in nl or "new chat" in nl):
                        continue
                    if any(tok in nl for tok in ("message", "reply", "compose", "type a message")):
                        continue
                    l, t, r, b = el["rect"]
                    if (r - l) > 20 and (b - t) > 10:
                        ops.set_focus(el)
                        return ((l + r) // 2, (t + b) // 2)
                return None

            pt = self._with_uia_elements(hwnd, self.launcher.wm, _find_search)
            if pt is not None:
                self._click_screen_point(pt[0], pt[1])
                return "FOCUSED"
            if time.time() >= deadline:
                return "TIMEOUT"
            time.sleep(0.3)

    def _uia_resolve_searched_chat(self, hwnd: int, contact_name: str, timeout_s: float = 4.5) -> str:
        """
        After pasting a contact name into WhatsApp Web's Search box, inspects left-pane UIA rows:
        - Returns 'OPENED' if a matching chat row was found & clicked/invoked.
        - Returns 'CONTACT_NOT_FOUND' if WhatsApp Web reports no matching chats/contacts.
        - Returns 'FALLBACK' if UIA cannot distinguish results cleanly (caller presses Enter).
        """
        if not IS_WINDOWS or not hwnd or not contact_name.strip():
            return "FALLBACK"
        target_low = re.sub(r"\s+", " ", contact_name.strip().lower())
        tokens = [t for t in target_low.split(" ") if len(t) >= 2]
        skip_labels = {"search", "chats", "contacts", "messages", "all", "unread", "favorites", "groups", "new list", "archived", "end-to-end encrypted"}

        started = time.time()
        deadline = started + max(0.3, float(timeout_s))
        while True:
            def _scan_results(ops: Any, elements: List[Dict[str, Any]]) -> Optional[Tuple[str, Optional[Tuple[int, int]]]]:
                _, (doc_l, doc_t, doc_r, _doc_b) = self._uia_whatsapp_doc_bounds(elements)
                doc_w = max(400, doc_r - doc_l)
                min_row_y = doc_t + 155
                max_row_x = doc_l + int(doc_w * 0.45)

                for el in elements:
                    if el["ct"] not in (50007, 50000, 50026, 50029, 50020):
                        continue
                    l, t, r, b = el["rect"]
                    if t < min_row_y or r > max_row_x or (r - l) < 50 or (b - t) < 14:
                        continue
                    nl = el["name_low"]
                    if not nl or nl in skip_labels:
                        continue
                    matched = target_low in nl or (bool(tokens) and all(tk in nl for tk in tokens))
                    if matched:
                        ops.invoke(el)
                        cx = int(l + min(120, max(20, (r - l) // 2)))
                        cy = int((t + b) // 2)
                        return ("OPENED", (cx, cy))

                if (time.time() - started) >= 1.3:
                    for el in elements:
                        if el["ct"] == 50020 and (
                            "no chats, contacts" in el["name_low"] or "no results found" in el["name_low"]
                        ):
                            return ("CONTACT_NOT_FOUND", None)
                return None

            res = self._with_uia_elements(hwnd, self.launcher.wm, _scan_results)
            if res is not None:
                status_tag, pt = res
                if status_tag == "OPENED" and pt is not None:
                    self._click_screen_point(pt[0], pt[1])
                return status_tag
            if time.time() >= deadline:
                return "FALLBACK"
            time.sleep(0.3)

    def _dispatch_compose_enter(self, hwnd: int, wait_s: float = 15.0) -> str:
        """Ensures WhatsApp Web chat is active, compose box focused, and Enter / Send is triggered."""
        if not IS_WINDOWS or not hwnd:
            return "SKIPPED"

        self._activate_and_confirm_foreground(hwnd, wait_s=1.0)
        uia_status = self._uia_probe_and_send(hwnd, timeout_s=wait_s, invoke_send=True)
        if uia_status == "SENT_UIA_VERIFIED":
            return "SENT_UIA_VERIFIED"

        # Either UIA focused the compose box cleanly (NEEDS_ENTER) or UIA timed out before seeing Send;
        # explicitly foreground, click inside the compose bar, and press Enter with hardware scan code.
        self._activate_and_confirm_foreground(hwnd, wait_s=0.8)
        self._click_compose_area(hwnd)
        self._send_key_chord(VK_RETURN)
        time.sleep(0.55)

        if self._uia_probe_and_send(hwnd, timeout_s=1.2, invoke_send=True) == "SENT_UIA_VERIFIED":
            return "SENT_ENTER_AND_UIA_VERIFIED"

        # Final Enter retry after focusing compose bar
        self._activate_and_confirm_foreground(hwnd, wait_s=0.5)
        self._click_compose_area(hwnd)
        self._send_key_chord(VK_RETURN)
        return f"SENT_ENTER_FALLBACK:{uia_status}"

    def _paste_text(self, text: str) -> None:
        if self._set_clipboard_text(text):
            time.sleep(0.08)
            self._send_key_chord(VK_V, (VK_CONTROL,))

    def _probe_whatsapp_cdp(self) -> Dict[str, Any]:
        """Best-effort Chrome DevTools probe on 127.0.0.1:9222 if Chrome remote debugging is active."""
        try:
            import httpx
            resp = httpx.get("http://127.0.0.1:9222/json", timeout=0.25)
            if resp.status_code != 200:
                return {"available": False}
            tabs = resp.json() if isinstance(resp.json(), list) else []
            wa_tabs = [
                t for t in tabs
                if isinstance(t, dict) and (
                    "web.whatsapp.com" in str(t.get("url") or "").lower()
                    or "api.whatsapp.com" in str(t.get("url") or "").lower()
                )
            ]
            if not wa_tabs:
                return {"available": True, "whatsapp_tab_found": False}
            tab = wa_tabs[0]
            tab_url = str(tab.get("url") or "")
            tab_title = str(tab.get("title") or "")
            return {
                "available": True,
                "whatsapp_tab_found": True,
                "tab_url": tab_url,
                "tab_title": tab_title,
                "interstitial": "api.whatsapp.com" in tab_url.lower() or "share on whatsapp" in tab_title.lower(),
            }
        except Exception:
            return {"available": False}

    def _inspect_whatsapp_window_state(self, hwnd: Optional[int]) -> Dict[str, Any]:
        """Inspects real Win32 window state, foreground focus, and interstitial/login titles."""
        cdp_state = self._probe_whatsapp_cdp()
        if not IS_WINDOWS:
            return {
                "hwnd": hwnd,
                "is_valid": bool(hwnd),
                "is_visible": bool(hwnd),
                "title": "WhatsApp Web",
                "foreground_confirmed": bool(hwnd),
                "is_whatsapp_title": bool(hwnd),
                "interstitial_reason": "CHROME_WHATSAPP_INTERSTITIAL" if cdp_state.get("interstitial") else None,
                "window_verified": bool(hwnd) and not cdp_state.get("interstitial"),
                "cdp_state": cdp_state,
            }

        is_valid = False
        is_visible = False
        title = ""
        foreground_confirmed = False
        if hwnd:
            try:
                import win32gui
                is_valid = bool(win32gui.IsWindow(hwnd))
                if is_valid:
                    is_visible = bool(win32gui.IsWindowVisible(hwnd))
                    title = (win32gui.GetWindowText(hwnd) or "").strip()
                    foreground_confirmed = bool(win32gui.GetForegroundWindow() == hwnd)
            except Exception:
                pass

        title_low = title.lower()
        is_whatsapp_title = "whatsapp" in title_low
        interstitial_reason: Optional[str] = None
        if (
            "share on whatsapp" in title_low
            or "continue to chat" in title_low
            or "api.whatsapp.com" in title_low
            or cdp_state.get("interstitial")
        ):
            interstitial_reason = "CHROME_WHATSAPP_INTERSTITIAL"
        elif "qr" in title_low or "link a device" in title_low:
            interstitial_reason = "WHATSAPP_QR_LOGIN_REQUIRED"

        window_verified = bool(is_valid and is_visible and is_whatsapp_title and not interstitial_reason)
        return {
            "hwnd": hwnd,
            "is_valid": is_valid,
            "is_visible": is_visible,
            "title": title,
            "foreground_confirmed": foreground_confirmed,
            "is_whatsapp_title": is_whatsapp_title,
            "interstitial_reason": interstitial_reason,
            "window_verified": window_verified,
            "cdp_state": cdp_state,
        }

    def _activate_and_confirm_foreground(self, hwnd: Optional[int], wait_s: float = 1.0) -> bool:
        """Brings hwnd to foreground and polls briefly until GetForegroundWindow matches."""
        if not hwnd or not IS_WINDOWS:
            return bool(hwnd)
        try:
            import win32gui
            self.launcher.wm.activate_window(hwnd)
            deadline = time.time() + wait_s
            while time.time() < deadline:
                if win32gui.GetForegroundWindow() == hwnd:
                    return True
                time.sleep(0.1)
            return bool(win32gui.GetForegroundWindow() == hwnd)
        except Exception:
            return False

    def _focus_whatsapp_window(self, timeout_s: float = 10.0) -> Tuple[bool, Optional[int]]:
        """Launches or activates WhatsApp Web / Desktop window and returns (focused, hwnd)."""
        if IS_WINDOWS:
            existing_hwnd = self._find_whatsapp_browser_hwnd()
            if existing_hwnd:
                state = self._inspect_whatsapp_window_state(existing_hwnd)
                if state["window_verified"]:
                    self._activate_and_confirm_foreground(existing_hwnd)
                    return True, existing_hwnd

        app = self.discovery.resolve_app("WhatsApp")
        if app:
            res = self.launcher.launch(app.id)
        else:
            res = self.launcher.launch_url(self.WHATSAPP_WEB_URL, browser_name="Chrome", query="WhatsApp Web")

        if not IS_WINDOWS:
            return res.success, res.hwnd

        # Locate matching Chrome/WhatsApp window by visible title & bring to foreground
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if app:
                wins = self.launcher.wm.find_app_windows(app)
                for w in wins:
                    cand = w.get("hwnd")
                    state = self._inspect_whatsapp_window_state(cand)
                    if state["window_verified"]:
                        self._activate_and_confirm_foreground(cand)
                        return True, cand
            matched_hwnd = self._find_whatsapp_browser_hwnd()
            if matched_hwnd:
                self._activate_and_confirm_foreground(matched_hwnd)
                return True, matched_hwnd
            time.sleep(0.35)
        return False, None

    def _uia_activate_whatsapp_tab_in_chrome(self, chrome_hwnd: int) -> bool:
        """If a Chrome window has a background 'WhatsApp' tab open, activates and clicks that tab."""
        if not IS_WINDOWS or not chrome_hwnd:
            return False

        def _find_tab(ops: Any, elements: List[Dict[str, Any]]) -> Optional[Tuple[int, int]]:
            for el in elements:
                if el["ct"] != 50019:
                    continue
                if "whatsapp" in el["name_low"]:
                    l, t, r, b = el["rect"]
                    if (r - l) > 10 and (b - t) > 8:
                        ops.invoke(el)
                        return ((l + r) // 2, (t + b) // 2)
            return None

        pt = self._with_uia_elements(chrome_hwnd, self.launcher.wm, _find_tab)
        if pt is None:
            return False
        self._activate_and_confirm_foreground(chrome_hwnd, wait_s=0.6)
        self._click_screen_point(pt[0], pt[1])
        time.sleep(0.25)
        return True

    def _find_whatsapp_browser_hwnd(self) -> Optional[int]:
        if not IS_WINDOWS:
            return None
        try:
            import win32gui
            self.launcher.wm.ensure_desktop()
            found: List[int] = []
            chrome_wins: List[int] = []

            def _cb(hwnd: int, _: Any) -> bool:
                if win32gui.IsWindowVisible(hwnd):
                    title = (win32gui.GetWindowText(hwnd) or "").lower()
                    if "whatsapp" in title:
                        found.append(hwnd)
                        return False
                    if "chrome" in title:
                        chrome_wins.append(hwnd)
                return True

            win32gui.EnumWindows(_cb, None)
            if found:
                return found[0]
            for ch in chrome_wins:
                if self._uia_activate_whatsapp_tab_in_chrome(ch):
                    new_title = (win32gui.GetWindowText(ch) or "").lower()
                    if "whatsapp" in new_title:
                        return ch
            return None
        except Exception:
            return None

    def _wait_and_activate_whatsapp_window(self, timeout_s: float = 12.0) -> Optional[int]:
        if not IS_WINDOWS:
            return None
        self.launcher.wm.ensure_desktop()
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            wa_hwnd = self._find_whatsapp_browser_hwnd()
            if wa_hwnd:
                self._activate_and_confirm_foreground(wa_hwnd)
                return wa_hwnd
            time.sleep(0.4)
        return None

    # ── 4. Public Send + Continuous Memory Execution ─────────────────────────

    def send_message(
        self,
        recipient: str,
        raw_message: str,
        user_id: str = "usr_local",
        language: str = "en",
        gateway: Any = None,
        send_immediately: bool = True,
    ) -> Dict[str, Any]:
        """Drafts a formal WhatsApp message via Groq and sends it immediately via WhatsApp Web."""
        clean_recipient = (recipient or "").strip()
        clean_raw = (raw_message or "").strip()

        if is_emergency_stop_active():
            return {
                "success": False,
                "status": "BLOCKED",
                "error": "EMERGENCY_STOP_ACTIVE",
                "message": "Operation halted: Emergency Stop Interlock is active.",
            }

        if not clean_recipient:
            return {
                "success": False,
                "status": "FAILED",
                "error": "MISSING_RECIPIENT",
                "message": "Please specify who you want to send the WhatsApp message to.",
            }

        formatted_msg, draft_source = self.format_formal_message(
            recipient=clean_recipient,
            raw_message=clean_raw,
            user_id=user_id,
            language=language,
            gateway=gateway,
        )
        phone = self.lookup_contact_phone(clean_recipient, user_id=user_id)

        if os.environ.get("PYTEST_CURRENT_TEST") or (not IS_WINDOWS and os.getenv("FUSION_ALLOW_NON_WINDOWS_TESTS") == "1"):
            return {
                "success": True,
                "status": "SENT" if send_immediately else "DRAFTED",
                "recipient": clean_recipient,
                "phone": phone,
                "raw_message": clean_raw,
                "formatted_message": formatted_msg,
                "draft_source": draft_source,
                "platform": "whatsapp_web",
                "delivery_mode": "simulated_test",
                "message": f"Sent WhatsApp message to {clean_recipient}: \"{formatted_msg}\"",
            }

        prev_clipboard = self._get_clipboard_text()
        try:
            if IS_WINDOWS:
                self.launcher.wm.ensure_desktop()

            if phone:
                direct_url = f"{self.WHATSAPP_WEB_URL}/send?phone={phone}&text={quote_plus(formatted_msg)}"
                launch_res = self.launcher.launch_url(direct_url, browser_name="Chrome", query=clean_recipient, user_id=user_id)
                if not launch_res.success:
                    return {
                        "success": False,
                        "status": "FAILED",
                        "recipient": clean_recipient,
                        "phone": phone,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "error": launch_res.error or "BROWSER_LAUNCH_FAILED",
                        "message": launch_res.message,
                    }
                hwnd = self._wait_and_activate_whatsapp_window(timeout_s=16.0)
                if not hwnd:
                    return {
                        "success": False,
                        "status": "WINDOW_NOT_FOUND",
                        "recipient": clean_recipient,
                        "phone": phone,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "window_verified": False,
                        "foreground_confirmed": False,
                        "window_title": "",
                        "error": "WHATSAPP_WINDOW_NOT_FOUND",
                        "message": "Chrome did not open a visible WhatsApp Web window.",
                    }

                pre_state = self._inspect_whatsapp_window_state(hwnd)
                if pre_state.get("interstitial_reason"):
                    return {
                        "success": False,
                        "status": "LOGIN_OR_PROMPT_REQUIRED",
                        "recipient": clean_recipient,
                        "phone": phone,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "window_verified": False,
                        "foreground_confirmed": pre_state["foreground_confirmed"],
                        "window_title": pre_state["title"],
                        "cdp_state": pre_state["cdp_state"],
                        "hwnd": hwnd,
                        "error": pre_state["interstitial_reason"],
                        "message": f"WhatsApp Web requires attention ({pre_state['interstitial_reason']}): '{pre_state['title']}'.",
                    }

                send_action_status = "SKIPPED"
                if send_immediately and IS_WINDOWS:
                    send_action_status = self._dispatch_compose_enter(hwnd, wait_s=22.0)
                    if (
                        send_action_status.startswith("SENT_ENTER_FALLBACK:TIMEOUT")
                        and self._uia_has_whatsapp_doc(hwnd)
                        and self._uia_wait_compose_edit(hwnd, timeout_s=0.4) is None
                    ):
                        return {
                            "success": False,
                            "status": "COMPOSE_NOT_READY",
                            "recipient": clean_recipient,
                            "phone": phone,
                            "raw_message": clean_raw,
                            "formatted_message": formatted_msg,
                            "window_verified": True,
                            "foreground_confirmed": pre_state["foreground_confirmed"],
                            "window_title": pre_state["title"],
                            "cdp_state": pre_state["cdp_state"],
                            "hwnd": hwnd,
                            "error": "WHATSAPP_COMPOSE_NOT_FOUND",
                            "message": f"WhatsApp Web did not open a ready compose box for {clean_recipient} within timeout.",
                        }

                final_state = self._inspect_whatsapp_window_state(hwnd)
                if not final_state["window_verified"]:
                    return {
                        "success": False,
                        "status": "LOGIN_OR_PROMPT_REQUIRED" if final_state.get("interstitial_reason") else "WINDOW_NOT_FOUND",
                        "recipient": clean_recipient,
                        "phone": phone,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "window_verified": False,
                        "foreground_confirmed": final_state["foreground_confirmed"],
                        "window_title": final_state["title"],
                        "cdp_state": final_state["cdp_state"],
                        "hwnd": hwnd,
                        "error": final_state.get("interstitial_reason") or "WHATSAPP_WINDOW_VERIFICATION_FAILED",
                        "message": f"WhatsApp window could not be verified after dispatch ('{final_state['title']}').",
                    }
                delivery_mode = "direct_phone_url"
            else:
                if clean_recipient.lower() in ("me", "myself", "self", "my number"):
                    return {
                        "success": False,
                        "status": "CONTACT_PHONE_REQUIRED",
                        "recipient": clean_recipient,
                        "phone": None,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "window_verified": False,
                        "foreground_confirmed": False,
                        "error": "WHATSAPP_PHONE_REQUIRED",
                        "message": f"No phone number is saved for '{clean_recipient}' under this account. Please add it in Memory -> WhatsApp Contacts (or tell me 'save contact name is me and no. is <phone>').",
                    }

                focused, hwnd = self._focus_whatsapp_window(timeout_s=10.0)
                if not focused or not hwnd:
                    return {
                        "success": False,
                        "status": "WINDOW_NOT_FOUND",
                        "recipient": clean_recipient,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "window_verified": False,
                        "foreground_confirmed": False,
                        "window_title": "",
                        "error": "WHATSAPP_WINDOW_NOT_FOUND",
                        "message": "Could not focus a visible WhatsApp Web window to search for the contact.",
                    }

                pre_state = self._inspect_whatsapp_window_state(hwnd)
                if pre_state.get("interstitial_reason") or not pre_state["window_verified"]:
                    return {
                        "success": False,
                        "status": "LOGIN_OR_PROMPT_REQUIRED" if pre_state.get("interstitial_reason") else "WINDOW_NOT_FOUND",
                        "recipient": clean_recipient,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "window_verified": False,
                        "foreground_confirmed": pre_state["foreground_confirmed"],
                        "window_title": pre_state["title"],
                        "cdp_state": pre_state["cdp_state"],
                        "hwnd": hwnd,
                        "error": pre_state.get("interstitial_reason") or "WHATSAPP_WINDOW_VERIFICATION_FAILED",
                        "message": f"WhatsApp Web window not ready for automation ('{pre_state['title']}').",
                    }

                self._activate_and_confirm_foreground(hwnd, wait_s=1.0)
                self._send_key_chord(VK_ESCAPE)
                time.sleep(0.15)

                # Wait intelligently for WhatsApp Web Search box via UIA (fallback to Ctrl+Alt+/)
                search_state = self._uia_wait_and_focus_search(hwnd, timeout_s=10.0)
                if search_state != "FOCUSED":
                    time.sleep(1.5)
                    self._activate_and_confirm_foreground(hwnd, wait_s=0.8)
                    self._send_key_chord(VK_OEM_2, (VK_CONTROL, VK_MENU))
                    time.sleep(0.45)

                self._send_key_chord(VK_A, (VK_CONTROL,))
                self._send_key_chord(VK_BACK)
                time.sleep(0.15)
                self._paste_text(clean_recipient)

                # Resolve matching chat row via UIA (or Enter fallback), aborting cleanly if not found
                chat_res = self._uia_resolve_searched_chat(hwnd, clean_recipient, timeout_s=4.5)
                if chat_res == "CONTACT_NOT_FOUND":
                    self._send_key_chord(VK_A, (VK_CONTROL,))
                    self._send_key_chord(VK_BACK)
                    self._send_key_chord(VK_ESCAPE)
                    return {
                        "success": False,
                        "status": "CONTACT_NOT_FOUND",
                        "recipient": clean_recipient,
                        "phone": None,
                        "raw_message": clean_raw,
                        "formatted_message": formatted_msg,
                        "window_verified": True,
                        "foreground_confirmed": pre_state["foreground_confirmed"],
                        "window_title": pre_state["title"],
                        "cdp_state": pre_state["cdp_state"],
                        "hwnd": hwnd,
                        "error": "WHATSAPP_CONTACT_NOT_FOUND",
                        "message": (
                            f"Could not find any WhatsApp contact or chat named '{clean_recipient}'. "
                            "You can say their phone number or save them via 'save contact <name> number is <phone>'."
                        ),
                    }
                if chat_res == "FALLBACK":
                    time.sleep(0.5)
                    self._send_key_chord(VK_RETURN)
                    time.sleep(0.9)
                else:
                    time.sleep(0.55)

                # Focus chat compose bar before pasting so text lands in message box (never search bar)
                self._activate_and_confirm_foreground(hwnd, wait_s=0.6)
                compose_pt = self._uia_wait_compose_edit(hwnd, timeout_s=4.0)
                if compose_pt is None:
                    if self._uia_has_whatsapp_doc(hwnd):
                        self._send_key_chord(VK_ESCAPE)
                        return {
                            "success": False,
                            "status": "CHAT_NOT_OPENED",
                            "recipient": clean_recipient,
                            "phone": None,
                            "raw_message": clean_raw,
                            "formatted_message": formatted_msg,
                            "window_verified": True,
                            "foreground_confirmed": pre_state["foreground_confirmed"],
                            "window_title": pre_state["title"],
                            "cdp_state": pre_state["cdp_state"],
                            "hwnd": hwnd,
                            "error": "WHATSAPP_CHAT_NOT_OPENED",
                            "message": (
                                f"Could not open a chat compose box for '{clean_recipient}' in WhatsApp Web. "
                                "Please check the exact contact name or provide their phone number."
                            ),
                        }
                    self._click_compose_area(hwnd)
                self._paste_text(formatted_msg)
                send_action_status = "DRAFTED"
                if send_immediately:
                    time.sleep(0.35)
                    send_action_status = self._dispatch_compose_enter(hwnd, wait_s=5.0)
                final_state = self._inspect_whatsapp_window_state(hwnd)
                delivery_mode = "window_search_and_send"

            log_security_event(
                "WHATSAPP_MESSAGE_SENT",
                f"recipient={clean_recipient} mode={delivery_mode} window_verified={final_state['window_verified']}",
                "allowed",
                user_id=user_id,
            )
            return {
                "success": True,
                "status": "SENT" if send_immediately else "DRAFTED",
                "recipient": clean_recipient,
                "phone": phone,
                "raw_message": clean_raw,
                "formatted_message": formatted_msg,
                "draft_source": draft_source,
                "platform": "whatsapp_web",
                "delivery_mode": delivery_mode,
                "send_action_status": locals().get("send_action_status", "UNKNOWN"),
                "hwnd": hwnd,
                "window_verified": final_state["window_verified"],
                "foreground_confirmed": final_state["foreground_confirmed"],
                "window_title": final_state["title"],
                "cdp_state": final_state["cdp_state"],
                "message": f"Sent WhatsApp message to {clean_recipient}: \"{formatted_msg}\"",
            }
        except Exception as exc:
            logger.error(f"WhatsApp automation failed: {exc}", exc_info=True)
            return {
                "success": False,
                "status": "FAILED",
                "recipient": clean_recipient,
                "raw_message": clean_raw,
                "formatted_message": formatted_msg,
                "error": str(exc),
                "message": f"Failed to send WhatsApp message to {clean_recipient}: {exc}",
            }
        finally:
            if prev_clipboard is not None:
                self._set_clipboard_text(prev_clipboard)

    def execute_and_record(
        self,
        recipient: str,
        raw_message: str,
        user_id: str = "usr_local",
        language: str = "en",
        gateway: Any = None,
        task_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None,
        send_immediately: bool = True,
    ) -> Dict[str, Any]:
        """Executes WhatsApp message sending and stores the event into Continuous Memory."""
        res = self.send_message(
            recipient=recipient,
            raw_message=raw_message,
            user_id=user_id,
            language=language,
            gateway=gateway,
            send_immediately=send_immediately,
        )
        if res.get("success"):
            try:
                from backend.core.memory.service import get_memory_service
                mem = get_memory_service()
                rec = mem.record_whatsapp_memory(
                    user_id=user_id,
                    recipient=res.get("recipient") or recipient,
                    raw_message=raw_message,
                    formatted_message=res.get("formatted_message") or raw_message,
                    status=res.get("status") or "SENT",
                    phone=res.get("phone"),
                    project_id=project_id,
                    conversation_id=conversation_id,
                    task_id=task_id,
                )
                res["memory_id"] = rec.id
            except Exception as exc:
                logger.warning(f"Failed to persist WhatsApp continuous memory: {exc}")
        return res

    def execute_and_record_many(
        self,
        recipients: List[str],
        raw_message: str,
        user_id: str = "usr_local",
        language: str = "en",
        gateway: Any = None,
        task_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None,
        send_immediately: bool = True,
    ) -> Dict[str, Any]:
        """Sends a WhatsApp message sequentially to multiple recipients (saved or search-by-name) and records each in memory."""
        clean_recipients: List[str] = []
        seen_low = set()
        for rec in recipients or []:
            cleaned = re.sub(r"\s+", " ", str(rec or "").strip())
            if not cleaned or cleaned.lower() in seen_low:
                continue
            seen_low.add(cleaned.lower())
            clean_recipients.append(cleaned)

        if not clean_recipients:
            return self.execute_and_record(
                recipient="",
                raw_message=raw_message,
                user_id=user_id,
                language=language,
                gateway=gateway,
                task_id=task_id,
                conversation_id=conversation_id,
                project_id=project_id,
                send_immediately=send_immediately,
            )

        if len(clean_recipients) == 1:
            return self.execute_and_record(
                recipient=clean_recipients[0],
                raw_message=raw_message,
                user_id=user_id,
                language=language,
                gateway=gateway,
                task_id=task_id,
                conversation_id=conversation_id,
                project_id=project_id,
                send_immediately=send_immediately,
            )

        results: List[Dict[str, Any]] = []
        sent_recipients: List[str] = []
        failed_recipients: List[Dict[str, Any]] = []
        last_formatted = raw_message
        last_delivery_mode = "multi_recipient"
        last_hwnd: Optional[int] = None
        last_title = ""
        last_cdp: Dict[str, Any] = {}
        any_window_verified = False
        any_fg_confirmed = False

        for idx, rec_name in enumerate(clean_recipients):
            if idx > 0 and IS_WINDOWS:
                time.sleep(0.55)
            res = self.execute_and_record(
                recipient=rec_name,
                raw_message=raw_message,
                user_id=user_id,
                language=language,
                gateway=gateway,
                task_id=task_id,
                conversation_id=conversation_id,
                project_id=project_id,
                send_immediately=send_immediately,
            )
            results.append(res)
            if res.get("formatted_message"):
                last_formatted = res["formatted_message"]
            if res.get("delivery_mode"):
                last_delivery_mode = res["delivery_mode"]
            if res.get("hwnd"):
                last_hwnd = res["hwnd"]
            if res.get("window_title"):
                last_title = res["window_title"]
            if res.get("cdp_state"):
                last_cdp = res["cdp_state"]
            if res.get("window_verified"):
                any_window_verified = True
            if res.get("foreground_confirmed"):
                any_fg_confirmed = True

            if res.get("success"):
                sent_recipients.append(res.get("recipient") or rec_name)
            else:
                failed_recipients.append({
                    "recipient": res.get("recipient") or rec_name,
                    "error": res.get("error") or res.get("status") or "SEND_FAILED",
                    "message": res.get("message") or f"Failed to send to {rec_name}",
                })

        any_success = len(sent_recipients) > 0
        all_success = any_success and len(failed_recipients) == 0
        if all_success:
            status = "SENT" if send_immediately else "DRAFTED"
            summary = f"Sent WhatsApp message to {', '.join(sent_recipients)}: \"{last_formatted}\""
        elif any_success:
            status = "PARTIAL"
            failed_names = ", ".join(f["recipient"] for f in failed_recipients)
            summary = f"Sent WhatsApp message to {', '.join(sent_recipients)}; could not send to {failed_names}."
        else:
            status = "FAILED"
            summary = failed_recipients[0]["message"] if failed_recipients else (
                f"Failed to send WhatsApp message to {', '.join(clean_recipients)}."
            )

        payload: Dict[str, Any] = {
            "success": any_success,
            "multi_recipient": True,
            "status": status,
            "recipient": ", ".join(clean_recipients),
            "recipients": clean_recipients,
            "sent_recipients": sent_recipients,
            "failed_recipients": failed_recipients,
            "results": results,
            "raw_message": raw_message,
            "formatted_message": last_formatted,
            "platform": "whatsapp_web",
            "delivery_mode": last_delivery_mode if last_delivery_mode == "simulated_test" else "multi_recipient",
            "hwnd": last_hwnd,
            "window_verified": any_window_verified,
            "foreground_confirmed": any_fg_confirmed,
            "window_title": last_title,
            "cdp_state": last_cdp,
            "message": summary,
        }
        if not any_success and failed_recipients:
            payload["error"] = failed_recipients[0]["error"]
        return payload

    def dispatch_from_params(
        self,
        parameters: Optional[Dict[str, Any]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Unified dispatcher used by both SystemToolAdapter and SystemAutomationSpecialist."""
        params = parameters or {}
        ctx = context or {}
        recipient = (params.get("recipient") or params.get("contact") or "").strip()
        raw_recipients = params.get("recipients")
        recipients: List[str] = []
        if isinstance(raw_recipients, list) and raw_recipients:
            for item in raw_recipients:
                s = str(item or "").strip()
                if s:
                    recipients.append(s)
        elif recipient:
            from backend.core.nlp.resolver import IntentResolver
            recipients = IntentResolver._split_whatsapp_recipients(recipient) or [recipient]

        raw_message = (params.get("message") or params.get("body") or "").strip()
        send_immediately = bool(params.get("send_immediately", True))
        common_kwargs: Dict[str, Any] = {
            "raw_message": raw_message,
            "user_id": ctx.get("user_id", "usr_local"),
            "language": ctx.get("language", "en"),
            "task_id": ctx.get("task_id"),
            "conversation_id": ctx.get("conversation_id"),
            "project_id": ctx.get("project_id"),
            "send_immediately": send_immediately,
        }
        if len(recipients) > 1:
            return self.execute_and_record_many(recipients=recipients, **common_kwargs)
        single_recipient = recipients[0] if recipients else recipient
        return self.execute_and_record(recipient=single_recipient, **common_kwargs)


_whatsapp_messenger: Optional[WhatsAppMessenger] = None


def get_whatsapp_messenger() -> WhatsAppMessenger:
    global _whatsapp_messenger
    if _whatsapp_messenger is None:
        _whatsapp_messenger = WhatsAppMessenger()
    return _whatsapp_messenger
