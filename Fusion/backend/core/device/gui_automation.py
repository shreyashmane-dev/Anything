"""
FUSION Fast Windows GUI Automation Engine
Direct Win32 (ctypes + pywin32) clipboard-paste typing and vector-stroke Paint drawing.
Designed for sub-second response latency and zero extra dependencies.
"""

from __future__ import annotations

import base64
import ctypes
import io
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    import win32api
    import win32clipboard
    import win32con
    import win32gui
    import win32process
    _WIN32_AVAILABLE = True
except ImportError:
    win32api = None
    win32clipboard = None
    win32con = None
    win32gui = None
    win32process = None
    _WIN32_AVAILABLE = False

from backend.core.device.app_launcher import get_app_launcher

logger = logging.getLogger("fusion.device.gui")

Stroke = List[Tuple[float, float]]


# ──────────────────────────────────────────────────────────────────────────────
# Built-In Instant Vector Templates (normalized [0.0 .. 1.0] coordinates)
# ──────────────────────────────────────────────────────────────────────────────

def _circle_points(cx: float, cy: float, r: float, segments: int = 28, start_deg: float = 0.0, end_deg: float = 360.0) -> Stroke:
    pts: Stroke = []
    for i in range(segments + 1):
        ang = math.radians(start_deg + (end_deg - start_deg) * (i / segments))
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def _house_strokes() -> List[Stroke]:
    strokes: List[Stroke] = [
        # Pitched roof with clean eaves overhang (closed triangle)
        [(0.20, 0.44), (0.50, 0.16), (0.80, 0.44), (0.20, 0.44)],
        # Main walls
        [(0.27, 0.44), (0.27, 0.86), (0.73, 0.86), (0.73, 0.44)],
        # Chimney flush on roof slope + cap
        [(0.60, 0.253), (0.60, 0.13), (0.68, 0.13), (0.68, 0.328)],
        [(0.585, 0.13), (0.695, 0.13)],
        # Front door + handle
        [(0.44, 0.86), (0.44, 0.62), (0.56, 0.62), (0.56, 0.86)],
        [(0.535, 0.74), (0.535, 0.76)],
        # Left window + muntins
        [(0.31, 0.52), (0.40, 0.52), (0.40, 0.63), (0.31, 0.63), (0.31, 0.52)],
        [(0.355, 0.52), (0.355, 0.63)],
        [(0.31, 0.575), (0.40, 0.575)],
        # Right window + muntins
        [(0.60, 0.52), (0.69, 0.52), (0.69, 0.63), (0.60, 0.63), (0.60, 0.52)],
        [(0.645, 0.52), (0.645, 0.63)],
        [(0.60, 0.575), (0.69, 0.575)],
        # Ground line & front walkway
        [(0.08, 0.86), (0.92, 0.86)],
        [(0.44, 0.86), (0.38, 0.94)],
        [(0.56, 0.86), (0.62, 0.94)],
        # Sun + rays
        _circle_points(0.84, 0.18, 0.058, segments=24),
        [(0.84, 0.08), (0.84, 0.105)],
        [(0.84, 0.255), (0.84, 0.28)],
        [(0.74, 0.18), (0.765, 0.18)],
        [(0.915, 0.18), (0.94, 0.18)],
    ]
    return strokes


def _star_strokes() -> List[Stroke]:
    pts: Stroke = []
    outer_r = 0.36
    inner_r = 0.15
    cx, cy = 0.50, 0.52
    for i in range(11):
        r = outer_r if i % 2 == 0 else inner_r
        ang = math.radians(-90 + i * 36)
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return [pts]


def _heart_strokes() -> List[Stroke]:
    pts: Stroke = []
    steps = 44
    for i in range(steps + 1):
        t = (2.0 * math.pi * i) / steps
        x = 16.0 * (math.sin(t) ** 3)
        y = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((0.50 + x / 42.0, 0.50 + y / 42.0))
    return [pts]


def _smiley_strokes() -> List[Stroke]:
    return [
        _circle_points(0.50, 0.50, 0.34, segments=32),
        _circle_points(0.38, 0.40, 0.035, segments=12),
        _circle_points(0.62, 0.40, 0.035, segments=12),
        _circle_points(0.50, 0.50, 0.20, segments=20, start_deg=25.0, end_deg=155.0),
    ]


def _tree_strokes() -> List[Stroke]:
    return [
        # Trunk
        [(0.45, 0.88), (0.45, 0.62), (0.55, 0.62), (0.55, 0.88), (0.45, 0.88)],
        # Layered pine tiers
        [(0.26, 0.62), (0.50, 0.38), (0.74, 0.62), (0.26, 0.62)],
        [(0.31, 0.46), (0.50, 0.25), (0.69, 0.46), (0.31, 0.46)],
        [(0.36, 0.32), (0.50, 0.14), (0.64, 0.32), (0.36, 0.32)],
    ]


def _car_strokes() -> List[Stroke]:
    return [
        # Lower chassis + cabin silhouette
        [
            (0.18, 0.66), (0.18, 0.52), (0.30, 0.50), (0.38, 0.34),
            (0.64, 0.34), (0.72, 0.50), (0.84, 0.54), (0.84, 0.66),
            (0.18, 0.66),
        ],
        # Window
        [(0.34, 0.48), (0.40, 0.37), (0.62, 0.37), (0.68, 0.48), (0.34, 0.48)],
        # Wheels
        _circle_points(0.32, 0.69, 0.075, segments=20),
        _circle_points(0.70, 0.69, 0.075, segments=20),
        # Road
        [(0.10, 0.77), (0.90, 0.77)],
    ]


def _flower_strokes() -> List[Stroke]:
    strokes: List[Stroke] = [_circle_points(0.50, 0.36, 0.07, segments=18)]
    for k in range(6):
        ang = math.radians(k * 60)
        px = 0.50 + 0.15 * math.cos(ang)
        py = 0.36 + 0.15 * math.sin(ang)
        strokes.append(_circle_points(px, py, 0.08, segments=16))
    # Stem & leaves
    strokes.append([(0.50, 0.44), (0.50, 0.86)])
    strokes.append([(0.50, 0.68), (0.38, 0.58), (0.44, 0.70), (0.50, 0.68)])
    strokes.append([(0.50, 0.74), (0.62, 0.64), (0.56, 0.76), (0.50, 0.74)])
    return strokes


def _sun_strokes() -> List[Stroke]:
    strokes: List[Stroke] = [_circle_points(0.50, 0.50, 0.18, segments=28)]
    for k in range(12):
        ang = math.radians(k * 30)
        strokes.append([
            (0.50 + 0.24 * math.cos(ang), 0.50 + 0.24 * math.sin(ang)),
            (0.50 + 0.35 * math.cos(ang), 0.50 + 0.35 * math.sin(ang)),
        ])
    return strokes


def _cube_strokes() -> List[Stroke]:
    return [
        [(0.28, 0.36), (0.64, 0.36), (0.64, 0.76), (0.28, 0.76), (0.28, 0.36)],
        [(0.40, 0.24), (0.76, 0.24), (0.76, 0.64), (0.40, 0.64), (0.40, 0.24)],
        [(0.28, 0.36), (0.40, 0.24)],
        [(0.64, 0.36), (0.76, 0.24)],
        [(0.64, 0.76), (0.76, 0.64)],
        [(0.28, 0.76), (0.40, 0.64)],
    ]


_SHAPE_TEMPLATES: Dict[str, Callable[[], List[Stroke]]] = {
    "house": _house_strokes,
    "home": _house_strokes,
    "cottage": _house_strokes,
    "star": _star_strokes,
    "heart": _heart_strokes,
    "love": _heart_strokes,
    "smiley": _smiley_strokes,
    "smile": _smiley_strokes,
    "face": _smiley_strokes,
    "tree": _tree_strokes,
    "car": _car_strokes,
    "flower": _flower_strokes,
    "sun": _sun_strokes,
    "cube": _cube_strokes,
    "circle": lambda: [_circle_points(0.50, 0.50, 0.32, segments=36)],
    "square": lambda: [[(0.24, 0.24), (0.76, 0.24), (0.76, 0.76), (0.24, 0.76), (0.24, 0.24)]],
    "box": lambda: [[(0.24, 0.24), (0.76, 0.24), (0.76, 0.76), (0.24, 0.76), (0.24, 0.24)]],
    "rectangle": lambda: [[(0.18, 0.30), (0.82, 0.30), (0.82, 0.70), (0.18, 0.70), (0.18, 0.30)]],
    "triangle": lambda: [[(0.50, 0.20), (0.80, 0.78), (0.20, 0.78), (0.50, 0.20)]],
}

