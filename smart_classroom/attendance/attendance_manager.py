"""
Attendance Manager for Smart Classroom Attendance System.
Implements real-time Entry/Exit processing, late arrival calculations,
early exit tracking, occupancy management, and session closing absence calculation.
"""

from datetime import datetime, time
from typing import Any, Dict, List, Optional, Tuple
from database.database import db
from students.student_manager import student_manager, normalize_rfid
from attendance.session_manager import session_manager


class AttendanceManager:
    """Core attendance processor coordinating laptop clock and database state."""

    def __init__(self, database_manager=None):
        self.db = database_manager or db

    def _parse_time_str(self, time_str: str) -> time:
        """Parses a time string like '10:00' or '10:00:00' to a datetime.time object."""
        time_str = time_str.strip()
        parts = [int(p) for p in time_str.split(":")]
        if len(parts) == 2:
            return time(parts[0], parts[1], 0)
        elif len(parts) >= 3:
            return time(parts[0], parts[1], parts[2])
        return time(0, 0, 0)

    def process_entry(self, rfid_uid: str) -> Dict[str, Any]:
        """
        Process student ENTRY scan from RC522.
        Uses real laptop system clock.
        """
        norm_uid = normalize_rfid(rfid_uid)
        now_dt = datetime.now()
        now_time_str = now_dt.strftime("%H:%M:%S")

        # 1. Check active session
        session = session_manager.get_active_session()
        if not session:
            return {
                "success": False,
                "code": "NO_ACTIVE_SESSION",
                "message": "No active attendance session.",
                "uid": norm_uid,
                "timestamp": now_time_str,
            }

        # 2. Lookup student
        student = student_manager.get_student_by_rfid(norm_uid)
        if not student or not student.get("active", 1):
            return {
                "success": False,
                "code": "UNKNOWN_CARD",
                "message": "Access Denied: Unknown Card",
                "uid": norm_uid,
                "timestamp": now_time_str,
            }

        session_id = session["id"]
        student_id = student["id"]

        # 3. Check existing record for this session
        existing = self.db.fetchone(
            "SELECT * FROM attendance_records WHERE session_id = ? AND student_id = ?",
            (session_id, student_id),
        )

        if existing:
            # Student already has a record in this session
            if existing["entry_time"] and not existing["exit_time"]:
                return {
                    "success": False,
                    "code": "ALREADY_INSIDE",
                    "student": student,
                    "message": f"Already inside: {student['name']}",
                    "uid": norm_uid,
                    "timestamp": now_time_str,
                }
            elif existing["entry_time"] and existing["exit_time"]:
                return {
                    "success": False,
                    "code": "ALREADY_MARKED",
                    "student": student,
                    "message": f"Already marked today: {student['name']}",
                    "uid": norm_uid,
                    "timestamp": now_time_str,
                }

        # 4. Calculate Late Minutes
        session_start_t = self._parse_time_str(session["start_time"])
        session_start_dt = datetime.combine(now_dt.date(), session_start_t)
        late_threshold_mins = int(session.get("late_threshold", 10))

        diff_seconds = (now_dt - session_start_dt).total_seconds()
        diff_minutes = int(diff_seconds // 60)

        if diff_minutes <= late_threshold_mins:
            status = "PRESENT"
            late_minutes = 0
        else:
            status = "LATE"
            late_minutes = max(0, diff_minutes)

        # 5. Insert attendance record
        query = """
            INSERT INTO attendance_records (
                session_id, student_id, entry_time, exit_time, status, late_minutes, early_exit_minutes
            ) VALUES (?, ?, ?, NULL, ?, ?, 0)
        """
        self.db.insert(query, (session_id, student_id, now_time_str, status, late_minutes))

        return {
            "success": True,
            "code": "ENTRY_SUCCESS",
            "status": status,
            "student": student,
            "session": session,
            "entry_time": now_time_str,
            "late_minutes": late_minutes,
            "message": f"{student['name']} marked {status}",
            "timestamp": now_time_str,
        }

    def process_exit(self, rfid_uid: str) -> Dict[str, Any]:
        """
        Process student EXIT scan from RC522.
        Tracks early exit and current occupancy.
        """
        norm_uid = normalize_rfid(rfid_uid)
        now_dt = datetime.now()
        now_time_str = now_dt.strftime("%H:%M:%S")

        session = session_manager.get_active_session()
        if not session:
            return {
                "success": False,
                "code": "NO_ACTIVE_SESSION",
                "message": "No active attendance session.",
                "uid": norm_uid,
                "timestamp": now_time_str,
            }

        student = student_manager.get_student_by_rfid(norm_uid)
        if not student:
            return {
                "success": False,
                "code": "UNKNOWN_CARD",
                "message": "Access Denied: Unknown Card",
                "uid": norm_uid,
                "timestamp": now_time_str,
            }

        session_id = session["id"]
        student_id = student["id"]

        # Check existing attendance record
        record = self.db.fetchone(
            "SELECT * FROM attendance_records WHERE session_id = ? AND student_id = ?",
            (session_id, student_id),
        )

        if not record or not record["entry_time"]:
            return {
                "success": False,
                "code": "INVALID_EXIT",
                "student": student,
                "message": f"Invalid Exit: No entry recorded for {student['name']}",
                "uid": norm_uid,
                "timestamp": now_time_str,
            }

        if record["exit_time"]:
            return {
                "success": False,
                "code": "ALREADY_EXITED",
                "student": student,
                "message": f"Exit already recorded for {student['name']}",
                "uid": norm_uid,
                "timestamp": now_time_str,
            }

        # Calculate early exit minutes
        expected_end_t = self._parse_time_str(session["expected_end_time"])
        expected_end_dt = datetime.combine(now_dt.date(), expected_end_t)

        early_seconds = (expected_end_dt - now_dt).total_seconds()
        early_exit_minutes = max(0, int(early_seconds // 60))

        # Determine status update
        current_status = record["status"]
        if early_exit_minutes > 5 and current_status != "LATE":
            new_status = "EARLY_EXIT"
        elif current_status == "PRESENT":
            new_status = "PRESENT_AND_EXITED"
        else:
            new_status = current_status  # Retain LATE

        # Update record
        query = """
            UPDATE attendance_records
            SET exit_time = ?, early_exit_minutes = ?, status = ?
            WHERE id = ?
        """
        self.db.execute(query, (now_time_str, early_exit_minutes, new_status, record["id"]))

        return {
            "success": True,
            "code": "EXIT_SUCCESS",
            "status": new_status,
            "student": student,
            "session": session,
            "exit_time": now_time_str,
            "early_exit_minutes": early_exit_minutes,
            "message": f"Exit recorded for {student['name']}",
            "timestamp": now_time_str,
        }

    def end_attendance_session(self, session_id: int) -> Dict[str, Any]:
        """
        Ends the session, marks active students without record as ABSENT,
        and computes complete attendance summary statistics.
        """
        session = session_manager.get_session_by_id(session_id)
        if not session:
            return {"success": False, "message": "Session not found."}

        # 1. Fetch all active students
        all_students = student_manager.get_all_students(active_only=True)

        # 2. Check each student, if no record exists -> insert ABSENT
        for student in all_students:
            record = self.db.fetchone(
                "SELECT id FROM attendance_records WHERE session_id = ? AND student_id = ?",
                (session_id, student["id"]),
            )
            if not record:
                self.db.insert(
                    """
                    INSERT INTO attendance_records (
                        session_id, student_id, entry_time, exit_time, status, late_minutes, early_exit_minutes
                    ) VALUES (?, ?, NULL, NULL, 'ABSENT', 0, 0)
                    """,
                    (session_id, student["id"]),
                )

        # 3. Mark session COMPLETED
        session_manager.end_session(session_id)

        # 4. Calculate metrics
        summary = self.get_session_summary(session_id)
        return {
            "success": True,
            "session_id": session_id,
            "summary": summary,
            "message": "Attendance session successfully ended and finalized.",
        }

    def get_session_summary(self, session_id: int) -> Dict[str, Any]:
        """Computes statistical breakdown for a session."""
        records = self.db.fetchall(
            """
            SELECT ar.*, s.roll_no, s.name, s.email, s.department
            FROM attendance_records ar
            JOIN students s ON ar.student_id = s.id
            WHERE ar.session_id = ?
            ORDER BY s.roll_no ASC
            """,
            (session_id,),
        )

        total = len(records)
        present_count = 0
        absent_count = 0
        late_count = 0
        early_exit_count = 0
        inside_count = 0
        exited_count = 0

        for r in records:
            status = r["status"]
            if status in ("PRESENT", "PRESENT_AND_EXITED"):
                present_count += 1
            elif status == "LATE":
                late_count += 1
                present_count += 1  # Counted as attended
            elif status == "EARLY_EXIT":
                early_exit_count += 1
                present_count += 1  # Counted as attended
            elif status == "ABSENT":
                absent_count += 1

            if r["entry_time"] and not r["exit_time"]:
                inside_count += 1
            elif r["entry_time"] and r["exit_time"]:
                exited_count += 1

        percentage = round((present_count / total * 100), 1) if total > 0 else 0.0

        return {
            "total_students": total,
            "present": present_count,
            "absent": absent_count,
            "late": late_count,
            "early_exit": early_exit_count,
            "inside": inside_count,
            "exited": exited_count,
            "attendance_percentage": percentage,
            "records": [dict(r) for r in records],
        }

    def get_currently_inside(self, session_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Returns list of students currently inside the classroom
        (Entry recorded, but Exit NOT recorded).
        """
        if not session_id:
            active_session = session_manager.get_active_session()
            if not active_session:
                return []
            session_id = active_session["id"]

        rows = self.db.fetchall(
            """
            SELECT s.id, s.roll_no, s.name, s.email, s.department, ar.entry_time, ar.status
            FROM attendance_records ar
            JOIN students s ON ar.student_id = s.id
            WHERE ar.session_id = ? AND ar.entry_time IS NOT NULL AND ar.exit_time IS NULL
            ORDER BY ar.entry_time ASC
            """,
            (session_id,),
        )
        return [dict(r) for r in rows]

    def get_live_records(self, session_id: int) -> List[Dict[str, Any]]:
        """Fetches all records for live dashboard display."""
        rows = self.db.fetchall(
            """
            SELECT ar.id, ar.entry_time, ar.exit_time, ar.status, ar.late_minutes, ar.early_exit_minutes,
                   s.roll_no, s.name, s.department, s.email
            FROM attendance_records ar
            JOIN students s ON ar.student_id = s.id
            WHERE ar.session_id = ?
            ORDER BY ar.id DESC
            """,
            (session_id,),
        )
        return [dict(r) for r in rows]


attendance_manager = AttendanceManager()
