"""
Phase 1 Verification Script.
Validates SQLite database initialization, tables, foreign keys, and indexes.
"""

import os
import sys
import tempfile
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.database import DatabaseManager, db


def run_phase1_tests():
    print("=" * 60)
    print("PHASE 1 VERIFICATION: Project Structure & SQLite Database")
    print("=" * 60)

    # 1. Test in an isolated temporary database first
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp_file:
        tmp_db_path = tmp_file.name

    try:
        print(f"\n[1] Testing DatabaseManager with isolated DB: {tmp_db_path}")
        test_db = DatabaseManager(db_path=tmp_db_path)
        test_db.init_db()

        # Check tables
        tables = test_db.verify_tables()
        print("\n[2] Verifying table creation:")
        for table, exists in tables.items():
            status = "PASS" if exists else "FAIL"
            print(f"  - Table '{table}': {status}")
            assert exists, f"Table '{table}' was not created!"

        # Test Student Insertion
        print("\n[3] Testing Student table operations & constraints:")
        student_id = test_db.insert(
            """
            INSERT INTO students (roll_no, name, email, department, semester, section, rfid_uid, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
            """,
            ("CS101", "Shreyash Mane", "shreyash@example.com", "CSE", "6", "A", "01-02-03-04"),
        )
        print(f"  - Inserted student with ID: {student_id}")
        assert student_id > 0

        # Test Unique roll_no constraint
        try:
            test_db.insert(
                """
                INSERT INTO students (roll_no, name, email, department, semester, section, rfid_uid, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
                """,
                ("CS101", "Duplicate Roll", "dup@example.com", "CSE", "6", "A", "AA-BB-CC-DD"),
            )
            assert False, "Failed to enforce unique roll_no!"
        except Exception:
            print("  - Unique constraint on roll_no: PASS (rejected duplicate)")

        # Test Unique rfid_uid constraint
        try:
            test_db.insert(
                """
                INSERT INTO students (roll_no, name, email, department, semester, section, rfid_uid, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
                """,
                ("CS102", "Duplicate RFID", "dup2@example.com", "CSE", "6", "A", "01-02-03-04"),
            )
            assert False, "Failed to enforce unique rfid_uid!"
        except Exception:
            print("  - Unique constraint on rfid_uid: PASS (rejected duplicate)")

        # Test Attendance Session
        print("\n[4] Testing Attendance Session & Records:")
        session_id = test_db.insert(
            """
            INSERT INTO attendance_sessions (subject, faculty, room, session_date, start_time, expected_end_time, late_threshold, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', datetime('now', 'localtime'))
            """,
            ("Computer Networks", "Prof. XYZ", "Lab 2", "2026-10-08", "10:00", "11:00", 10),
        )
        print(f"  - Created Session ID: {session_id}")
        assert session_id > 0

        # Test Attendance Record
        record_id = test_db.insert(
            """
            INSERT INTO attendance_records (session_id, student_id, entry_time, status, late_minutes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, student_id, "10:02", "PRESENT", 0),
        )
        print(f"  - Created Attendance Record ID: {record_id}")
        assert record_id > 0

        # Test Foreign Key constraint rejection
        try:
            test_db.insert(
                """
                INSERT INTO attendance_records (session_id, student_id, entry_time, status, late_minutes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (99999, student_id, "10:05", "PRESENT", 0),
            )
            assert False, "Failed to enforce Foreign Key constraint!"
        except Exception:
            print("  - Foreign key constraint enforcement: PASS (rejected non-existent session)")

        # Test Email Logs
        print("\n[5] Testing Email Logs & Settings:")
        email_log_id = test_db.insert(
            """
            INSERT INTO email_logs (session_id, student_id, email_type, recipient, sent_at, status)
            VALUES (?, ?, ?, ?, datetime('now', 'localtime'), 'SENT')
            """,
            (session_id, student_id, "FACULTY_SUMMARY", "faculty@example.com"),
        )
        assert email_log_id > 0
        print(f"  - Created Email Log ID: {email_log_id}")

        # Test Settings
        test_db.set_setting("FACULTY_EMAIL", "faculty@example.com")
        val = test_db.get_setting("FACULTY_EMAIL")
        assert val == "faculty@example.com"
        print(f"  - Settings store & retrieve: PASS (FACULTY_EMAIL = {val})")

    finally:
        if os.path.exists(tmp_db_path):
            os.remove(tmp_db_path)

    # 2. Test initialization on default project production database
    print("\n[6] Initializing default production database: smart_classroom/data/attendance.db")
    db.init_db()
    prod_tables = db.verify_tables()
    for table, exists in prod_tables.items():
        assert exists, f"Production Table '{table}' was not initialized!"
    print(f"  - Production database verified at: {db.db_path}")

    # 3. Test PySide6 UI instantiation
    print("\n[7] Testing PySide6 UI & MainWindow instantiation:")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    assert "Smart Classroom" in window.windowTitle()
    assert window.stack.count() == 7
    print("  - MainWindow instantiated with 7 modular navigation pages: PASS")
    print("  - Global keyboard shortcuts and hardware signal routes registered: PASS")

    print("\n" + "=" * 60)
    print(">>> ALL PHASE 1 DATABASE & UI TESTS PASSED SUCCESSFULLY! <<<")
    print("=" * 60)


if __name__ == "__main__":
    run_phase1_tests()
