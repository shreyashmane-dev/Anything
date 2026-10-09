"""
Live Attendance & Email Workflow Demonstration.
Demonstrates:
1. Enrolling students
2. Starting an attendance session
3. Recording attendance
4. Ending session & automatic absent calculation
5. Generating Excel (.xlsx) report
6. Dispatching Absence Alert and Faculty Summary Report via Brevo from shreyash9552@gmail.com.
"""

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.database import db
from students.student_manager import student_manager
from attendance.session_manager import session_manager
from attendance.attendance_manager import attendance_manager
from reports.report_manager import report_manager
from email.email_manager import email_manager


def run_demo():
    print("=" * 70)
    print("LIVE ATTENDANCE WORKFLOW DEMO & BREVO EMAIL DISPATCH")
    print("=" * 70)

    # 1. Clear previous demo data
    print("\n[1] Preparing Clean Database Environment:")
    db.execute("DELETE FROM attendance_records")
    db.execute("DELETE FROM attendance_sessions")
    db.execute("DELETE FROM students")
    db.execute("DELETE FROM email_logs")
    print("  - Cleared historical records and logs: OK")

    # 2. Register Students
    print("\n[2] Registering Enrolled Students:")
    res_s1 = student_manager.add_student(
        name="Shreyash Mane",
        roll_no="42",
        email="shreyashmane649@gmail.com",
        rfid_uid="01-02-03-04",
        department="Computer Science",
        semester="6",
        section="A",
    )
    print(f"  - Student 1: Shreyash Mane (Roll 42, shreyashmane649@gmail.com) -> {res_s1['message']}")

    res_s2 = student_manager.add_student(
        name="Anos Voldigoad",
        roll_no="01",
        email="anosvoldigoadw1@gmail.com",
        rfid_uid="11-22-33-44",
        department="Computer Science",
        semester="6",
        section="A",
    )
    print(f"  - Student 2: Anos Voldigoad (Roll 01, anosvoldigoadw1@gmail.com) -> {res_s2['message']}")

    # 3. Start Attendance Session
    print("\n[3] Starting Classroom Attendance Session:")
    now = datetime.now()
    start_time = (now - timedelta(minutes=5)).strftime("%H:%M")
    end_time = (now + timedelta(minutes=55)).strftime("%H:%M")

    sess_res = session_manager.create_session(
        subject="Computer Networks",
        faculty="Prof. Anos",
        room="CSE Lab 2",
        start_time=start_time,
        expected_end_time=end_time,
        late_threshold=10,
    )
    session_id = sess_res["session_id"]
    active_session = session_manager.get_session_by_id(session_id)
    print(f"  - Session Started: '{active_session['subject']}' by {active_session['faculty']} (ID: {session_id})")

    # 4. Student 1 Scans Entry Card (Shreyash Mane)
    print("\n[4] Processing Real Entry RFID Scan:")
    entry_res = attendance_manager.process_entry("01-02-03-04")
    print(f"  - RFID Scanned: 01-02-03-04 -> Student: {entry_res['student']['name']}")
    print(f"  - Status Assigned: {entry_res['status']} at {entry_res['entry_time']}")

    # Note: Student 2 (Anos) does NOT scan card (remains absent)

    # 5. End Attendance Session
    print("\n[5] Teacher Finalizes Session (End Attendance):")
    end_res = attendance_manager.end_attendance_session(session_id)
    summary = end_res["summary"]
    print("  - Session Closed. Final Attendance Statistics:")
    print(f"    * Total Students      : {summary['total_students']}")
    print(f"    * Present             : {summary['present']}")
    print(f"    * Absent (Calculated) : {summary['absent']}")
    print(f"    * Late                : {summary['late']}")
    print(f"    * Attendance Rate     : {summary['attendance_percentage']}%")

    # 6. Export Excel (.xlsx) Report
    print("\n[6] Generating Official Excel Report (.xlsx):")
    excel_res = report_manager.export_session_to_excel(session_id)
    print(f"  - Generated: {excel_res['filename']}")
    print(f"  - Saved to : {excel_res['file_path']}")

    # 7. Send Emails via Brevo (Sender: shreyash9552@gmail.com)
    print("\n[7] Dispatching Transactional Emails via Brevo:")
    print(f"  - Verified Sender: {email_manager.get_config()['sender_email']} ({email_manager.get_config()['sender_name']})")

    # A) Send Absence Alert to Absent Student (anosvoldigoadw1@gmail.com)
    absent_student = student_manager.get_student_by_roll("01")
    print(f"\n  -> [Email 1/2] Sending ABSENCE ALERT to: {absent_student['email']} ({absent_student['name']})...")
    email_res_absent = email_manager.send_absence_email(active_session, absent_student)
    print(f"     Result: {email_res_absent}")

    # B) Send Faculty Attendance Summary Report to Teacher (anosvoldigoadw1@gmail.com)
    teacher_email = "anosvoldigoadw1@gmail.com"
    print(f"\n  -> [Email 2/3] Sending FACULTY SUMMARY REPORT to Teacher: {teacher_email}...")
    email_res_faculty = email_manager.send_faculty_summary_email(
        active_session, summary, faculty_email_override=teacher_email
    )
    print(f"     Result: {email_res_faculty}")

    # C) Send Faculty Summary Report Copy to Shreyash Mane (shreyashmane649@gmail.com)
    print(f"\n  -> [Email 3/3] Sending Summary Report Copy to: shreyashmane649@gmail.com...")
    email_res_copy = email_manager.send_faculty_summary_email(
        active_session, summary, faculty_email_override="shreyashmane649@gmail.com"
    )
    print(f"     Result: {email_res_copy}")

    # 8. Check Email Logs in Database
    print("\n[8] SQLite Email Delivery Audit Logs:")
    logs = email_manager.get_email_logs()
    for l in logs:
        print(f"  - ID: {l['id']} | To: {l['recipient']} | Type: {l['email_type']} | Status: {l['status']} | Time: {l['sent_at']}")

    print("\n" + "=" * 70)
    print(">>> DEMO COMPLETED SUCCESSFULLY! CHECK BOTH GMAIL INBOXES! <<<")
    print("=" * 70)


if __name__ == "__main__":
    run_demo()