_GENERIC_TEXT_PLACEHOLDERS = {
    "",
    "anything",
    "something",
    "any thing",
    "some thing",
    "there anything",
    "some text",
    "random",
    "random text",
    "a note",
    "note",
    "notes",
    "text",
}


class WindowsGUIAutomation:
    """Fast native Windows GUI controller for Notepad typing & Paint drawing."""

    def __init__(self) -> None:
        self.launcher = get_app_launcher()

    @staticmethod
    def _is_simulated_mode(force_gui: bool = False) -> bool:
        if force_gui:
            return False
        if not _WIN32_AVAILABLE:
            return True
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return True
        return False

    # ── Window & Input Primitives ─────────────────────────────────────────────

    @staticmethod
    def _attach_desktop() -> None:
        """Attach the current worker thread to WinSta0\\Default so Win32 APIs see user windows."""
        if not _WIN32_AVAILABLE:
            return
        try:
            from backend.core.device.app_launcher import get_window_manager
            get_window_manager().ensure_desktop()
        except Exception:
            pass

    def _find_best_window_hwnd(self, app_name: str, candidate_hwnd: Optional[int]) -> Optional[int]:
        """Return a verified valid, visible top-level HWND for the target app."""
        if not _WIN32_AVAILABLE:
            return candidate_hwnd
        self._attach_desktop()

        app_l = (app_name or "").lower().strip()
        target_classes = ()
        title_tokens = ()
        if "notepad" in app_l:
            target_classes = ("notepad",)
            title_tokens = ("notepad",)
        elif "paint" in app_l:
            target_classes = ("mspaintapp",)
            title_tokens = ("paint",)

        # First trust candidate if valid, visible, and matching expected class
        if candidate_hwnd and win32gui.IsWindow(candidate_hwnd) and win32gui.IsWindowVisible(candidate_hwnd):
            cls_l = win32gui.GetClassName(candidate_hwnd).lower()
            if not target_classes or any(tc in cls_l for tc in target_classes):
                return candidate_hwnd

        # Enumerate live top-level windows to catch UWP asynchronous spawns
        matches: List[Tuple[int, int]] = []

        def _enum_cb(hwnd: int, _lparam: Any) -> bool:
            if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
                return True
            cls_l = win32gui.GetClassName(hwnd).lower()
            title_l = win32gui.GetWindowText(hwnd).lower()
            rect = win32gui.GetWindowRect(hwnd)
            w = max(0, rect[2] - rect[0])
            h = max(0, rect[3] - rect[1])
            if w < 120 or h < 120:
                return True

            class_hit = any(tc in cls_l for tc in target_classes) if target_classes else False
            title_hit = any(tt in title_l for tt in title_tokens) if title_tokens else (app_l in title_l)
            if class_hit or title_hit:
                score = (10 if class_hit else 0) + (5 if "untitled" in title_l else 0)
                matches.append((score, hwnd))
            return True

        win32gui.EnumWindows(_enum_cb, None)
        if matches:
            matches.sort(key=lambda x: x[0], reverse=True)
            return matches[0][1]

        if candidate_hwnd and win32gui.IsWindow(candidate_hwnd):
            return candidate_hwnd
        return None

    def _focus_hwnd(self, hwnd: int) -> bool:
        """Reliably bring hwnd to the foreground without leaving Alt menu keytips active."""
        if not _WIN32_AVAILABLE or not hwnd:
            return False
        self._attach_desktop()
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        for attempt in range(4):
            try:
                if not win32gui.IsWindow(hwnd):
                    return False
                if win32gui.IsIconic(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                else:
                    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

                try:
                    user32.AllowSetForegroundWindow(-1)
                except Exception:
                    pass

                if int(win32gui.GetForegroundWindow() or 0) == int(hwnd):
                    return True

                if hasattr(user32, "SwitchToThisWindow"):
                    user32.SwitchToThisWindow(int(hwnd), True)
                    time.sleep(0.06)
                    if int(win32gui.GetForegroundWindow() or 0) == int(hwnd):
                        return True

                fg = int(win32gui.GetForegroundWindow() or 0)
                fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
                cur_tid = kernel32.GetCurrentThreadId()
                attached = False
                if fg_tid and cur_tid and fg_tid != cur_tid:
                    attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
                try:
                    win32gui.BringWindowToTop(hwnd)
                    win32gui.SetForegroundWindow(hwnd)
                except Exception:
                    pass
                finally:
                    if attached:
                        user32.AttachThreadInput(cur_tid, fg_tid, False)
            except Exception:
                pass
            time.sleep(0.08 + attempt * 0.04)
            if int(win32gui.GetForegroundWindow() or 0) == int(hwnd):
                return True
        return int(win32gui.GetForegroundWindow() or 0) == int(hwnd)

    def _ensure_foreground_window(
        self,
        app_name: str,
        user_id: str = "usr_local",
        maximize: bool = False,
    ) -> Tuple[Optional[int], str, Optional[str]]:
        """Launch or focus app_name cleanly (handling Win11 tabbed Notepad/Paint) and return (hwnd, title, error)."""
        self._attach_desktop()
        app_l = (app_name or "").lower().strip()
        direct_exe = None
        if "notepad" in app_l:
            direct_exe = "notepad.exe"
        elif "paint" in app_l:
            direct_exe = "mspaint.exe"

        hwnd: Optional[int] = None
        err_msg: Optional[str] = None

        if direct_exe:
            try:
                def _list_target_hwnds() -> List[Tuple[int, str]]:
                    found: List[Tuple[int, str]] = []
                    def _cb(h: int, _lp: Any) -> bool:
                        if win32gui.IsWindow(h) and win32gui.IsWindowVisible(h):
                            c = win32gui.GetClassName(h).lower()
                            r = win32gui.GetWindowRect(h)
                            if (r[2] - r[0]) >= 120 and (r[3] - r[1]) >= 120:
                                if ("notepad" in app_l and "notepad" in c) or ("paint" in app_l and "mspaintapp" in c):
                                    found.append((int(h), win32gui.GetWindowText(h) or ""))
                        return True
                    win32gui.EnumWindows(_cb, None)
                    return found

                existing = _list_target_hwnds()
                # Fast-reuse existing Notepad/Paint window (Win11 Notepad/Paint are single-instance tabbed!)
                # instead of spawning + stalling 4.5s waiting for a second HWND that never appears.
                if existing:
                    # Prefer an already-clean Untitled window if available
                    untitled = [h for h, t in existing if "untitled" in t.lower()]
                    hwnd = untitled[0] if untitled else existing[0][0]
                else:
                    si = subprocess.STARTUPINFO()
                    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    si.wShowWindow = win32con.SW_SHOW
                    si.lpDesktop = r"WinSta0\Default"
                    subprocess.Popen([direct_exe], startupinfo=si, shell=False)
                    deadline = time.time() + 2.4
                    while time.time() < deadline:
                        cands = _list_target_hwnds()
                        if cands:
                            hwnd = cands[0][0]
                            break
                        time.sleep(0.06)
            except Exception as exc:
                logger.debug(f"Direct spawn/focus failed for '{direct_exe}': {exc}; falling back to AppLauncher.")

        # Fallback to full AppLauncher discovery for all other apps or if direct spawn didn't resolve
        if not hwnd or not win32gui.IsWindow(hwnd):
            res = self.launcher.launch(app_name, user_id=user_id)
            hwnd = self._find_best_window_hwnd(app_name, res.hwnd)
            deadline = time.time() + 3.0
            while not hwnd and time.time() < deadline:
                time.sleep(0.1)
                hwnd = self._find_best_window_hwnd(app_name, res.hwnd)
            if not hwnd or not win32gui.IsWindow(hwnd):
                err_msg = res.error or res.message or f"Could not obtain an active window for '{app_name}'."
                return None, "", err_msg

        if maximize:
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            except Exception:
                pass

        self._focus_hwnd(hwnd)
        time.sleep(0.15)

        title = ""
        try:
            title = win32gui.GetWindowText(hwnd)
        except Exception:
            pass
        return hwnd, title, None

    @staticmethod
    def _set_clipboard_text(text: str) -> bool:
        if not _WIN32_AVAILABLE:
            return False
        for _ in range(4):
            try:
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                finally:
                    win32clipboard.CloseClipboard()
                return True
            except Exception:
                time.sleep(0.025)
        return False

    @staticmethod
    def _get_clipboard_text() -> str:
        if _WIN32_AVAILABLE:
            for _ in range(4):
                try:
                    win32clipboard.OpenClipboard()
                    try:
                        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                            val = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                            return str(val or "")
                        return ""
                    finally:
                        win32clipboard.CloseClipboard()
                except Exception:
                    time.sleep(0.025)
        return ""

    @staticmethod
    def _send_win_combo(vk_key: int) -> None:
        win32api.keybd_event(win32con.VK_LWIN, 0, 0, 0)
        time.sleep(0.02)
        win32api.keybd_event(vk_key, 0, 0, 0)
        time.sleep(0.02)
        win32api.keybd_event(vk_key, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)
        win32api.keybd_event(win32con.VK_LWIN, 0, win32con.KEYEVENTF_KEYUP, 0)

    @staticmethod
    def _ensure_dpi_aware() -> None:
        """Align Win32 coordinates with Per-Monitor DPI-Aware Win11 Notepad/Paint."""
        if not _WIN32_AVAILABLE:
            return
        try:
            user32 = ctypes.windll.user32
            if hasattr(user32, "SetProcessDpiAwarenessContext"):
                # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
                if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                    return
        except Exception:
            pass
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    @staticmethod
    def _build_win32_input_types():
        """Define ABI-exact 64-bit/32-bit Win32 SendInput structures (sizeof(INPUT) == 40 on x64)."""
        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", ctypes.c_long),
                ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", ctypes.c_ushort),
                ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [
                ("uMsg", ctypes.c_ulong),
                ("wParamL", ctypes.c_ushort),
                ("wParamH", ctypes.c_ushort),
            ]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]

        return INPUT, _INPUTUNION, MOUSEINPUT, KEYBDINPUT

    @classmethod
    def _send_ctrl_combo(cls, vk_key: int) -> None:
        """Send Ctrl+<key> cleanly via SendInput with scan codes and distinct modifier timing for XAML apps."""
        if not _WIN32_AVAILABLE:
            return
        user32 = ctypes.windll.user32
        INPUT, _INPUTUNION, _, KEYBDINPUT = cls._build_win32_input_types()
        KEYEVENTF_KEYUP = 0x0002
        ctrl_scan = user32.MapVirtualKeyW(win32con.VK_CONTROL, 0)
        key_scan = user32.MapVirtualKeyW(int(vk_key), 0)

        def _send_one(vk: int, scan: int, flags: int) -> None:
            inp = INPUT(type=1, union=_INPUTUNION(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

        _send_one(win32con.VK_CONTROL, ctrl_scan, 0)
        time.sleep(0.025)
        _send_one(int(vk_key), key_scan, 0)
        time.sleep(0.020)
        _send_one(int(vk_key), key_scan, KEYEVENTF_KEYUP)
        time.sleep(0.020)
        _send_one(win32con.VK_CONTROL, ctrl_scan, KEYEVENTF_KEYUP)

    @classmethod
    def _send_unicode_text_fallback(cls, text: str) -> int:
        """Direct Win32 SendInput Unicode typing (fixed 40-byte x64 INPUT struct)."""
        if not _WIN32_AVAILABLE or not text:
            return 0
        user32 = ctypes.windll.user32
        INPUT, _INPUTUNION, _, KEYBDINPUT = cls._build_win32_input_types()
        KEYEVENTF_UNICODE = 0x0004
        KEYEVENTF_KEYUP = 0x0002
        ret_scan = user32.MapVirtualKeyW(win32con.VK_RETURN, 0)

        # Ensure no stale Ctrl/Alt state corrupts typed Unicode characters
        for mod_vk in (win32con.VK_CONTROL, win32con.VK_MENU):
            if win32api.GetAsyncKeyState(mod_vk) & 0x8000:
                win32api.keybd_event(mod_vk, 0, win32con.KEYEVENTF_KEYUP, 0)

        inputs: List[Any] = []
        clean_text = text.replace("\r\n", "\n")
        for ch in clean_text:
            if ch == "\n":
                inputs.append(INPUT(type=1, union=_INPUTUNION(ki=KEYBDINPUT(win32con.VK_RETURN, ret_scan, 0, 0, 0))))
                inputs.append(INPUT(type=1, union=_INPUTUNION(ki=KEYBDINPUT(win32con.VK_RETURN, ret_scan, KEYEVENTF_KEYUP, 0, 0))))
            else:
                code = ord(ch)
                inputs.append(INPUT(type=1, union=_INPUTUNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0))))
                inputs.append(INPUT(type=1, union=_INPUTUNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0))))

        if not inputs:
            return 0

        # Send in moderate batches with tiny yield so Win11 XAML editors ingest cleanly without dropping keys
        sent_total = 0
        batch_size = 40
        for i in range(0, len(inputs), batch_size):
            chunk = inputs[i : i + batch_size]
            arr = (INPUT * len(chunk))(*chunk)
            sent_total += int(user32.SendInput(len(chunk), arr, ctypes.sizeof(INPUT)) or 0)
            time.sleep(0.012)
        return sent_total

    @staticmethod
    def _find_notepad_editor(hwnd: int) -> Tuple[Optional[int], Tuple[int, int]]:
        """Locate the active largest visible text editor HWND & center point inside Win11 Notepad."""
        editor_items: List[Tuple[int, int, Tuple[int, int, int, int]]] = []

        def _child_cb(chwnd: int, _lp: Any) -> bool:
            if win32gui.IsWindow(chwnd) and win32gui.IsWindowVisible(chwnd):
                cls = win32gui.GetClassName(chwnd)
                if cls in ("RichEditD2DPT", "Edit", "NotepadTextBox"):
                    r = win32gui.GetWindowRect(chwnd)
                    w = r[2] - r[0]
                    h = r[3] - r[1]
                    if w > 40 and h > 40:
                        editor_items.append((w * h, int(chwnd), r))
            return True

        try:
            win32gui.EnumChildWindows(hwnd, _child_cb, None)
        except Exception:
            pass

        if editor_items:
            editor_items.sort(key=lambda item: item[0], reverse=True)
            _, chwnd, r = editor_items[0]
            return chwnd, ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)

        cl, ct, cr, cb = win32gui.GetClientRect(hwnd)
        ox, oy = win32gui.ClientToScreen(hwnd, (0, 0))
        return None, (ox + (cr - cl) // 2, oy + (cb - ct) // 2)

    @classmethod
    def _find_notepad_editor_point(cls, hwnd: int) -> Tuple[int, int]:
        _, pt = cls._find_notepad_editor(hwnd)
        return pt

    @staticmethod
    def _find_paint_canvas_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        """Locate the actual Win11 Paint canvas child rect if exposed via EnumChildWindows."""
        candidates: List[Tuple[int, Tuple[int, int, int, int]]] = []

        def _child_cb(chwnd: int, _lp: Any) -> bool:
            if win32gui.IsWindow(chwnd) and win32gui.IsWindowVisible(chwnd):
                cls = (win32gui.GetClassName(chwnd) or "").lower()
                r = win32gui.GetWindowRect(chwnd)
                w = max(0, r[2] - r[0])
                h = max(0, r[3] - r[1])
                if w >= 220 and h >= 180:
                    if any(tok in cls for tok in ("mspaintview", "afxframeorview", "canvas")):
                        candidates.append((w * h, r))
            return True

        try:
            win32gui.EnumChildWindows(hwnd, _child_cb, None)
        except Exception:
            pass

        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            return candidates[0][1]
        return None

    @staticmethod
    def _click_at(x: int, y: int) -> None:
        win32api.SetCursorPos((int(x), int(y)))
        time.sleep(0.015)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.015)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)

    # ── AI Content Generators ─────────────────────────────────────────────────

    @staticmethod
    def _extract_creative_topic(raw_text: str) -> Optional[str]:
        """Return an AI generation topic when user asks for generic or creative content (e.g. 'a poem', '1000 word essay on nature')."""
        s = (raw_text or "").strip()
        if not s or s.lower() in _GENERIC_TEXT_PLACEHOLDERS:
            return "an inspiring, concise productivity note"

        m_creative = re.match(
            r"^(?:me\s+)?(?:(?:a|an|the|some|one)\s+)?(?:[a-z0-9-]+\s+){0,5}"
            r"(poem|poetry|haiku|story|essay|article|report|notes?|paragraph|letter|email|application|joke|quote|quotes|shayari|speech|script|code|summary|bio|caption|list|message|riddle)"
            r"(?:\s+(?:about|on|for|to|of|regarding|in)\s+(.+))?$",
            s,
            re.IGNORECASE,
        )
        if m_creative:
            return s
        return None

    @staticmethod
    def _generate_text_with_ai(topic: str, user_id: str = "usr_local") -> str:
        """Generate natural requested text via the active cloud/local AI API (no canned fallback when AI is active)."""
        topic_clean = (topic or "").strip()
        topic_l = topic_clean.lower()
        word_match = re.search(r"\b(\d{2,4})\s*[-]?\s*words?\b", topic_l)
        requested_words = int(word_match.group(1)) if word_match else 0

        if "poem" in topic_l or "poetry" in topic_l or "haiku" in topic_l:
            offline_fallback = (
                "Silent circuits wake at dawn,\n"
                "Thoughts like sparks across the screen,\n"
                "Turning simple words you speak\n"
                "Into calm and bright routine."
            )
        else:
            offline_fallback = (
                f"{topic_clean or 'FUSION AI Note'}\n"
                "Offline heuristic mode is active (no external AI key configured)."
            )

        if os.environ.get("PYTEST_CURRENT_TEST"):
            return offline_fallback

        try:
            from backend.core.llm.gateway import UnifiedModelGateway

            if requested_words >= 150:
                length_guidance = (
                    f"Write roughly {min(requested_words, 1500)} words with clear structured paragraphs "
                    "and natural headings where appropriate."
                )
            elif "poem" in topic_l or "poetry" in topic_l or "haiku" in topic_l:
                length_guidance = "Write an original, vivid poem of 6 to 12 rhythmic lines."
            else:
                length_guidance = "Write rich, well-structured plain text matching the request directly."

            prompt = (
                f"Write the following requested content cleanly so it is ready to paste directly into Notepad:\n"
                f"Request: {topic_clean or 'a helpful creative note'}\n"
                f"Guidance: {length_guidance}\n"
                "Return ONLY the plain text content itself (no markdown ``` fences, no assistant meta-commentary)."
            )
            generated, _provider_used, _err = UnifiedModelGateway().generate_ai_content(
                prompt=prompt,
                system_instruction="You write crisp, original plain-text content directly ready to paste into Notepad.",
                user_id=user_id,
                max_tokens=4096,
                temperature=0.7,
                timeout=45.0,
            )
            if generated:
                return generated
        except Exception as e:
            logger.debug(f"AI note generation fallback: {e}")
        return offline_fallback

    @staticmethod
    def _strip_json_comments(raw: str) -> str:
        """Remove JS/C-style comments and trailing commas from LLM JSON output."""
        no_block = re.sub(r"/\*.*?\*/", "", raw, flags=re.DOTALL)
        lines = []
        for ln in no_block.splitlines():
            # Strip // comments outside quoted strings safely (coordinates JSON has no URLs)
            lines.append(re.sub(r"//.*$", "", ln))
        cleaned = "\n".join(lines)
        return re.sub(r",\s*([}\]])", r"\1", cleaned)

    @staticmethod
    def _resolve_paint_strokes(
        shape_or_prompt: str,
        user_id: str = "usr_local",
        force_ai: bool = False,
    ) -> Tuple[str, List[Stroke]]:
        """Resolve normalized [0..1] polyline strokes for a requested drawing (AI-first when online)."""
        raw = (shape_or_prompt or "house").strip()
        norm = re.sub(r"^(?:a|an|the|my|some)\s+", "", raw.lower()).strip()

        def _parse_strokes_json(text: str) -> List[Stroke]:
            cleaned = WindowsGUIAutomation._strip_json_comments(text)
            m = re.search(r"\[.*\]", cleaned, re.DOTALL)
            if not m:
                return []
            parsed = json.loads(m.group(0))
            out: List[Stroke] = []
            for stroke in parsed:
                if isinstance(stroke, list) and len(stroke) >= 2:
                    pts: Stroke = []
                    for pt in stroke:
                        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                            fx = max(0.08, min(0.92, float(pt[0])))
                            fy = max(0.08, min(0.92, float(pt[1])))
                            pts.append((fx, fy))
                    if len(pts) >= 2:
                        out.append(pts)
            return out

        # Always generate via AI API first in live mode (never override custom user requests with a canned template)
        if force_ai or not os.environ.get("PYTEST_CURRENT_TEST"):
            try:
                from backend.core.llm.gateway import UnifiedModelGateway

                prompt = (
                    f"Design a clean, clearly recognizable line drawing of '{raw}' for MS Paint as a JSON array of polyline strokes.\n"
                    "Rules:\n"
                    "1. Coordinates [x, y] MUST be normalized floats strictly between 0.12 and 0.88 (x right, y down).\n"
                    "2. Use 5 to 20 strokes so parts are distinct and recognizable (for example, a flower has stem, leaves, center circle, and petals; a mountain has peaks, snow caps, sun).\n"
                    "3. Approximate circles/curves smoothly with 8-14 points around the perimeter, repeating the first point to close loops.\n"
                    "4. Return ONLY valid JSON with NO comments or extra text: [[[x1,y1],[x2,y2],...], ...]"
                )
                text, provider_used, ai_err = UnifiedModelGateway().generate_ai_content(
                    prompt=prompt,
                    system_instruction="Return ONLY valid raw JSON array of [x, y] polyline strokes with no comments.",
                    user_id=user_id,
                    max_tokens=4096,
                    temperature=0.25,
                    timeout=35.0,
                )
                if text:
                    strokes = _parse_strokes_json(text)
                    if strokes:
                        return f"{norm or raw} (AI: {provider_used})", strokes
                if ai_err:
                    logger.info(f"AI Paint vector generation note for '{raw}': {ai_err}")
            except Exception as e:
                logger.debug(f"AI vector stroke generation fallback for '{raw}': {e}")

        # Exact-match geometric template fallback ONLY when the requested shape itself matches
        # (e.g. offline mode or pytest), NEVER substituting a house for an unrelated object!
        if norm in _SHAPE_TEMPLATES:
            return norm, _SHAPE_TEMPLATES[norm]()
        for key, fn in _SHAPE_TEMPLATES.items():
            if re.search(rf"\b{re.escape(key)}\b", norm):
                return key, fn()

        return f"{norm or raw} (unavailable)", []

    # ── Public High-Level Actions ─────────────────────────────────────────────

    def type_in_app(
        self,
        app_name: str = "Notepad",
        text: str = "",
        generate_topic: str = "",
        user_id: str = "usr_local",
        force_gui: bool = False,
    ) -> Dict[str, Any]:
        """Open/focus a desktop editor (e.g. Notepad) and insert text at maximum speed."""
        t0 = time.perf_counter()
        target_app = (app_name or "Notepad").strip()

        raw_text = (text or "").strip()
        creative_topic = generate_topic.strip() or self._extract_creative_topic(raw_text)
        if creative_topic:
            final_text = self._generate_text_with_ai(creative_topic, user_id=user_id)
        else:
            final_text = text

        if self._is_simulated_mode(force_gui=force_gui):
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "simulated": True,
                "action": "type_in_app",
                "app_name": target_app,
                "hwnd": 99901,
                "window_title": f"Untitled - {target_app}",
                "text": final_text,
                "chars_typed": len(final_text),
                "elapsed_ms": elapsed,
                "message": f"Opened {target_app} and wrote {len(final_text)} characters.",
            }

        hwnd, title, err = self._ensure_foreground_window(target_app, user_id=user_id, maximize=False)
        self._ensure_dpi_aware()
        if err or not hwnd:
            return {
                "success": False,
                "action": "type_in_app",
                "app_name": target_app,
                "error": err or f"Failed to focus {target_app}",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        is_fg = self._focus_hwnd(hwnd)

        # Wait briefly for Win11 XAML Notepad editor child HWND to materialize
        editor_hwnd: Optional[int] = None
        ex, ey = self._find_notepad_editor_point(hwnd)
        ed_deadline = time.time() + 2.2
        while time.time() < ed_deadline:
            editor_hwnd, (ex, ey) = self._find_notepad_editor(hwnd)
            if editor_hwnd:
                break
            time.sleep(0.06)

        before_len = 0
        if editor_hwnd and win32gui.IsWindow(editor_hwnd):
            try:
                before_len = int(win32gui.SendMessage(editor_hwnd, win32con.WM_GETTEXTLENGTH, 0, 0) or 0)
            except Exception:
                before_len = 0

        # Protect open, restored, or already-modified tabs by opening a fresh tab cleanly
        if "notepad" in target_app.lower() and (
            before_len > 0 or (title and ("untitled" not in title.lower() or title.lstrip().startswith("*")))
        ):
            if self._focus_hwnd(hwnd):
                time.sleep(0.10)
                self._send_ctrl_combo(ord("N"))
                time.sleep(0.35)
                editor_hwnd, (ex, ey) = self._find_notepad_editor(hwnd)
                try:
                    title = win32gui.GetWindowText(hwnd)
                except Exception:
                    pass
                before_len = 0
                if editor_hwnd and win32gui.IsWindow(editor_hwnd):
                    try:
                        before_len = int(win32gui.SendMessage(editor_hwnd, win32con.WM_GETTEXTLENGTH, 0, 0) or 0)
                    except Exception:
                        before_len = 0

        is_fg = self._focus_hwnd(hwnd)
        if not is_fg:
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": False,
                "action": "type_in_app",
                "app_name": target_app,
                "hwnd": hwnd,
                "foreground_confirmed": False,
                "error": f"Could not bring '{target_app}' to the foreground (desktop may be locked or focus blocked).",
                "elapsed_ms": elapsed,
            }

        # Focus actual editor control inside foreground Notepad and let Win11 XAML focus settle
        self._click_at(ex, ey)
        time.sleep(0.16)

        clip_text = (final_text or "").replace("\r\n", "\n").replace("\n", "\r\n")
        expected_non_ws = len(re.sub(r"\s+", "", final_text or ""))
        newline_count = (final_text or "").count("\n")
        min_delta = min(len(final_text or ""), max(1, (expected_non_ws // 2) + newline_count))

        method_used = "clipboard_paste"
        pasted = self._set_clipboard_text(clip_text)
        if pasted and (self._get_clipboard_text() == clip_text or not clip_text):
            time.sleep(0.05)
            self._send_ctrl_combo(ord("V"))
            time.sleep(0.18)
        else:
            method_used = "unicode_sendinput"
            self._send_unicode_text_fallback(final_text)
            time.sleep(0.12)

        # Verify actual non-whitespace text landed inside Notepad buffer (newlines alone never pass).
        # Note: Windows 11 XAML Notepad (RichEditD2DPT) returns 0 for WM_GETTEXTLENGTH even after
        # Ctrl+V succeeds; fall back to a sentinel clipboard readback before declaring failure or retrying.
        def _buffer_updated() -> Tuple[bool, int, str]:
            cur_len = before_len
            if editor_hwnd and win32gui.IsWindow(editor_hwnd):
                try:
                    cur_len = int(win32gui.SendMessage(editor_hwnd, win32con.WM_GETTEXTLENGTH, 0, 0) or 0)
                except Exception:
                    pass
            cur_title = title
            try:
                cur_title = win32gui.GetWindowText(hwnd)
            except Exception:
                pass
            if expected_non_ws > 0:
                changed = (cur_len - before_len) >= min_delta
                if not changed and editor_hwnd and win32gui.IsWindow(editor_hwnd):
                    sentinel = "__FUSION_READ_PROBE__"
                    try:
                        if self._set_clipboard_text(sentinel):
                            time.sleep(0.03)
                            self._send_ctrl_combo(ord("A"))
                            time.sleep(0.04)
                            self._send_ctrl_combo(ord("C"))
                            time.sleep(0.06)
                            try:
                                ctypes.windll.user32.keybd_event(win32con.VK_END, 0, 0, 0)
                                ctypes.windll.user32.keybd_event(win32con.VK_END, 0, win32con.KEYEVENTF_KEYUP, 0)
                            except Exception:
                                pass
                            probe_txt = self._get_clipboard_text() or ""
                            if probe_txt != sentinel:
                                probe_non_ws = len(re.sub(r"\s+", "", probe_txt))
                                if probe_non_ws >= min_delta:
                                    cur_len = max(cur_len, len(probe_txt))
                                    changed = True
                    except Exception:
                        pass
                    finally:
                        self._set_clipboard_text(clip_text)
            else:
                changed = (cur_len > before_len) or (bool(cur_title) and cur_title != title and cur_title.lstrip().startswith("*"))
            return changed, cur_len, cur_title

        ok_typed, after_len, title = _buffer_updated()
        if not ok_typed and final_text:
            # Retry direct WM_PASTE after re-clicking editor surface
            self._click_at(ex, ey)
            time.sleep(0.08)
            if editor_hwnd and win32gui.IsWindow(editor_hwnd):
                try:
                    ctypes.windll.user32.SendMessageW(int(editor_hwnd), win32con.WM_PASTE, 0, 0)
                    time.sleep(0.14)
                    ok_typed, after_len, title = _buffer_updated()
                    if ok_typed:
                        method_used = "wm_paste"
                except Exception:
                    pass

        if not ok_typed and final_text:
            # Fixed 40-byte SendInput Unicode fallback (types remaining or full text reliably)
            self._click_at(ex, ey)
            time.sleep(0.10)
            self._send_unicode_text_fallback(final_text)
            time.sleep(0.14)
            ok_typed, after_len, title = _buffer_updated()
            if ok_typed:
                method_used = "unicode_sendinput"

        elapsed = int((time.perf_counter() - t0) * 1000)
        if not ok_typed and editor_hwnd and final_text:
            return {
                "success": False,
                "action": "type_in_app",
                "app_name": target_app,
                "hwnd": hwnd,
                "window_title": title,
                "foreground_confirmed": is_fg,
                "verified_buffer_chars": after_len,
                "error": f"Notepad opened but text buffer did not receive full content (before={before_len}, after={after_len}, expected>={before_len + min_delta}).",
                "elapsed_ms": elapsed,
            }

        return {
            "success": True,
            "action": "type_in_app",
            "app_name": target_app,
            "hwnd": hwnd,
            "window_title": title,
            "foreground_confirmed": is_fg,
            "verified_buffer_chars": after_len,
            "text": final_text,
            "chars_typed": len(final_text),
            "method": method_used,
            "elapsed_ms": elapsed,
            "message": f"Opened {target_app} and wrote {len(final_text)} characters in {elapsed}ms.",
        }

    def draw_in_paint(
        self,
        shape: str = "house",
        user_id: str = "usr_local",
        force_gui: bool = False,
    ) -> Dict[str, Any]:
        """Open/focus MS Paint and draw the requested shape cleanly via fast smooth strokes."""
        t0 = time.perf_counter()
        resolved_shape, strokes = self._resolve_paint_strokes(shape, user_id=user_id)
        if not strokes:
            return {
                "success": False,
                "action": "draw_in_paint",
                "app_name": "Paint",
                "shape": resolved_shape,
                "error": f"Could not generate AI drawing strokes for '{shape}'. Verify an AI API key is active in Settings.",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        if self._is_simulated_mode(force_gui=force_gui):
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "simulated": True,
                "action": "draw_in_paint",
                "app_name": "Paint",
                "shape": resolved_shape,
                "hwnd": 99902,
                "window_title": "Untitled - Paint",
                "strokes_drawn": len(strokes),
                "total_points": sum(len(s) for s in strokes),
                "elapsed_ms": elapsed,
                "message": f"Opened Paint and drew '{resolved_shape}' ({len(strokes)} strokes).",
            }

        self._ensure_dpi_aware()
        hwnd, title, err = self._ensure_foreground_window("Paint", user_id=user_id, maximize=True)
        if err or not hwnd:
            return {
                "success": False,
                "action": "draw_in_paint",
                "app_name": "Paint",
                "shape": resolved_shape,
                "error": err or "Failed to focus MS Paint",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        # Wait up to 2.2s for Win11 Paint's XAML canvas view to finish initializing
        canvas_rect = None
        canvas_deadline = time.time() + 2.2
        while time.time() < canvas_deadline:
            canvas_rect = self._find_paint_canvas_rect(hwnd)
            if canvas_rect:
                break
            time.sleep(0.08)
        time.sleep(0.28)

        is_fg = self._focus_hwnd(hwnd)
        if not is_fg:
            return {
                "success": False,
                "action": "draw_in_paint",
                "app_name": "Paint",
                "shape": resolved_shape,
                "hwnd": hwnd,
                "foreground_confirmed": False,
                "error": "Could not bring MS Paint to the foreground to draw (desktop may be locked or focus blocked).",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        # Re-read canvas rect cleanly after Paint finishes maximizing/settling
        canvas_rect = self._find_paint_canvas_rect(hwnd) or canvas_rect

        if canvas_rect:
            rl, rt, rr, rb = canvas_rect
            rw = max(200, rr - rl)
            rh = max(180, rb - rt)
            box_left = rl + int(rw * 0.16)
            box_right = rr - int(rw * 0.16)
            box_top = rt + int(rh * 0.10)
            box_bottom = rb - int(rh * 0.10)
        else:
            cl, ct, cr, cb = win32gui.GetClientRect(hwnd)
            cw = max(200, cr - cl)
            ch = max(200, cb - ct)
            ox, oy = win32gui.ClientToScreen(hwnd, (0, 0))
            # Safe centered canvas box well below Win11 Paint's ribbon and above its status bar
            box_left = ox + int(cw * 0.22)
            box_right = ox + int(cw * 0.78)
            box_top = oy + max(230, int(ch * 0.30))
            box_bottom = oy + ch - max(80, int(ch * 0.11))

        box_w = max(160, box_right - box_left)
        box_h = max(160, box_bottom - box_top)
        side = min(box_w, box_h)
        start_x = box_left + (box_w - side) // 2
        start_y = box_top + (box_h - side) // 2

        user32 = ctypes.windll.user32
        INPUT, _INPUTUNION, MOUSEINPUT, _ = self._build_win32_input_types()
        vx = int(user32.GetSystemMetrics(76) or 0)
        vy = int(user32.GetSystemMetrics(77) or 0)
        vw = max(1, int(user32.GetSystemMetrics(78) or user32.GetSystemMetrics(0) or 1920))
        vh = max(1, int(user32.GetSystemMetrics(79) or user32.GetSystemMetrics(1) or 1080))
        MOUSEEVENTF_MOVE = 0x0001
        MOUSEEVENTF_LEFTDOWN = 0x0002
        MOUSEEVENTF_LEFTUP = 0x0004
        MOUSEEVENTF_VIRTUALDESK = 0x4000
        MOUSEEVENTF_ABSOLUTE = 0x8000

        def _abs_mouse(px: int, py: int, flags: int) -> None:
            ax = max(0, min(65535, int(((px - vx) * 65535) / max(1, vw - 1))))
            ay = max(0, min(65535, int(((py - vy) * 65535) / max(1, vh - 1))))
            inp = INPUT(type=0, union=_INPUTUNION(mi=MOUSEINPUT(ax, ay, 0, flags | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, 0, 0)))
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

        winmm = None
        try:
            winmm = ctypes.windll.winmm
            winmm.timeBeginPeriod(1)
        except Exception:
            winmm = None

        drawn = 0
        aborted = False

        try:
            for stroke in strokes:
                if win32api.GetAsyncKeyState(win32con.VK_ESCAPE) & 0x8000:
                    aborted = True
                    break
                if len(stroke) < 2:
                    continue

                # Draw every edge as a distinct 2-point drag so BOTH Brush/Pencil and Line tools
                # render razor-sharp corners and never collapse closed polygons into a single dot.
                for idx in range(len(stroke) - 1):
                    if win32api.GetAsyncKeyState(win32con.VK_ESCAPE) & 0x8000:
                        aborted = True
                        break
                    p0x = start_x + int(stroke[idx][0] * side)
                    p0y = start_y + int(stroke[idx][1] * side)
                    tx = start_x + int(stroke[idx + 1][0] * side)
                    ty = start_y + int(stroke[idx + 1][1] * side)
                    if p0x == tx and p0y == ty:
                        continue

                    _abs_mouse(p0x, p0y, MOUSEEVENTF_MOVE)
                    time.sleep(0.012)
                    _abs_mouse(p0x, p0y, MOUSEEVENTF_LEFTDOWN)
                    time.sleep(0.014)

                    dist = math.hypot(tx - p0x, ty - p0y)
                    steps = max(6, min(60, int(dist / 6)))
                    for s in range(1, steps + 1):
                        ix = int(p0x + (tx - p0x) * (s / steps))
                        iy = int(p0y + (ty - p0y) * (s / steps))
                        _abs_mouse(ix, iy, MOUSEEVENTF_MOVE)
                        time.sleep(0.0015)

                    time.sleep(0.012)
                    _abs_mouse(tx, ty, MOUSEEVENTF_LEFTUP)
                    time.sleep(0.012)

                if aborted:
                    break
                drawn += 1
        finally:
            if winmm is not None:
                try:
                    winmm.timeEndPeriod(1)
                except Exception:
                    pass

        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "success": (drawn > 0 and not aborted),
            "action": "draw_in_paint",
            "app_name": "Paint",
            "shape": resolved_shape,
            "hwnd": hwnd,
            "window_title": title,
            "foreground_confirmed": is_fg,
            "strokes_drawn": drawn,
            "canvas_box": [start_x, start_y, start_x + side, start_y + side],
            "aborted": aborted,
            "elapsed_ms": elapsed,
            "message": (
                f"Aborted Paint drawing after {drawn} strokes."
                if aborted
                else f"Opened Paint and drew '{resolved_shape}' ({drawn} strokes) in {elapsed}ms."
            ),
        }

    # ── Screen Vision & Screenshot Capture ────────────────────────────────────

    @staticmethod
    def _run_winrt_ocr(image_path: str) -> str:
        """Run Windows 11 native WinRT OCR on a saved image file (fast, offline, zero extra deps)."""
        safe_path = str(image_path).replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime\n"
            "$null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]\n"
            "$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]\n"
            "$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]\n"
            "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | "
            "Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
            "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]\n"
            "Function Await($WinRtTask, $ResultType) {\n"
            "  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)\n"
            "  $netTask = $asTask.Invoke($null, @($WinRtTask))\n"
            "  $netTask.Wait(-1) | Out-Null\n"
            "  $netTask.Result\n"
            "}\n"
            f"$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{safe_path}')) ([Windows.Storage.StorageFile])\n"
            "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])\n"
            "$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])\n"
            "$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])\n"
            "$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()\n"
            "if ($null -eq $engine) { exit 0 }\n"
            "$ocr = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])\n"
            "Write-Output $ocr.Text\n"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if proc.returncode == 0:
                return (proc.stdout or "").strip()
        except Exception as e:
            logger.debug(f"WinRT OCR skipped/failed: {e}")
        return ""

    @staticmethod
    def _collect_visible_windows() -> Tuple[str, List[str]]:
        """Collect foreground window title and top visible desktop window titles."""
        if not _WIN32_AVAILABLE:
            return "", []
        WindowsGUIAutomation._attach_desktop()
        fg_title = ""
        try:
            fg = win32gui.GetForegroundWindow()
            if fg and win32gui.IsWindow(fg):
                fg_title = (win32gui.GetWindowText(fg) or "").strip()
        except Exception:
            pass

        titles: List[str] = []

        def _enum_cb(hwnd: int, _lp: Any) -> bool:
            if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd):
                t = (win32gui.GetWindowText(hwnd) or "").strip()
                if t and len(t) > 1:
                    r = win32gui.GetWindowRect(hwnd)
                    if (r[2] - r[0]) >= 120 and (r[3] - r[1]) >= 80:
                        if t not in titles:
                            titles.append(t)
            return True

        try:
            win32gui.EnumWindows(_enum_cb, None)
        except Exception:
            pass
        return fg_title, titles[:10]

    def capture_and_analyze_screen(
        self,
        question: str = "",
        analyze: bool = True,
        user_id: str = "usr_local",
        force_gui: bool = False,
    ) -> Dict[str, Any]:
        """Capture the live Windows screen, run native WinRT OCR + window inspection, and explain via Groq."""
        t0 = time.perf_counter()
        if self._is_simulated_mode(force_gui=force_gui):
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "simulated": True,
                "action": "inspect_screen",
                "width": 1920,
                "height": 1080,
                "active_window": "FUSION-AI HUD",
                "visible_windows": ["FUSION-AI HUD", "Untitled - Notepad"],
                "ocr_chars": 128,
                "screenshot_path": "screenshots/simulated_screen.png",
                "screenshot_data_url": "",
                "summary": "Simulated screen inspection complete (FUSION-AI HUD active at 1920x1080).",
                "elapsed_ms": elapsed,
            }

        try:
            from PIL import Image, ImageGrab
            from backend.core.security.guardrails import STORAGE_MANAGER
        except Exception as e:
            return {
                "success": False,
                "action": "inspect_screen",
                "error": f"Screen capture dependencies unavailable: {e}",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        img = ImageGrab.grab(all_screens=False)
        width, height = img.size

        shots_dir = Path(STORAGE_MANAGER.user_files_dir) / "screenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        fname = f"screen_{int(time.time() * 1000)}.png"
        abs_path = shots_dir / fname
        img.save(abs_path, format="PNG")
        rel_path = f"screenshots/{fname}"

        # Build lightweight JPEG preview thumbnail for instant HUD rendering
        preview = img.copy()
        if width > 720:
            ratio = 720.0 / float(width)
            preview = preview.resize((720, max(1, int(height * ratio))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        preview.convert("RGB").save(buf, format="JPEG", quality=72)
        data_url = f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"

        fg_title, visible_wins = self._collect_visible_windows()
        ocr_text = self._run_winrt_ocr(str(abs_path)) if analyze else ""
        ocr_trimmed = ocr_text[:3500].strip()

        summary = ""
        if analyze:
            try:
                from backend.core.llm.gateway import UnifiedModelGateway
                from backend.core.llm.types import ModelRequest

                gw = UnifiedModelGateway()
                pid, adapter = gw.resolve_adapter(user_id=user_id)
                if pid != "builtin" and adapter.get_capabilities().operational:
                    q_text = (question or "").strip() or "Describe clearly what is currently visible on the user's screen and highlight anything important."
                    vision_prompt = (
                        f"User question: {q_text}\n"
                        f"Screen resolution: {width}x{height}\n"
                        f"Active focused window: {fg_title or 'Unknown'}\n"
                        f"Open visible windows: {', '.join(visible_wins[:8]) or 'None'}\n"
                        f"On-screen OCR text:\n{ocr_trimmed or '(No readable text detected)'}\n\n"
                        "Give a clear, concise, voice-ready 2-4 sentence summary directly answering the user based only on the observed window state and OCR text."
                    )
                    req = ModelRequest(
                        prompt=vision_prompt,
                        system_instruction="You are FUSION's Desktop Screen Vision analyzer. Be accurate, concise, and grounded strictly in the observed windows and OCR text.",
                        user_id=user_id,
                        max_tokens=240,
                        temperature=0.3,
                        allow_fallback=False,
                    )
                    resp = gw.generate(req)
                    if resp and resp.provider != "builtin" and (resp.text or "").strip():
                        summary = resp.text.strip()
            except Exception as e:
                logger.debug(f"Screen Vision LLM summary fallback: {e}")

        if not summary:
            win_str = f"Active window: '{fg_title}'." if fg_title else f"Captured {width}x{height} screen."
            if ocr_trimmed:
                snippet = " ".join(ocr_trimmed.split())[:180]
                summary = f"{win_str} Visible text includes: {snippet}."
            else:
                summary = f"Captured {width}x{height} screenshot ({rel_path}). {win_str}".strip()

        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "success": True,
            "action": "inspect_screen",
            "width": width,
            "height": height,
            "active_window": fg_title,
            "visible_windows": visible_wins,
            "ocr_chars": len(ocr_text),
            "ocr_preview": ocr_trimmed[:400],
            "screenshot_path": rel_path,
            "screenshot_abs_path": str(abs_path),
            "screenshot_data_url": data_url,
            "summary": summary,
            "elapsed_ms": elapsed,
            "message": summary,
        }

    # ── Windows Media & Volume Hardware Controls ──────────────────────────────

    def media_control(
        self,
        command: str,
        steps: int = 5,
        force_gui: bool = False,
    ) -> Dict[str, Any]:
        """Execute instant Windows hardware media/volume key events."""
        t0 = time.perf_counter()
        cmd = (command or "").strip().lower().replace("-", "_").replace(" ", "_")
        step_count = max(1, min(25, int(steps or 5)))

        vk_table: Dict[str, Tuple[int, int, str]] = {
            "volume_up": (0xAF, step_count, f"Turned volume up (+{step_count * 2}%)."),
            "volume_down": (0xAE, step_count, f"Turned volume down (-{step_count * 2}%)."),
            "mute": (0xAD, 1, "Toggled audio mute."),
            "unmute": (0xAD, 1, "Toggled audio mute."),
            "play_pause": (0xB3, 1, "Toggled media play/pause."),
            "play": (0xB3, 1, "Toggled media playback."),
            "pause": (0xB3, 1, "Paused/resumed media playback."),
            "next_track": (0xB0, 1, "Skipped to next track."),
            "next": (0xB0, 1, "Skipped to next track."),
            "prev_track": (0xB1, 1, "Returned to previous track."),
            "previous": (0xB1, 1, "Returned to previous track."),
            "stop": (0xB2, 1, "Stopped media playback."),
        }

        if cmd not in vk_table:
            return {
                "success": False,
                "action": "media_control",
                "command": cmd,
                "error": f"Unsupported media control command '{command}'.",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        vk_code, presses, label = vk_table[cmd]
        if self._is_simulated_mode(force_gui=force_gui):
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "simulated": True,
                "action": "media_control",
                "command": cmd,
                "vk_code": vk_code,
                "presses": presses,
                "elapsed_ms": elapsed,
                "message": label,
            }

        for _ in range(presses):
            win32api.keybd_event(vk_code, 0, 0, 0)
            time.sleep(0.008)
            win32api.keybd_event(vk_code, 0, win32con.KEYEVENTF_KEYUP, 0)
            if presses > 1:
                time.sleep(0.012)

        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "success": True,
            "action": "media_control",
            "command": cmd,
            "vk_code": vk_code,
            "presses": presses,
            "elapsed_ms": elapsed,
            "message": label,
        }

    # ── Windows Window & Snap Control ─────────────────────────────────────────

    @staticmethod
    def _enumerate_detailed_windows() -> List[Dict[str, Any]]:
        if not _WIN32_AVAILABLE:
            return []
        WindowsGUIAutomation._attach_desktop()
        import psutil
        rows: List[Dict[str, Any]] = []
        ignore = {
            "program manager",
            "windows input experience",
            "default ime",
            "msctfime ui",
            "cua.agentcursoroverlay.default",
        }

        def _enum(hwnd, _):
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return True
                title = (win32gui.GetWindowText(hwnd) or "").strip()
                if not title or title.lower() in ignore:
                    return True
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc_name = ""
                try:
                    proc_name = psutil.Process(pid).name()
                except Exception:
                    pass
                rows.append({
                    "hwnd": int(hwnd),
                    "title": title,
                    "pid": int(pid),
                    "process": proc_name,
                })
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(_enum, None)
        except Exception:
            pass
        return rows

    @staticmethod
    def _find_matching_window(target: str, rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        t = (target or "").strip().lower()
        if not t or t in ("current", "active", "window", "this", "it"):
            if _WIN32_AVAILABLE:
                fg = int(win32gui.GetForegroundWindow() or 0)
                for r in rows:
                    if r["hwnd"] == fg:
                        return r
            return rows[0] if rows else None

        alias_map = {
            "chrome": ["chrome", "google chrome"],
            "edge": ["edge", "msedge", "microsoft edge"],
            "notepad": ["notepad"],
            "paint": ["paint", "mspaint"],
            "vscode": ["visual studio code", "code.exe"],
            "vs code": ["visual studio code", "code.exe"],
            "terminal": ["windows terminal", "powershell", "cmd", "command prompt"],
            "powershell": ["powershell"],
            "explorer": ["file explorer", "explorer"],
            "calculator": ["calculator", "calc"],
            "whatsapp": ["whatsapp"],
            "blender": ["blender", "blender.exe"],
        }
        needles = alias_map.get(t, [t])
        for needle in needles:
            for r in rows:
                hay = f"{r['title']} {r['process']}".lower()
                if needle in hay:
                    return r
        return None

    def window_control(
        self,
        command: str,
        target: str = "",
        force_gui: bool = False,
    ) -> Dict[str, Any]:
        """Manage desktop windows: list, focus, minimize, maximize, snap_left, snap_right, close, minimize_all."""
        t0 = time.perf_counter()
        cmd = (command or "list").strip().lower().replace("-", "_").replace(" ", "_")
        alias_cmds = {
            "switch": "focus",
            "switch_to": "focus",
            "bring_to_front": "focus",
            "activate": "focus",
            "min": "minimize",
            "max": "maximize",
            "snap": "snap_left",
            "left": "snap_left",
            "right": "snap_right",
            "show_desktop": "minimize_all",
        }
        cmd = alias_cmds.get(cmd, cmd)
        valid_cmds = {"list", "focus", "minimize", "maximize", "close", "snap_left", "snap_right", "minimize_all"}
        if cmd not in valid_cmds:
            return {
                "success": False,
                "action": "window_control",
                "command": cmd,
                "error": f"Unsupported window_control command '{command}'.",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        if self._is_simulated_mode(force_gui=force_gui):
            sim_windows = ["Untitled - Notepad", "Google Chrome", "FUSION-AI HUD", "Windows Terminal"]
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "simulated": True,
                "action": "window_control",
                "command": cmd,
                "target": target,
                "hwnd": 123456,
                "window_title": target or sim_windows[0],
                "windows": sim_windows,
                "window_count": len(sim_windows),
                "elapsed_ms": elapsed,
                "message": (
                    f"Open windows ({len(sim_windows)}): " + ", ".join(sim_windows)
                    if cmd == "list"
                    else f"Executed '{cmd}' on '{target or 'active window'}' (simulated)."
                ),
            }

        rows = self._enumerate_detailed_windows()
        if cmd == "list":
            titles = [r["title"] for r in rows]
            elapsed = int((time.perf_counter() - t0) * 1000)
            preview = ", ".join(titles[:8]) if titles else "none"
            return {
                "success": True,
                "action": "window_control",
                "command": "list",
                "windows": titles,
                "window_count": len(titles),
                "elapsed_ms": elapsed,
                "message": f"Found {len(titles)} open window(s): {preview}.",
            }

        if cmd == "minimize_all":
            self._send_win_combo(0x4D)  # Win+M
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "action": "window_control",
                "command": "minimize_all",
                "window_count": len(rows),
                "elapsed_ms": elapsed,
                "message": "Minimized all desktop windows.",
            }

        match = self._find_matching_window(target, rows)
        if not match:
            return {
                "success": False,
                "action": "window_control",
                "command": cmd,
                "target": target,
                "windows": [r["title"] for r in rows[:8]],
                "error": f"No open window matching '{target}' found.",
                "message": f"Could not find an open window matching '{target}'.",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        hwnd = int(match["hwnd"])
        wtitle = match["title"]

        if cmd == "focus":
            try:
                if win32gui.IsIconic(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                self._focus_hwnd(hwnd)
            except Exception as e:
                return {
                    "success": False,
                    "action": "window_control",
                    "command": cmd,
                    "target": target,
                    "error": str(e),
                    "elapsed_ms": int((time.perf_counter() - t0) * 1000),
                }
            msg = f"Switched focus to '{wtitle}'."
        elif cmd == "minimize":
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            msg = f"Minimized '{wtitle}'."
        elif cmd == "maximize":
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            self._focus_hwnd(hwnd)
            msg = f"Maximized '{wtitle}'."
        elif cmd == "snap_left":
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            self._focus_hwnd(hwnd)
            time.sleep(0.06)
            self._send_win_combo(win32con.VK_LEFT)
            msg = f"Snapped '{wtitle}' to the left half of the screen."
        elif cmd == "snap_right":
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            self._focus_hwnd(hwnd)
            time.sleep(0.06)
            self._send_win_combo(win32con.VK_RIGHT)
            msg = f"Snapped '{wtitle}' to the right half of the screen."
        elif cmd == "close":
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            time.sleep(0.18)
            msg = f"Closed window '{wtitle}'."
        else:
            msg = f"Executed '{cmd}' on '{wtitle}'."

        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "success": True,
            "action": "window_control",
            "command": cmd,
            "target": target or wtitle,
            "hwnd": hwnd,
            "window_title": wtitle,
            "process": match.get("process", ""),
            "elapsed_ms": elapsed,
            "message": msg,
        }

    # ── Windows Smart Clipboard Control ───────────────────────────────────────

    def clipboard_control(
        self,
        command: str = "read",
        text: str = "",
        user_id: str = "usr_local",
        force_gui: bool = False,
    ) -> Dict[str, Any]:
        """Read, copy text to, or AI-summarize the Windows clipboard."""
        t0 = time.perf_counter()
        cmd = (command or "read").strip().lower()
        if cmd not in ("read", "copy", "summarize"):
            return {
                "success": False,
                "action": "clipboard_control",
                "command": cmd,
                "error": f"Unsupported clipboard command '{command}'.",
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }

        if self._is_simulated_mode(force_gui=force_gui):
            if not hasattr(self, "_sim_clipboard"):
                self._sim_clipboard = "FUSION-AI simulated clipboard sample note."
            if cmd == "copy":
                if not (text or "").strip():
                    return {
                        "success": False,
                        "action": "clipboard_control",
                        "command": "copy",
                        "error": "No text provided to copy.",
                        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
                    }
                self._sim_clipboard = str(text)
                msg = f"Copied {len(self._sim_clipboard)} character(s) to clipboard."
            elif cmd == "summarize":
                summary = f"Clipboard summary (simulated): {self._sim_clipboard[:140]}"
                msg = summary
            else:
                summary = ""
                msg = f"Clipboard contents ({len(self._sim_clipboard)} chars): {self._sim_clipboard}"
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "simulated": True,
                "action": "clipboard_control",
                "command": cmd,
                "text": self._sim_clipboard,
                "chars": len(self._sim_clipboard),
                "summary": msg if cmd == "summarize" else "",
                "elapsed_ms": elapsed,
                "message": msg,
            }

        if cmd == "copy":
            payload = str(text or "")
            if not payload.strip():
                return {
                    "success": False,
                    "action": "clipboard_control",
                    "command": "copy",
                    "error": "No text provided to copy to clipboard.",
                    "elapsed_ms": int((time.perf_counter() - t0) * 1000),
                }
            ok = self._set_clipboard_text(payload)
            readback = self._get_clipboard_text() if ok else ""
            elapsed = int((time.perf_counter() - t0) * 1000)
            if not ok or readback != payload:
                return {
                    "success": False,
                    "action": "clipboard_control",
                    "command": "copy",
                    "error": "Failed to write text to Windows clipboard.",
                    "elapsed_ms": elapsed,
                }
            return {
                "success": True,
                "action": "clipboard_control",
                "command": "copy",
                "text": payload,
                "chars": len(payload),
                "elapsed_ms": elapsed,
                "message": f"Copied {len(payload)} character(s) to your Windows clipboard.",
            }

        clip_text = self._get_clipboard_text()
        if not clip_text.strip():
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "action": "clipboard_control",
                "command": cmd,
                "text": "",
                "chars": 0,
                "elapsed_ms": elapsed,
                "message": "Your Windows clipboard is currently empty (or holds non-text media).",
            }

        if cmd == "summarize":
            summary = self._summarize_with_groq(
                clip_text,
                "Summarize or explain these clipboard contents clearly and concisely in 2-4 sentences.",
                user_id=user_id,
            )
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "action": "clipboard_control",
                "command": "summarize",
                "text": clip_text[:1000],
                "chars": len(clip_text),
                "summary": summary,
                "elapsed_ms": elapsed,
                "message": summary,
            }

        preview = clip_text if len(clip_text) <= 500 else clip_text[:497] + "..."
        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "success": True,
            "action": "clipboard_control",
            "command": "read",
            "text": clip_text,
            "chars": len(clip_text),
            "elapsed_ms": elapsed,
            "message": f"Clipboard ({len(clip_text)} chars):\n{preview}",
        }

    def _summarize_with_groq(self, body_text: str, instruction: str, user_id: str = "usr_local") -> str:
        """Concise Groq summarizer with offline extractive fallback."""
        clipped = (body_text or "").strip()[:3000]
        try:
            from backend.core.llm.gateway import UnifiedModelGateway
            from backend.core.llm.types import ModelRequest

            gw = UnifiedModelGateway()
            pid, adapter = gw.resolve_adapter(user_id=user_id)
            if pid != "builtin" and adapter.get_capabilities().operational:
                resp = gw.generate(
                    ModelRequest(
                        prompt=f"{instruction}\n\nCONTENT:\n{clipped}",
                        system_instruction="You are FUSION-AI, a fast and accurate desktop assistant.",
                        user_id=user_id,
                        max_tokens=220,
                        temperature=0.3,
                        allow_fallback=True,
                    )
                )
                if resp.text and resp.text.strip():
                    return resp.text.strip()
        except Exception:
            pass
        return f"Clipboard preview: {clipped[:220]}" + ("..." if len(clipped) > 220 else "")


_gui_instance: Optional[WindowsGUIAutomation] = None


def get_gui_automation() -> WindowsGUIAutomation:
    global _gui_instance
    if _gui_instance is None:
        _gui_instance = WindowsGUIAutomation()
    return _gui_instance
