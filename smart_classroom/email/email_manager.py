"""
Email Manager for Smart Classroom Attendance System.
Handles Brevo (Sendinblue) Transactional Email API, duplicate prevention,
absence alerts, faculty summaries, and persistent email logging.
"""

import os
import requests
from datetime import datetime
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
from database.database import db

load_dotenv()


class EmailManager:
    """Dispatches transactional emails via Brevo API with logging and duplicate prevention."""

    API_URL = "https://api.brevo.com/v3/smtp/email"

    def __init__(self, database_manager=None):
        self.db = database_manager or db

    def get_config(self) -> Dict[str, str]:
        """Fetch Brevo configuration from settings table, falling back to environment variables."""
        api_key = self.db.get_setting("BREVO_API_KEY") or os.getenv("BREVO_API_KEY", "")
        sender_email = self.db.get_setting("BREVO_SENDER_EMAIL") or os.getenv("BREVO_SENDER_EMAIL", "")
        sender_name = self.db.get_setting("BREVO_SENDER_NAME") or os.getenv("BREVO_SENDER_NAME", "Smart Classroom Attendance")
        faculty_email = self.db.get_setting("FACULTY_EMAIL") or os.getenv("FACULTY_EMAIL", "")

        return {
            "api_key": api_key.strip(),
            "sender_email": sender_email.strip(),
            "sender_name": sender_name.strip(),
            "faculty_email": faculty_email.strip(),
        }

    def _send_smtp_relay(
        self,
        to_email: str,
        to_name: str,
        subject: str,
        html_content: str,
        text_content: str,
    ) -> Dict[str, Any]:
        """Dispatch email using Brevo SMTP relay (smtp-relay.brevo.com:587) with TLS."""
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        config = self.get_config()
        smtp_server = os.getenv("BREVO_SMTP_SERVER", "smtp-relay.brevo.com")
        smtp_port = int(os.getenv("BREVO_SMTP_PORT", 587))
        smtp_login = os.getenv("BREVO_SMTP_LOGIN", "bd4fa0001@smtp-brevo.com")
        smtp_password = config["api_key"]
        sender_email = config["sender_email"]
        sender_name = config["sender_name"]

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{sender_name} <{sender_email}>"
            msg["To"] = f"{to_name} <{to_email}>"

            part1 = MIMEText(text_content, "plain", "utf-8")
            part2 = MIMEText(html_content, "html", "utf-8")
            msg.attach(part1)
            msg.attach(part2)

            with smtplib.SMTP(smtp_server, smtp_port, timeout=12) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_login, smtp_password)
                server.sendmail(sender_email, [to_email], msg.as_string())

            return {"success": True, "method": "SMTP"}
        except Exception as e:
            return {"success": False, "error": f"Brevo SMTP Relay error: {str(e)}"}

    def _send_brevo_request(
        self,
        to_email: str,
        to_name: str,
        subject: str,
        html_content: str,
        text_content: str,
    ) -> Dict[str, Any]:
        """Hybrid dispatch: uses SMTP relay for xsmtpsib- keys and REST API for xkeysib- keys."""
        config = self.get_config()
        api_key = config["api_key"]
        sender_email = config["sender_email"]
        sender_name = config["sender_name"]

        if not api_key:
            return {"success": False, "error": "BREVO_API_KEY is not configured."}
        if not sender_email:
            return {"success": False, "error": "BREVO_SENDER_EMAIL is not configured."}

        # If key is an SMTP key (starts with xsmtpsib-), route directly via SMTP relay
        if api_key.startswith("xsmtpsib-"):
            return self._send_smtp_relay(to_email, to_name, subject, html_content, text_content)

        headers = {
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        payload = {
            "sender": {"name": sender_name, "email": sender_email},
            "to": [{"email": to_email, "name": to_name}],
            "subject": subject,
            "htmlContent": html_content,
            "textContent": text_content,
        }

        try:
            response = requests.post(self.API_URL, json=payload, headers=headers, timeout=10)
            if 200 <= response.status_code < 300:
                return {"success": True, "data": response.json() if response.text else {}}
            else:
                # Fallback to SMTP relay if REST API returns key error
                fallback = self._send_smtp_relay(to_email, to_name, subject, html_content, text_content)
                if fallback["success"]:
                    return fallback
                return {
                    "success": False,
                    "error": f"Brevo HTTP {response.status_code}: {response.text}",
                }
        except Exception as e:
            # Fallback to SMTP relay
            fallback = self._send_smtp_relay(to_email, to_name, subject, html_content, text_content)
            if fallback["success"]:
                return fallback
            return {"success": False, "error": f"Network error: {str(e)}"}

    def log_email(
        self,
        session_id: Optional[int],
        student_id: Optional[int],
        email_type: str,
        recipient: str,
        status: str,
        error_message: Optional[str] = None,
    ) -> int:
        """Record email dispatch status in SQLite email_logs table."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        query = """
            INSERT INTO email_logs (session_id, student_id, email_type, recipient, sent_at, status, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        return self.db.insert(
            query,
            (session_id, student_id, email_type, recipient, now_str, status, error_message),
        )

    def is_already_sent(self, session_id: int, student_id: int, email_type: str) -> bool:
        """Prevent duplicate email sends for same session + student + email_type."""
        row = self.db.fetchone(
            """
            SELECT id FROM email_logs 
            WHERE session_id = ? AND student_id = ? AND email_type = ? AND status = 'SENT'
            """,
            (session_id, student_id, email_type),
        )
        return row is not None

    def send_absence_email(self, session: Dict[str, Any], student: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sends an absence notification to an individual absent student.
        Prevents duplicate delivery.
        """
        session_id = session["id"]
        student_id = student["id"]
        recipient = student["email"]

        if self.is_already_sent(session_id, student_id, "ABSENT_ALERT"):
            return {
                "success": False,
                "skipped": True,
                "message": f"Absence email already sent to {recipient} for this session.",
            }

        subject = f"Attendance Alert - ABSENT - {session['subject']} - {session['session_date']}"

        text_body = f"""Dear {student['name']},

You were marked ABSENT for:

Subject: {session['subject']}
Date: {session['session_date']}
Room: {session['room']}

If this is incorrect, please contact the faculty.

Regards,
Smart Classroom Attendance System
"""

        html_body = f"""
        <div style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <h2 style="color: #c0392b;">Attendance Alert - ABSENT</h2>
            <p>Dear <strong>{student['name']}</strong>,</p>
            <p>You were marked <strong>ABSENT</strong> for today's lecture:</p>
            <table style="border-collapse: collapse; margin: 15px 0;">
                <tr><td style="padding: 4px 12px; font-weight: bold;">Subject:</td><td>{session['subject']}</td></tr>
                <tr><td style="padding: 4px 12px; font-weight: bold;">Date:</td><td>{session['session_date']}</td></tr>
                <tr><td style="padding: 4px 12px; font-weight: bold;">Room:</td><td>{session['room']}</td></tr>
            </table>
            <p style="color: #7f8c8d; font-size: 0.9em;">If you believe this is an error, please consult your course instructor.</p>
            <hr style="border: 0; border-top: 1px solid #eee; margin: 20px 0;">
            <p style="color: #95a5a6; font-size: 0.8em;">Smart Classroom Attendance System &copy; Automated Notification</p>
        </div>
        """

        res = self._send_brevo_request(
            to_email=recipient,
            to_name=student["name"],
            subject=subject,
            html_content=html_body,
            text_content=text_body,
        )

        status = "SENT" if res["success"] else "FAILED"
        err_msg = None if res["success"] else res.get("error")
        self.log_email(session_id, student_id, "ABSENT_ALERT", recipient, status, err_msg)

        return {
            "success": res["success"],
            "recipient": recipient,
            "status": status,
            "error": err_msg,
        }

    def send_faculty_summary_email(
        self,
        session: Dict[str, Any],
        summary: Dict[str, Any],
        faculty_email_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Sends complete attendance summary report to the faculty member.
        """
        config = self.get_config()
        recipient = faculty_email_override or config["faculty_email"]
        session_id = session["id"]

        if not recipient:
            return {"success": False, "error": "Faculty email is not configured."}

        subject = f"Attendance Report - {session['subject']} - {session['session_date']}"

        records = summary.get("records", [])

        # Build category breakdowns
        present_lines = []
        absent_lines = []
        late_lines = []
        early_lines = []

        for r in records:
            st = r["status"]
            if st in ("PRESENT", "PRESENT_AND_EXITED"):
                present_lines.append(f"{r['roll_no']} - {r['name']} - {r['entry_time'] or 'N/A'}")
            elif st == "LATE":
                late_lines.append(f"{r['roll_no']} - {r['name']} - {r['entry_time']} ({r['late_minutes']} mins late)")
            elif st == "EARLY_EXIT":
                early_lines.append(f"{r['roll_no']} - {r['name']} - Exit: {r['exit_time']} ({r['early_exit_minutes']} mins early)")
            elif st == "ABSENT":
                absent_lines.append(f"{r['roll_no']} - {r['name']} - {r['email']}")

        text_body = f"""Attendance Report - {session['subject']} - {session['session_date']}
Faculty: {session['faculty']} | Room: {session['room']}

Total Students: {summary['total_students']}
Present: {summary['present']}
Absent: {summary['absent']}
Late: {summary['late']}
Early Exit: {summary['early_exit']}
Currently Inside: {summary['inside']}
Attendance Percentage: {summary['attendance_percentage']}%

PRESENT:
{chr(10).join(present_lines) if present_lines else 'None'}

ABSENT:
{chr(10).join(absent_lines) if absent_lines else 'None'}

LATE:
{chr(10).join(late_lines) if late_lines else 'None'}

EARLY EXIT:
{chr(10).join(early_lines) if early_lines else 'None'}

Regards,
Smart Classroom Attendance System
"""

        # HTML formatted summary table
        html_body = f"""
        <div style="font-family: Arial, sans-serif; line-height: 1.5; color: #333;">
            <h2 style="color: #2c3e50;">Attendance Report: {session['subject']}</h2>
            <p><strong>Date:</strong> {session['session_date']} | <strong>Faculty:</strong> {session['faculty']} | <strong>Room:</strong> {session['room']}</p>
            
            <div style="background: #f8f9fa; border: 1px solid #e9ecef; border-radius: 6px; padding: 15px; margin: 15px 0;">
                <p><strong>Total Students:</strong> {summary['total_students']}</p>
                <p><strong>Present:</strong> <span style="color: green;">{summary['present']}</span></p>
                <p><strong>Absent:</strong> <span style="color: red;">{summary['absent']}</span></p>
                <p><strong>Late:</strong> <span style="color: orange;">{summary['late']}</span></p>
                <p><strong>Early Exit:</strong> {summary['early_exit']}</p>
                <p><strong>Attendance Percentage:</strong> <strong>{summary['attendance_percentage']}%</strong></p>
            </div>

            <h3 style="color: #27ae60;">PRESENT:</h3>
            <ul>{"".join(f"<li>{l}</li>" for l in present_lines) if present_lines else "<li>None</li>"}</ul>

            <h3 style="color: #c0392b;">ABSENT:</h3>
            <ul>{"".join(f"<li>{l}</li>" for l in absent_lines) if absent_lines else "<li>None</li>"}</ul>

            <h3 style="color: #d35400;">LATE:</h3>
            <ul>{"".join(f"<li>{l}</li>" for l in late_lines) if late_lines else "<li>None</li>"}</ul>

            <h3 style="color: #8e44ad;">EARLY EXIT:</h3>
            <ul>{"".join(f"<li>{l}</li>" for l in early_lines) if early_lines else "<li>None</li>"}</ul>

            <hr style="border: 0; border-top: 1px solid #eee; margin: 20px 0;">
            <p style="color: #95a5a6; font-size: 0.8em;">Smart Classroom Attendance System</p>
        </div>
        """

        res = self._send_brevo_request(
            to_email=recipient,
            to_name=session["faculty"],
            subject=subject,
            html_content=html_body,
            text_content=text_body,
        )

        status = "SENT" if res["success"] else "FAILED"
        err_msg = None if res["success"] else res.get("error")
        self.log_email(session_id, None, "FACULTY_SUMMARY", recipient, status, err_msg)

        return {
            "success": res["success"],
            "recipient": recipient,
            "status": status,
            "error": err_msg,
        }

    def send_all_absence_emails_for_session(self, session_id: int) -> Dict[str, Any]:
        """Iterates over all absent students for a session and sends notification emails."""
        session_row = self.db.fetchone(
            "SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)
        )
        if not session_row:
            return {"success": False, "message": "Session not found."}
        session = dict(session_row)

        absent_records = self.db.fetchall(
            """
            SELECT s.*
            FROM attendance_records ar
            JOIN students s ON ar.student_id = s.id
            WHERE ar.session_id = ? AND ar.status = 'ABSENT'
            """,
            (session_id,),
        )

        sent_count = 0
        failed_count = 0
        skipped_count = 0

        for r in absent_records:
            student = dict(r)
            res = self.send_absence_email(session, student)
            if res.get("skipped"):
                skipped_count += 1
            elif res.get("success"):
                sent_count += 1
            else:
                failed_count += 1

        return {
            "success": True,
            "total_absent": len(absent_records),
            "sent": sent_count,
            "failed": failed_count,
            "skipped": skipped_count,
        }

    def get_email_logs(self, limit: int = 150) -> List[Dict[str, Any]]:
        """Retrieve latest email delivery logs."""
        rows = self.db.fetchall(
            """
            SELECT el.*, s.name as student_name, s.roll_no
            FROM email_logs el
            LEFT JOIN students s ON el.student_id = s.id
            ORDER BY el.id DESC
            LIMIT ?
            """,
            (limit,),
        )
        return [dict(r) for r in rows]

    def retry_failed_emails(self) -> Dict[str, Any]:
        """Retries all emails marked as FAILED in email_logs."""
        failed = self.db.fetchall(
            "SELECT * FROM email_logs WHERE status = 'FAILED' ORDER BY id ASC"
        )
        if not failed:
            return {"success": True, "message": "No failed emails to retry.", "retried": 0}

        retried_count = 0
        succeeded_count = 0

        for item in failed:
            session_row = self.db.fetchone(
                "SELECT * FROM attendance_sessions WHERE id = ?", (item["session_id"],)
            )
            session = dict(session_row) if session_row else None
            student_row = self.db.fetchone(
                "SELECT * FROM students WHERE id = ?", (item["student_id"],)
            )
            student = dict(student_row) if student_row else None

            if item["email_type"] == "ABSENT_ALERT" and session and student:
                # Remove prior failed log or update it
                res = self.send_absence_email(session, student)
                retried_count += 1
                if res.get("success"):
                    succeeded_count += 1
            elif item["email_type"] == "FACULTY_SUMMARY" and session:
                from attendance.attendance_manager import attendance_manager
                summary = attendance_manager.get_session_summary(session["id"])
                res = self.send_faculty_summary_email(session, summary, item["recipient"])
                retried_count += 1
                if res.get("success"):
                    succeeded_count += 1

        return {
            "success": True,
            "retried": retried_count,
            "succeeded": succeeded_count,
            "message": f"Retried {retried_count} emails ({succeeded_count} succeeded).",
        }


email_manager = EmailManager()
