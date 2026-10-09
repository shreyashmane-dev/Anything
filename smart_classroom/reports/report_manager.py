"""
Report Manager for Smart Classroom Attendance System.
Handles attendance analytics, session querying, and CSV export.
"""

import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from database.database import db


class ReportManager:
    """Manages reports and CSV file generation."""

    def __init__(self, export_dir: Optional[str] = None):
        if export_dir:
            self.export_dir = Path(export_dir)
        else:
            base_dir = Path(__file__).resolve().parent.parent
            self.export_dir = base_dir / "exports"
        self.export_dir.mkdir(parents=True, exist_ok=True)
        self.db = db

    def get_filtered_records(
        self,
        date_filter: Optional[str] = None,
        subject_filter: Optional[str] = None,
        faculty_filter: Optional[str] = None,
        room_filter: Optional[str] = None,
        session_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Query attendance records joined with students and sessions using dynamic filters."""
        query = """
            SELECT 
                ar.id as record_id,
                ar.session_id,
                ar.student_id,
                ar.entry_time,
                ar.exit_time,
                ar.status,
                ar.late_minutes,
                ar.early_exit_minutes,
                s.roll_no,
                s.name as student_name,
                s.email as student_email,
                s.department,
                s.semester,
                s.section,
                s.rfid_uid,
                ses.subject,
                ses.faculty,
                ses.room,
                ses.session_date,
                ses.start_time,
                ses.expected_end_time
            FROM attendance_records ar
            JOIN students s ON ar.student_id = s.id
            JOIN attendance_sessions ses ON ar.session_id = ses.id
            WHERE 1=1
        """
        params: List[Any] = []

        if session_id:
            query += " AND ar.session_id = ?"
            params.append(session_id)
        if date_filter:
            query += " AND ses.session_date = ?"
            params.append(date_filter)
        if subject_filter:
            query += " AND ses.subject LIKE ?"
            params.append(f"%{subject_filter}%")
        if faculty_filter:
            query += " AND ses.faculty LIKE ?"
            params.append(f"%{faculty_filter}%")
        if room_filter:
            query += " AND ses.room LIKE ?"
            params.append(f"%{room_filter}%")

        query += " ORDER BY ses.session_date DESC, s.roll_no ASC"
        rows = self.db.fetchall(query, tuple(params))
        return [dict(r) for r in rows]

    def export_session_to_csv(self, session_id: int) -> Dict[str, Any]:
        """
        Exports all records for a session into a CSV file in exports/
        Naming: <Subject>_<YYYY-MM-DD>_Attendance.csv
        """
        session_row = self.db.fetchone(
            "SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)
        )
        if not session_row:
            return {"success": False, "message": "Session not found."}

        records = self.get_filtered_records(session_id=session_id)
        if not records:
            return {"success": False, "message": "No attendance records found for this session."}

        clean_subject = re.sub(r"[^\w\-_\. ]", "_", session_row["subject"]).replace(" ", "_")
        date_str = session_row["session_date"]
        filename = f"{clean_subject}_{date_str}_Attendance.csv"
        file_path = self.export_dir / filename

        headers = [
            "Roll Number",
            "Student Name",
            "Email",
            "Department",
            "Semester",
            "Section",
            "Entry Time",
            "Exit Time",
            "Status",
            "Late Minutes",
            "Early Exit Minutes",
        ]

        try:
            with open(file_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                # Session metadata header
                writer.writerow([f"# Subject: {session_row['subject']}"])
                writer.writerow([f"# Faculty: {session_row['faculty']}"])
                writer.writerow([f"# Room: {session_row['room']}"])
                writer.writerow([f"# Date: {session_row['session_date']}"])
                writer.writerow([f"# Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                writer.writerow([])
                writer.writerow(headers)

                for r in records:
                    writer.writerow(
                        [
                            r["roll_no"],
                            r["student_name"],
                            r["student_email"],
                            r.get("department", ""),
                            r.get("semester", ""),
                            r.get("section", ""),
                            r["entry_time"] or "N/A",
                            r["exit_time"] or "N/A",
                            r["status"],
                            r["late_minutes"],
                            r["early_exit_minutes"],
                        ]
                    )

            return {
                "success": True,
                "file_path": str(file_path),
                "filename": filename,
                "record_count": len(records),
                "message": f"Exported {len(records)} records to {filename}",
            }
        except Exception as e:
            return {"success": False, "message": f"CSV export error: {str(e)}"}

    def export_session_to_excel(self, session_id: int) -> Dict[str, Any]:
        """
        Generates an Excel workbook (.xlsx) using openpyxl as specified in Section 19.
        Columns: Date, Time, Roll Number, Student Name, Email, RFID UID, Direction, Status, Late Minutes, Early Exit Minutes.
        """
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        session_row = self.db.fetchone(
            "SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)
        )
        if not session_row:
            return {"success": False, "message": "Session not found."}

        records = self.get_filtered_records(session_id=session_id)
        if not records:
            return {"success": False, "message": "No attendance records found for this session."}

        clean_subject = re.sub(r"[^\w\-_\. ]", "_", session_row["subject"]).replace(" ", "_")
        date_str = session_row["session_date"]
        filename = f"{clean_subject}_{date_str}_Attendance.xlsx"
        file_path = self.export_dir / filename

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Attendance Roster"

        # Metadata Header Banner
        ws.merge_cells("A1:J1")
        title_cell = ws["A1"]
        title_cell.value = f"SMART CLASSROOM ATTENDANCE REPORT: {session_row['subject'].upper()}"
        title_cell.font = Font(name="Segoe UI", size=14, bold=True, color="FFFFFF")
        title_cell.fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
        title_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 36

        # Session Details Row
        ws.merge_cells("A2:J2")
        meta_cell = ws["A2"]
        meta_cell.value = (
            f"Faculty: {session_row['faculty']}  |  Room: {session_row['room']}  |  "
            f"Date: {session_row['session_date']}  |  Window: {session_row['start_time']} - {session_row['expected_end_time']}  |  "
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        meta_cell.font = Font(name="Segoe UI", size=10, italic=True, color="94A3B8")
        meta_cell.fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
        meta_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[2].height = 22

        headers = [
            "Date",
            "Time",
            "Roll Number",
            "Student Name",
            "Email",
            "RFID UID",
            "Direction",
            "Status",
            "Late Minutes",
            "Early Exit Minutes",
        ]

        # Table Column Header Row
        header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        header_font = Font(name="Segoe UI", size=11, bold=True, color="F8FAFC")
        thin_border = Border(
            left=Side(style="thin", color="334155"),
            right=Side(style="thin", color="334155"),
            top=Side(style="thin", color="334155"),
            bottom=Side(style="thin", color="334155"),
        )

        ws.append([])  # Blank row 3
        ws.append(headers)  # Row 4
        ws.row_dimensions[4].height = 24

        for col_idx in range(1, 11):
            cell = ws.cell(row=4, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

        # Insert Data Rows
        for r in records:
            direction = "EXIT" if r["exit_time"] else "ENTRY"
            time_val = r["entry_time"] or r["exit_time"] or "N/A"
            row_data = [
                r["session_date"],
                time_val,
                r["roll_no"],
                r["student_name"],
                r["student_email"],
                r.get("rfid_uid", ""),
                direction,
                r["status"],
                r["late_minutes"],
                r["early_exit_minutes"],
            ]
            ws.append(row_data)
            current_row = ws.max_row
            ws.row_dimensions[current_row].height = 20

            for col_idx in range(1, 11):
                cell = ws.cell(row=current_row, column=col_idx)
                cell.font = Font(name="Segoe UI", size=10)
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center")

                # Highlight Status column
                if col_idx == 8:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                    if r["status"] in ("PRESENT", "PRESENT_AND_EXITED"):
                        cell.font = Font(name="Segoe UI", size=10, bold=True, color="166534")
                    elif r["status"] == "LATE":
                        cell.font = Font(name="Segoe UI", size=10, bold=True, color="D97706")
                    elif r["status"] == "EARLY_EXIT":
                        cell.font = Font(name="Segoe UI", size=10, bold=True, color="7C3AED")
                    elif r["status"] == "ABSENT":
                        cell.font = Font(name="Segoe UI", size=10, bold=True, color="DC2626")

        # Auto-fit column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

        try:
            wb.save(file_path)
            return {
                "success": True,
                "file_path": str(file_path),
                "filename": filename,
                "record_count": len(records),
                "message": f"Exported {len(records)} records to Excel workbook: {filename}",
            }
        except Exception as e:
            return {"success": False, "message": f"Excel export error: {str(e)}"}


report_manager = ReportManager()

