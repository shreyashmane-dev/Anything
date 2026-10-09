"""
Student Manager for Smart Classroom Attendance System.
Handles student registration, RFID UID normalization, queries, and soft-disabling.
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional
from database.database import db


def normalize_rfid(uid: str) -> str:
    """
    Normalizes RFID UID string to standard uppercase dash-separated format (e.g. '01-02-03-04').
    Accepts space-separated, colon-separated, dash-separated, or raw hex string.
    """
    if not uid:
        return ""
    # Remove any non-alphanumeric characters
    clean_hex = re.sub(r"[^A-Fa-f0-9]", "", uid).upper()
    # Group in pairs of 2 if possible
    if len(clean_hex) % 2 == 0 and len(clean_hex) >= 8:
        return "-".join(clean_hex[i : i + 2] for i in range(0, len(clean_hex), 2))
    return uid.strip().upper()


def validate_email(email: str) -> bool:
    """Basic email format validator."""
    pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    return bool(re.match(pattern, email.strip()))


class StudentManager:
    """Manages student records and RFID card registrations."""

    def __init__(self, database_manager=None):
        self.db = database_manager or db

    def add_student(
        self,
        name: str,
        roll_no: str,
        email: str,
        rfid_uid: str,
        department: str = "",
        semester: str = "",
        section: str = "",
    ) -> Dict[str, Any]:
        """
        Register a new student with strict validation.
        Returns a dict: {'success': bool, 'message': str, 'student_id': Optional[int]}.
        """
        name = name.strip()
        roll_no = roll_no.strip()
        email = email.strip()
        rfid_uid = normalize_rfid(rfid_uid)

        # Validation rules
        if not name:
            return {"success": False, "message": "Student name cannot be empty."}
        if not roll_no:
            return {"success": False, "message": "Roll number cannot be empty."}
        if not rfid_uid:
            return {"success": False, "message": "RFID UID cannot be empty."}
        if not validate_email(email):
            return {"success": False, "message": f"Invalid email format: '{email}'"}

        # Check unique roll_no
        existing_roll = self.db.fetchone(
            "SELECT id, name FROM students WHERE roll_no = ?", (roll_no,)
        )
        if existing_roll:
            return {
                "success": False,
                "message": f"Roll number '{roll_no}' already registered for {existing_roll['name']}.",
            }

        # Check unique rfid_uid
        existing_rfid = self.db.fetchone(
            "SELECT id, name, roll_no FROM students WHERE rfid_uid = ?", (rfid_uid,)
        )
        if existing_rfid:
            return {
                "success": False,
                "message": f"RFID card is already assigned to {existing_rfid['name']} ({existing_rfid['roll_no']}).",
            }

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        query = """
            INSERT INTO students (roll_no, name, email, department, semester, section, rfid_uid, active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
        """
        try:
            student_id = self.db.insert(
                query,
                (roll_no, name, email, department, semester, section, rfid_uid, created_at),
            )
            return {
                "success": True,
                "message": f"Student '{name}' registered successfully.",
                "student_id": student_id,
            }
        except Exception as e:
            return {"success": False, "message": f"Database error: {str(e)}"}

    def update_student(
        self,
        student_id: int,
        name: str,
        roll_no: str,
        email: str,
        rfid_uid: str,
        department: str = "",
        semester: str = "",
        section: str = "",
    ) -> Dict[str, Any]:
        """Update existing student details."""
        name = name.strip()
        roll_no = roll_no.strip()
        email = email.strip()
        rfid_uid = normalize_rfid(rfid_uid)

        if not name or not roll_no or not rfid_uid:
            return {"success": False, "message": "Name, roll number, and RFID UID are required."}
        if not validate_email(email):
            return {"success": False, "message": "Invalid email address format."}

        # Verify uniqueness excluding this student
        existing_roll = self.db.fetchone(
            "SELECT id FROM students WHERE roll_no = ? AND id != ?", (roll_no, student_id)
        )
        if existing_roll:
            return {"success": False, "message": f"Roll number '{roll_no}' is used by another student."}

        existing_rfid = self.db.fetchone(
            "SELECT id FROM students WHERE rfid_uid = ? AND id != ?", (rfid_uid, student_id)
        )
        if existing_rfid:
            return {"success": False, "message": "RFID card is already assigned to another student."}

        query = """
            UPDATE students
            SET name = ?, roll_no = ?, email = ?, department = ?, semester = ?, section = ?, rfid_uid = ?
            WHERE id = ?
        """
        self.db.execute(
            query, (name, roll_no, email, department, semester, section, rfid_uid, student_id)
        )
        return {"success": True, "message": "Student details updated successfully."}

    def disable_student(self, student_id: int) -> Dict[str, Any]:
        """Soft-disables student so historical attendance is preserved."""
        self.db.execute("UPDATE students SET active = 0 WHERE id = ?", (student_id,))
        return {"success": True, "message": "Student disabled successfully."}

    def enable_student(self, student_id: int) -> Dict[str, Any]:
        """Re-enables a disabled student."""
        self.db.execute("UPDATE students SET active = 1 WHERE id = ?", (student_id,))
        return {"success": True, "message": "Student re-enabled successfully."}

    def get_student_by_rfid(self, rfid_uid: str) -> Optional[Dict[str, Any]]:
        """Look up student by RFID UID (normalizes input)."""
        normalized = normalize_rfid(rfid_uid)
        row = self.db.fetchone(
            "SELECT * FROM students WHERE rfid_uid = ?", (normalized,)
        )
        return dict(row) if row else None

    def get_student_by_roll(self, roll_no: str) -> Optional[Dict[str, Any]]:
        """Look up student by roll number."""
        row = self.db.fetchone(
            "SELECT * FROM students WHERE roll_no = ?", (roll_no.strip(),)
        )
        return dict(row) if row else None

    def get_student_by_id(self, student_id: int) -> Optional[Dict[str, Any]]:
        """Look up student by ID."""
        row = self.db.fetchone(
            "SELECT * FROM students WHERE id = ?", (student_id,)
        )
        return dict(row) if row else None

    def get_all_students(
        self, active_only: bool = False, search_query: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List students with optional search filter on name, roll_no, or RFID UID."""
        query = "SELECT * FROM students WHERE 1=1"
        params: List[Any] = []

        if active_only:
            query += " AND active = 1"

        if search_query and search_query.strip():
            term = f"%{search_query.strip()}%"
            query += " AND (name LIKE ? OR roll_no LIKE ? OR rfid_uid LIKE ? OR department LIKE ?)"
            params.extend([term, term, term, term])

        query += " ORDER BY roll_no ASC"
        rows = self.db.fetchall(query, tuple(params))
        return [dict(r) for r in rows]

    def get_active_student_count(self) -> int:
        """Return total active registered student count."""
        row = self.db.fetchone("SELECT COUNT(*) AS total FROM students WHERE active = 1")
        return row["total"] if row else 0


student_manager = StudentManager()
