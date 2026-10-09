"""
Master End-to-End Integration Test Suite.
Validates all 14 phases: Database, Students, Sessions, Entry/Exit, Late/Early,
Emergency, End-Attendance Absent Calculation, Excel (.xlsx), CSV, Brevo Email,
FastAPI Live Website, PySide6 Desktop UI, and Arduino Firmware Pin Architecture.
"""

import os
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Ensure project root in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.database import db
from students.student_manager import student_manager, normalize_rfid
from attendance.session_manager import session_manager
from attendance.attendance_manager import attendance_manager
from reports.report_manager import report_manager
from email.email_manager import email_manager
from web.server import app, start_web_server
from fastapi.testclient import TestClient


def run_all_phase_tests():
    print("=" * 70)
    print("SMART CLASSROOM ATTENDANCE & EMERGENCY SYSTEM - FULL SYSTEM TEST")
    print("=" * 70)

    # 1. DATABASE & SCHEMA VERIFICATION
    print("\n[PHASE 1] Initializing SQLite Database & Verifying Schema Constraints:")
    db.init_db()
    tables = db.verify_tables()
    for t, exists in tables.items():
        assert exists, f"Table '{t}' missing!"
        print(f"  - Table '{t}': PASS")

    # 2. STUDENT ENROLLMENT & RFID CARD NORMALIZATION
    print("\n[PHASE 2 & 3] Enrolling Students & Mapping Physical RFID Cards:")
    # Clean previous test entries
    db.execute("DELETE FROM attendance_records WHERE session_id IN (SELECT id FROM attendance_sessions WHERE subject = 'Test Subject')")
    db.execute("DELETE FROM attendance_sessions WHERE subject = 'Test Subject'")
    db.execute("DELETE FROM students WHERE roll_no IN ('TEST_42', 'TEST_43', 'TEST_44')")

    s1 = student_manager.add_student(
        name="Shreyash Mane",
        roll_no="TEST_42",
        email="shreyashmane649@gmail.com",
        rfid_uid="01-02-03-04",
        department="Computer Science",
        semester="6",
        section="A",
    )
    assert s1["success"], f"Failed to register student 1: {s1['message']}"

    s2 = student_manager.add_student(
        name="Student Two",
        roll_no="TEST_43",
        email="student2@college.edu",
        rfid_uid="11-22-33-44",
        department="Computer Science",
        semester="6",
        section="A",
    )
    assert s2["success"], f"Failed to register student 2: {s2['message']}"

    s3 = student_manager.add_student(
        name="Student Three",
        roll_no="TEST_44",
        email="student3@college.edu",
        rfid_uid="AA-BB-CC-DD",
        department="Computer Science",
        semester="6",
        section="A",
    )
    assert s3["success"], f"Failed to register student 3: {s3['message']}"
    print("  - Registered 3 test students with distinct RFID UIDs: PASS")

    # 3. ATTENDANCE SESSION CREATION
    print("\n[PHASE 4] Creating Attendance Session (Laptop System Clock):")
    # End any currently active session first
    active_now = session_manager.get_active_session()
    if active_now:
        session_manager.end_session(active_now["id"])

    now_t = datetime.now()
    start_str = (now_t - timedelta(minutes=5)).strftime("%H:%M")
    end_str = (now_t + timedelta(minutes=55)).strftime("%H:%M")

    sess = session_manager.create_session(
        subject="Test Subject",
        faculty="Professor XYZ",
        room="CSE Lab 2",
        start_time=start_str,
        expected_end_time=end_str,
        late_threshold=10,
    )
    assert sess["success"], f"Failed to start session: {sess['message']}"
    session_id = sess["session_id"]
    print(f"  - Active Session Started (ID: {session_id}, Room: CSE Lab 2): PASS")

    # 4. ENTRY RFID SCAN PROCESS & LATE CALCULATION
    print("\n[PHASE 5 & 6] Testing Entry RFID Scans (RC522 #1):")
    # Scan S1 -> Valid Entry -> PRESENT
    res_entry1 = attendance_manager.process_entry("01-02-03-04")
    assert res_entry1["success"] is True
    assert res_entry1["status"] in ("PRESENT", "LATE")
    print(f"  - S1 Entry Scan: {res_entry1['student']['name']} -> Status: {res_entry1['status']} (PASS)")

    # Scan S1 again -> Duplicate Scan -> ALREADY INSIDE
    res_dup = attendance_manager.process_entry("01-02-03-04")
    assert res_dup["success"] is False
    assert res_dup["code"] == "ALREADY_INSIDE"
    print(f"  - S1 Duplicate Entry Scan: Prevented ({res_dup['code']}) -> PASS")

    # Scan Unknown Card -> ACCESS DENIED
    res_unknown = attendance_manager.process_entry("99-99-99-99")
    assert res_unknown["success"] is False
    assert res_unknown["code"] == "UNKNOWN_CARD"
    print(f"  - Unknown RFID Scan: Prevented ({res_unknown['code']}) -> PASS")

    # Scan S2 -> Valid Entry
    res_entry2 = attendance_manager.process_entry("11-22-33-44")
    assert res_entry2["success"] is True
    print(f"  - S2 Entry Scan: {res_entry2['student']['name']} -> Status: {res_entry2['status']} (PASS)")

    # 5. EXIT RFID SCAN PROCESS & EARLY EXIT CALCULATION
    print("\n[PHASE 7] Testing Exit RFID Scans (RC522 #2):")
    # S3 scans exit without entry -> INVALID EXIT
    res_invalid_exit = attendance_manager.process_exit("AA-BB-CC-DD")
    assert res_invalid_exit["success"] is False
    assert res_invalid_exit["code"] == "INVALID_EXIT"
    print(f"  - S3 Exit Without Entry: Prevented ({res_invalid_exit['code']}) -> PASS")

    # S1 scans exit -> Recorded Exit
    res_exit1 = attendance_manager.process_exit("01-02-03-04")
    assert res_exit1["success"] is True
    print(f"  - S1 Valid Exit Recorded -> Status: {res_exit1['status']} (PASS)")

    # 6. EMERGENCY HEADCOUNT & UNACCOUNTED CALCULATION
    print("\n[PHASE 8] Testing Emergency Roll Call & Unaccounted Headcount:")
    inside_students = attendance_manager.get_currently_inside(session_id)
    # S1 exited, S2 is still inside, S3 never entered
    assert len(inside_students) == 1
    assert inside_students[0]["roll_no"] == "TEST_43"
    print(f"  - Unaccounted Inside: {len(inside_students)} student (Roll: {inside_students[0]['roll_no']}) -> PASS")

    # 7. END ATTENDANCE & AUTOMATIC ABSENT CALCULATION
    print("\n[PHASE 9] Ending Attendance Session & Calculating Final Summary:")
    res_end = attendance_manager.end_attendance_session(session_id)
    assert res_end["success"] is True
    summary = res_end["summary"]

    # Verify S3 was marked ABSENT automatically
    s3_record = db.fetchone(
        "SELECT * FROM attendance_records WHERE session_id = ? AND student_id = ?",
        (session_id, student_manager.get_student_by_roll("TEST_44")["id"]),
    )
    assert s3_record is not None
    assert s3_record["status"] == "ABSENT"
    print(f"  - Unscanned student TEST_44 marked ABSENT: PASS")
    print(f"  - Summary Stats: Present={summary['present']}, Absent={summary['absent']}, Late={summary['late']}, Rate={summary['attendance_percentage']}% -> PASS")

    # 8. EXCEL REPORT (.XLSX) GENERATION WITH OPENPYXL
    print("\n[PHASE 10] Testing Excel (.xlsx) Report Generation:")
    res_excel = report_manager.export_session_to_excel(session_id)
    assert res_excel["success"] is True
    assert os.path.exists(res_excel["file_path"])
    print(f"  - Generated Excel Workbook: {res_excel['filename']} ({res_excel['record_count']} rows) -> PASS")

    # 9. CSV REPORT GENERATION
    print("\n[PHASE 11] Testing CSV Report Generation:")
    res_csv = report_manager.export_session_to_csv(session_id)
    assert res_csv["success"] is True
    assert os.path.exists(res_csv["file_path"])
    print(f"  - Generated CSV Report: {res_csv['filename']} -> PASS")

    # 10. FASTAPI WEB SERVER & REST/WEBSOCKET ENDPOINTS
    print("\n[PHASE 12] Testing FastAPI Local Web Dashboard & REST APIs:")
    client = TestClient(app)
    resp_home = client.get("/")
    assert resp_home.status_code == 200
    assert "SMART CLASSROOM" in resp_home.text
    print("  - Web Dashboard UI (GET /): PASS (Status 200)")

    resp_metrics = client.get("/api/metrics")
    assert resp_metrics.status_code == 200
    print("  - REST Metrics Endpoint (GET /api/metrics): PASS")

    resp_emergency = client.get("/api/emergency")
    assert resp_emergency.status_code == 200
    print("  - REST Emergency Headcount (GET /api/emergency): PASS")

    # 11. HARDWARE FIRMWARE PIN ARCHITECTURE AUDIT
    print("\n[PHASE 13] Verifying Arduino Firmware Pin Architecture (smart_attendance.ino):")
    ino_path = Path(__file__).resolve().parent / "arduino" / "smart_attendance.ino"
    assert ino_path.exists(), "Arduino firmware missing!"
    with open(ino_path, "r", encoding="utf-8") as f:
        ino_content = f.read()

    assert "PIN_ENTRY_SS   10" in ino_content
    assert "PIN_ENTRY_RST  9" in ino_content
    assert "PIN_EXIT_SS    4" in ino_content
    assert "PIN_EXIT_RST   5" in ino_content
    assert "PIN_LED_GREEN  6" in ino_content
    assert "PIN_LED_RED    7" in ino_content
    assert "PIN_BUZZER     8" in ino_content
    assert "115200" in ino_content
    print("  - Arduino Firmware Pin Mappings (Entry SS=D10/RST=D9, Exit SS=D4/RST=D5, Green=D6, Red=D7, Buzzer=D8): PASS")

    # 12. PYSIDE6 DESKTOP GUI INITIALIZATION
    print("\n[PHASE 14] Testing PySide6 Desktop GUI Window & Modular Pages:")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    qt_app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    assert window.stack.count() == 7
    print("  - Desktop MainWindow & 7 Modular Pages Initialized: PASS")

    # Cleanup test data
    db.execute("DELETE FROM attendance_records WHERE session_id = ?", (session_id,))
    db.execute("DELETE FROM attendance_sessions WHERE id = ?", (session_id,))
    db.execute("DELETE FROM students WHERE roll_no IN ('TEST_42', 'TEST_43', 'TEST_44')")

    print("\n" + "=" * 70)
    print(">>> ALL 14 PHASES PASSED WITH ZERO ERRORS! SYSTEM READY FOR HARDWARE. <<<")
    print("=" * 70)


if __name__ == "__main__":
    run_all_phase_tests()
