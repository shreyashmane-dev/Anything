"""
Session Manager for Smart Classroom Attendance System.
Handles attendance session creation, active session tracking, and termination.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from database.database import db


class SessionManager:
    """Manages classroom attendance sessions."""

    def __init__(self, database_manager=None):
        self.db = database_manager or db

    def create_session(
        self,
        subject: str,
        faculty: str,
        room: str,
        start_time: str,
        expected_end_time: str,
        late_threshold: int = 10,
        session_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a new attendance session.
        Ensures no other session is currently marked ACTIVE.
        """
        subject = subject.strip()
        faculty = faculty.strip()
        room = room.strip()

        if not subject or not faculty or not room:
            return {"success": False, "message": "Subject, faculty, and room are required."}

        active = self.get_active_session()
        if active:
            return {
                "success": False,
                "message": f"Another session '{active['subject']}' (ID: {active['id']}) is already active. Please end it first.",
            }

        if not session_date:
            session_date = datetime.now().strftime("%Y-%m-%d")

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        query = """
            INSERT INTO attendance_sessions (
                subject, faculty, room, session_date, start_time,
                expected_end_time, late_threshold, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?)
        """
        try:
            session_id = self.db.insert(
                query,
                (
                    subject,
                    faculty,
                    room,
                    session_date,
                    start_time,
                    expected_end_time,
                    int(late_threshold),
                    created_at,
                ),
            )
            return {
                "success": True,
                "message": f"Attendance session for '{subject}' started successfully.",
                "session_id": session_id,
            }
        except Exception as e:
            return {"success": False, "message": f"Failed to create session: {str(e)}"}

    def get_active_session(self) -> Optional[Dict[str, Any]]:
        """Retrieve the currently active attendance session if one exists."""
        row = self.db.fetchone(
            "SELECT * FROM attendance_sessions WHERE status = 'ACTIVE' ORDER BY id DESC LIMIT 1"
        )
        return dict(row) if row else None

    def end_session(self, session_id: int) -> Dict[str, Any]:
        """Mark an active session as COMPLETED."""
        count = self.db.execute(
            "UPDATE attendance_sessions SET status = 'COMPLETED' WHERE id = ?",
            (session_id,),
        )
        if count > 0:
            return {"success": True, "message": "Session marked as completed."}
        return {"success": False, "message": f"Session with ID {session_id} not found."}

    def get_session_by_id(self, session_id: int) -> Optional[Dict[str, Any]]:
        """Retrieve session details by ID."""
        row = self.db.fetchone(
            "SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)
        )
        return dict(row) if row else None

    def get_all_sessions(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Retrieve historical sessions ordered by most recent."""
        rows = self.db.fetchall(
            "SELECT * FROM attendance_sessions ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in rows]


session_manager = SessionManager()
