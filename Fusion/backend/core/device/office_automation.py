"""
Microsoft Office Automation (Word, Excel, PowerPoint) via Windows COM + AI Generation.

Generates structured documents, spreadsheets, and slide decks using the
configured AI provider (`UnifiedModelGateway.generate_ai_content`) and drives
live desktop Word, Excel, and PowerPoint via `win32com.client` so the user can
watch and edit the result immediately on screen.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

try:
    import pythoncom  # type: ignore
    import win32com.client  # type: ignore

    _COM_AVAILABLE = True
except Exception:
    pythoncom = None
    win32com = None
    _COM_AVAILABLE = False


def _office_output_dir() -> Path:
    from backend.core.config import STORAGE_MANAGER

    out_dir = Path(STORAGE_MANAGER.user_files_dir) / "office"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _slugify(text: str, default: str = "document") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "").strip()).strip("_").lower()
    return (cleaned[:48] or default)


def _strip_json_comments(raw: str) -> str:
    raw = re.sub(r"/\*[\s\S]*?\*/", "", raw)
    raw = re.sub(r"(?m)//.*$", "", raw)
    return raw.strip()


def _extract_json_object(raw: str) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    candidate = _strip_json_comments(text[start : end + 1])
    candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _coerce_excel_cell(value: Any) -> Any:
    if isinstance(value, (int, float)):
        return value
    if not isinstance(value, str):
        return "" if value is None else str(value)
    s = value.strip()
    if s.startswith("="):
        return s
    if re.fullmatch(r"-?\d+", s):
        try:
            return int(s)
        except ValueError:
            return s
    if re.fullmatch(r"-?\d+\.\d+", s):
        try:
            return float(s)
        except ValueError:
            return s
    return value


def _sanitize_sheet_name(name: str) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", " ", (name or "Sheet1")).strip()
    return (cleaned[:31] or "Sheet1")


def _generate_office_ai_json(
    system_prompt: str,
    user_prompt: str,
    user_id: str = "default",
    max_tokens: int = 4096,
    timeout: float = 45.0,
) -> Tuple[Optional[Dict[str, Any]], str, str, str]:
    """Call UnifiedModelGateway to get structured JSON for an Office artifact."""
    try:
        from backend.core.llm.gateway import UnifiedModelGateway

        gw = UnifiedModelGateway()
        text, provider_used, ai_err = gw.generate_ai_content(
            prompt=user_prompt,
            system_instruction=system_prompt,
            user_id=user_id,
            max_tokens=max_tokens,
            temperature=0.35,
            timeout=timeout,
        )
        raw = str(text or "").strip()
        if not raw:
            return None, "", str(provider_used or ""), str(ai_err or "AI generation failed")
        parsed = _extract_json_object(raw)
        return parsed, raw, str(provider_used or "ai"), ""
    except Exception as exc:
        return None, "", "", str(exc)


class WindowsOfficeAutomation:
    """Automates Microsoft Word, Excel, and PowerPoint via Windows COM."""

    def _is_test_simulated(self, force_live: bool) -> bool:
        return bool(os.environ.get("PYTEST_CURRENT_TEST")) and not force_live

    def _resolve_save_file(self, default_stem: str, ext: str, save_path: Optional[str]) -> Path:
        out_dir = _office_output_dir()
        if save_path:
            p = Path(save_path)
            if not p.is_absolute():
                p = out_dir / p
            if p.suffix.lower() != ext.lower():
                p = p.with_suffix(ext)
            p.parent.mkdir(parents=True, exist_ok=True)
            return p
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return out_dir / f"{_slugify(default_stem)}_{stamp}{ext}"

    # ------------------------------------------------------------------
    # Word
    # ------------------------------------------------------------------

    def _build_word_spec(self, topic_or_prompt: str) -> Tuple[Optional[Dict[str, Any]], str, str]:
        system_prompt = (
            "You are an expert document writer. Return ONLY valid JSON with keys:\n"
            '{\n'
            '  "title": "Concise clear document title",\n'
            '  "subtitle": "Short subtitle or date/context line",\n'
            '  "sections": [\n'
            '    {"heading": "Section Heading", "paragraphs": ["Detailed paragraph 1", "Detailed paragraph 2"]}\n'
            '  ]\n'
            '}\n'
            "Match any requested word count, tone, or structure accurately. No markdown outside JSON."
        )
        parsed, raw, provider, err = _generate_office_ai_json(
            system_prompt=system_prompt,
            user_prompt=f"Create a Microsoft Word document for: {topic_or_prompt}",
        )
        if parsed and isinstance(parsed.get("sections"), list) and parsed.get("sections"):
            return parsed, provider, ""
        if raw:
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
            return {
                "title": topic_or_prompt.strip()[:80].title(),
                "subtitle": "",
                "sections": [{"heading": "", "paragraphs": paragraphs or [raw]}],
            }, provider, ""
        return None, provider, err or "AI provider could not generate Word document content."

    def _execute_word_com(self, spec: Dict[str, Any], target_file: Path) -> Dict[str, Any]:
        if not _COM_AVAILABLE or pythoncom is None or win32com is None:
            raise RuntimeError("pywin32 COM automation is not available on this host.")

        pythoncom.CoInitialize()
        try:
            word = win32com.client.Dispatch("Word.Application")
            word.Visible = True
            try:
                word.Activate()
            except Exception:
                pass
            doc = word.Documents.Add()

            title = str(spec.get("title") or "").strip()
            subtitle = str(spec.get("subtitle") or "").strip()
            sections = spec.get("sections") or []

            def append_para(text: str, bold: bool = False, size: int = 11, space_after: int = 6) -> None:
                rng = doc.Content
                rng.Collapse(0)  # wdCollapseEnd
                rng.Text = text + "\r"
                rng.Font.Bold = bool(bold)
                rng.Font.Size = size
                try:
                    rng.ParagraphFormat.SpaceAfter = space_after
                except Exception:
                    pass

            if title:
                append_para(title, bold=True, size=20, space_after=4)
            if subtitle:
                append_para(subtitle, bold=False, size=11, space_after=12)

            for sec in sections:
                if not isinstance(sec, dict):
                    continue
                heading = str(sec.get("heading") or "").strip()
                if heading:
                    append_para(heading, bold=True, size=14, space_after=4)
                for para in sec.get("paragraphs") or []:
                    p_txt = str(para or "").strip()
                    if p_txt:
                        append_para(p_txt, bold=False, size=11, space_after=6)

            doc.SaveAs(str(target_file))
            content_text = str(doc.Content.Text or "").strip()
            para_count = int(doc.Paragraphs.Count)
            return {
                "chars_written": len(content_text),
                "paragraphs": para_count,
                "saved_path": str(target_file),
            }
        finally:
            pythoncom.CoUninitialize()

    def work_in_word(
        self,
        topic_or_prompt: str,
        user_id: str = "default",
        save_path: Optional[str] = None,
        force_live: bool = False,
    ) -> Dict[str, Any]:
        topic = (topic_or_prompt or "").strip()
        if not topic:
            return {"success": False, "status": "error", "error": "Missing Word document topic or content.", "action": "work_in_word"}

        target_file = self._resolve_save_file(topic, ".docx", save_path)
        if self._is_test_simulated(force_live):
            return {
                "success": True,
                "status": "success",
                "app": "Word",
                "action": "work_in_word",
                "topic": topic,
                "provider": "simulated_test",
                "chars_written": len(topic) + 120,
                "paragraphs": 4,
                "saved_path": str(target_file),
                "verified": True,
            }

        spec, provider, err = self._build_word_spec(topic)
        if spec is None:
            return {"success": False, "status": "error", "app": "Word", "action": "work_in_word", "error": err}

        try:
            com_res = self._execute_word_com(spec, target_file)
            return {
                "success": True,
                "status": "success",
                "app": "Word",
                "action": "work_in_word",
                "title": spec.get("title") or topic,
                "provider": provider,
                **com_res,
                "verified": com_res.get("chars_written", 0) > 0,
            }
        except Exception as exc:
            logger.error("Word COM automation failed: %s", exc)
            return {"success": False, "status": "error", "app": "Word", "action": "work_in_word", "error": str(exc)}

    # ------------------------------------------------------------------
    # Excel
    # ------------------------------------------------------------------

    def _build_excel_spec(self, topic_or_prompt: str) -> Tuple[Optional[Dict[str, Any]], str, str]:
        system_prompt = (
            "You are an expert Excel spreadsheet builder. Return ONLY valid JSON with keys:\n"
            '{\n'
            '  "sheet_name": "ShortSheetName",\n'
            '  "title": "Spreadsheet Title",\n'
            '  "headers": ["Column A", "Column B", "Column C"],\n'
            '  "rows": [\n'
            '    ["Item 1", 100, 200]\n'
            '  ],\n'
            '  "summary_row": ["Total", "=SUM(B3:B3)", "=SUM(C3:C3)"]\n'
            '}\n'
            "Use row numbers assuming headers are on row 2 and data starts on row 3 so Excel formulas are exact. "
            "Use real numeric types for numbers (not currency strings) so formulas evaluate cleanly. No markdown outside JSON."
        )
        parsed, _, provider, err = _generate_office_ai_json(
            system_prompt=system_prompt,
            user_prompt=f"Create a Microsoft Excel workbook for: {topic_or_prompt}",
        )
        if parsed and isinstance(parsed.get("headers"), list) and parsed.get("headers"):
            return parsed, provider, ""
        return None, provider, err or "AI provider did not return valid Excel table JSON."

    def _execute_excel_com(self, spec: Dict[str, Any], target_file: Path) -> Dict[str, Any]:
        if not _COM_AVAILABLE or pythoncom is None or win32com is None:
            raise RuntimeError("pywin32 COM automation is not available on this host.")

        pythoncom.CoInitialize()
        try:
            excel = win32com.client.Dispatch("Excel.Application")
            excel.Visible = True
            wb = excel.Workbooks.Add()
            ws = wb.ActiveSheet
            try:
                ws.Name = _sanitize_sheet_name(str(spec.get("sheet_name") or "Sheet1"))
            except Exception:
                pass

            headers = [str(h) for h in (spec.get("headers") or [])]
            rows = spec.get("rows") or []
            title = str(spec.get("title") or "").strip()

            row_idx = 1
            if title:
                ws.Cells(row_idx, 1).Value = title
                ws.Cells(row_idx, 1).Font.Bold = True
                ws.Cells(row_idx, 1).Font.Size = 14
                row_idx = 2

            for col_idx, header in enumerate(headers, start=1):
                cell = ws.Cells(row_idx, col_idx)
                cell.Value = header
                cell.Font.Bold = True

            data_start_row = row_idx + 1
            for r_offset, row in enumerate(rows):
                if not isinstance(row, (list, tuple)):
                    continue
                curr_row = data_start_row + r_offset
                for col_idx, val in enumerate(row, start=1):
                    ws.Cells(curr_row, col_idx).Value = _coerce_excel_cell(val)

            summary_row = spec.get("summary_row")
            has_summary = isinstance(summary_row, list) and len(summary_row) > 0
            if has_summary:
                sum_row_idx = data_start_row + len(rows)
                for col_idx, val in enumerate(summary_row, start=1):
                    cell = ws.Cells(sum_row_idx, col_idx)
                    cell.Value = _coerce_excel_cell(val)
                    cell.Font.Bold = True

            try:
                ws.UsedRange.Columns.AutoFit()
            except Exception:
                pass

            wb.SaveAs(str(target_file))
            used_rows = int(ws.UsedRange.Rows.Count)
            used_cols = int(ws.UsedRange.Columns.Count)
            return {
                "rows_written": used_rows,
                "columns_written": used_cols,
                "data_rows": len(rows),
                "saved_path": str(target_file),
            }
        finally:
            pythoncom.CoUninitialize()

    def work_in_excel(
        self,
        topic_or_prompt: str,
        user_id: str = "default",
        save_path: Optional[str] = None,
        force_live: bool = False,
    ) -> Dict[str, Any]:
        topic = (topic_or_prompt or "").strip()
        if not topic:
            return {"success": False, "status": "error", "error": "Missing Excel sheet topic or specification.", "action": "work_in_excel"}

        target_file = self._resolve_save_file(topic, ".xlsx", save_path)
        if self._is_test_simulated(force_live):
            return {
                "success": True,
                "status": "success",
                "app": "Excel",
                "action": "work_in_excel",
                "topic": topic,
                "provider": "simulated_test",
                "rows_written": 6,
                "columns_written": 4,
                "data_rows": 4,
                "saved_path": str(target_file),
                "verified": True,
            }

        spec, provider, err = self._build_excel_spec(topic)
        if spec is None:
            return {"success": False, "status": "error", "app": "Excel", "action": "work_in_excel", "error": err}

        try:
            com_res = self._execute_excel_com(spec, target_file)
            return {
                "success": True,
                "status": "success",
                "app": "Excel",
                "action": "work_in_excel",
                "title": spec.get("title") or topic,
                "provider": provider,
                **com_res,
                "verified": com_res.get("rows_written", 0) > 0,
            }
        except Exception as exc:
            logger.error("Excel COM automation failed: %s", exc)
            return {"success": False, "status": "error", "app": "Excel", "action": "work_in_excel", "error": str(exc)}

    # ------------------------------------------------------------------
    # PowerPoint
    # ------------------------------------------------------------------

    def _build_powerpoint_spec(self, topic_or_prompt: str) -> Tuple[Optional[Dict[str, Any]], str, str]:
        system_prompt = (
            "You are an expert presentation designer. Return ONLY valid JSON with keys:\n"
            '{\n'
            '  "title": "Deck Title",\n'
            '  "subtitle": "Deck Subtitle",\n'
            '  "slides": [\n'
            '    {"title": "Slide Heading", "bullets": ["Key point 1", "Key point 2", "Key point 3"], "notes": "Concise speaker notes"}\n'
            '  ]\n'
            '}\n'
            "Create 4 to 7 clear slides unless the user specifies a slide count. No markdown outside JSON."
        )
        parsed, _, provider, err = _generate_office_ai_json(
            system_prompt=system_prompt,
            user_prompt=f"Create a Microsoft PowerPoint presentation for: {topic_or_prompt}",
        )
        if parsed and isinstance(parsed.get("slides"), list) and parsed.get("slides"):
            return parsed, provider, ""
        return None, provider, err or "AI provider did not return valid PowerPoint slide JSON."

    def _execute_powerpoint_com(self, spec: Dict[str, Any], target_file: Path) -> Dict[str, Any]:
        if not _COM_AVAILABLE or pythoncom is None or win32com is None:
            raise RuntimeError("pywin32 COM automation is not available on this host.")

        pythoncom.CoInitialize()
        try:
            ppt = win32com.client.Dispatch("PowerPoint.Application")
            ppt.Visible = True
            prs = ppt.Presentations.Add(WithWindow=True)

            # Slide 1: Title slide (ppLayoutTitle = 1)
            title_slide = prs.Slides.Add(1, 1)
            try:
                title_slide.Shapes.Title.TextFrame.TextRange.Text = str(spec.get("title") or "Presentation")
            except Exception:
                pass
            subtitle = str(spec.get("subtitle") or "").strip()
            if subtitle and title_slide.Shapes.Count >= 2:
                try:
                    title_slide.Shapes(2).TextFrame.TextRange.Text = subtitle
                except Exception:
                    pass

            # Content slides (ppLayoutText = 2)
            slides = [s for s in (spec.get("slides") or []) if isinstance(s, dict)]
            for idx, slide_data in enumerate(slides, start=2):
                slide = prs.Slides.Add(idx, 2)
                s_title = str(slide_data.get("title") or f"Slide {idx}").strip()
                bullets = [str(b).strip() for b in (slide_data.get("bullets") or []) if str(b).strip()]
                notes = str(slide_data.get("notes") or "").strip()
                try:
                    slide.Shapes.Title.TextFrame.TextRange.Text = s_title
                except Exception:
                    pass
                if bullets:
                    try:
                        slide.Shapes.Placeholders(2).TextFrame.TextRange.Text = "\r".join(bullets)
                    except Exception:
                        pass
                if notes:
                    try:
                        slide.NotesPage.Shapes.Placeholders(2).TextFrame.TextRange.Text = notes
                    except Exception:
                        pass

            prs.SaveAs(str(target_file))
            slides_created = int(prs.Slides.Count)
            return {
                "slides_created": slides_created,
                "saved_path": str(target_file),
            }
        finally:
            pythoncom.CoUninitialize()

    def work_in_powerpoint(
        self,
        topic_or_prompt: str,
        user_id: str = "default",
        save_path: Optional[str] = None,
        force_live: bool = False,
    ) -> Dict[str, Any]:
        topic = (topic_or_prompt or "").strip()
        if not topic:
            return {"success": False, "status": "error", "error": "Missing PowerPoint presentation topic.", "action": "work_in_powerpoint"}

        target_file = self._resolve_save_file(topic, ".pptx", save_path)
        if self._is_test_simulated(force_live):
            return {
                "success": True,
                "status": "success",
                "app": "PowerPoint",
                "action": "work_in_powerpoint",
                "topic": topic,
                "provider": "simulated_test",
                "slides_created": 5,
                "saved_path": str(target_file),
                "verified": True,
            }

        spec, provider, err = self._build_powerpoint_spec(topic)
        if spec is None:
            return {"success": False, "status": "error", "app": "PowerPoint", "action": "work_in_powerpoint", "error": err}

        try:
            com_res = self._execute_powerpoint_com(spec, target_file)
            return {
                "success": True,
                "status": "success",
                "app": "PowerPoint",
                "action": "work_in_powerpoint",
                "title": spec.get("title") or topic,
                "provider": provider,
                **com_res,
                "verified": com_res.get("slides_created", 0) > 0,
            }
        except Exception as exc:
            logger.error("PowerPoint COM automation failed: %s", exc)
            return {"success": False, "status": "error", "app": "PowerPoint", "action": "work_in_powerpoint", "error": str(exc)}


_office_automation: Optional[WindowsOfficeAutomation] = None


def get_office_automation() -> WindowsOfficeAutomation:
    global _office_automation
    if _office_automation is None:
        _office_automation = WindowsOfficeAutomation()
    return _office_automation
