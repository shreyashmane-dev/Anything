"""
Phase 2 Verification Script: Student Registration UI & Management.
Validates student validation, RFID UID normalization, database constraints,
and PySide6 student registration dialogs.
"""

import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.database import db
from students.student_manager import student_manager, normalize_rfid, validate_email


def run_phase2_tests():
    print("=" * 60)
    print("PHASE 2 VERIFICATION: Student Registration & UI Management")
    print("=" * 60)

    # 1. Initialize clean database
    db.init_db()

    # 2. Test RFID normalization
    print("\n[1] Testing RFID UID Normalization:")
    assert normalize_rfid("01020304") == "01-02-03-04"
    assert normalize_rfid("01:02:03:04") == "01-02-03-04"
    assert normalize_rfid("01-02-03-04") == "01-02-03-04"
    assert normalize_rfid("aa:bb:cc:dd") == "AA-BB-CC-DD"
    print("  - RFID normalization: PASS")

    # 3. Test Email Validation
    print("\n[2] Testing Email Validation:")
    assert validate_email("shreyashmane649@gmail.com") is True
    assert validate_email("invalid-email") is False
    assert validate_email("test@domain") is False
    print("  - Email format validation: PASS")

    # 4. Clean previous test students if any
    db.execute("DELETE FROM students WHERE roll_no IN ('TEST01', 'TEST02', 'TEST03')")

    # 5. Add Student
    print("\n[3] Testing Student Registration:")
    res = student_manager.add_student(
        name="Shreyash Mane",
        roll_no="TEST01",
        email="shreyashmane649@gmail.com",
        rfid_uid="01-02-03-04",
        department="Computer Science",
        semester="6",
        section="A",
    )
    print(f"  - Add student result: {res['message']}")
    assert res["success"] is True
    s_id = res["student_id"]

    # 6. Test Duplicate Roll Number Rejection
    print("\n[4] Testing Unique Roll Number Enforcement:")
    dup_roll = student_manager.add_student(
        name="Another Student",
        roll_no="TEST01",
        email="another@gmail.com",
        rfid_uid="05-06-07-08",
    )
    assert dup_roll["success"] is False
    print(f"  - Duplicate roll rejected: PASS ({dup_roll['message']})")

    # 7. Test Duplicate RFID UID Rejection
    print("\n[5] Testing Unique RFID Card Enforcement:")
    dup_rfid = student_manager.add_student(
        name="Second Student",
        roll_no="TEST02",
        email="second@gmail.com",
        rfid_uid="01-02-03-04",  # Already assigned to TEST01
    )
    assert dup_rfid["success"] is False
    print(f"  - Duplicate RFID rejected: PASS ({dup_rfid['message']})")

    # 8. Test Search
    print("\n[6] Testing Student Search:")
    found = student_manager.get_all_students(search_query="Shreyash")
    assert len(found) >= 1
    assert found[0]["roll_no"] == "TEST01"
    print(f"  - Search by Name ('Shreyash'): PASS (found {found[0]['name']})")

    found_rfid = student_manager.get_student_by_rfid("01020304")
    assert found_rfid is not None
    assert found_rfid["roll_no"] == "TEST01"
    print(f"  - Lookup by unformatted RFID ('01020304'): PASS")

    # 9. Test Soft-Disable
    print("\n[7] Testing Soft-Disable:")
    student_manager.disable_student(s_id)
    disabled_s = student_manager.get_student_by_id(s_id)
    assert disabled_s["active"] == 0
    print("  - Student soft-disable: PASS (active = 0, record preserved)")

    # Re-enable
    student_manager.enable_student(s_id)
    enabled_s = student_manager.get_student_by_id(s_id)
    assert enabled_s["active"] == 1
    print("  - Student re-enable: PASS (active = 1)")

    # 10. Test PySide6 Student Registration UI instantiation
    print("\n[8] Testing PySide6 Student UI & Dialogs:")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from ui.students_page import StudentsPage, StudentFormDialog

    app = QApplication.instance() or QApplication(sys.argv)
    page = StudentsPage()
    assert page.table.columnCount() == 8
    print("  - StudentsPage table structure verified: PASS")

    dialog = StudentFormDialog(parent=page)
    assert dialog.windowTitle() == "Enroll New Student (Scan Card)"
    # Simulate RFID scan input via signal
    dialog.on_rfid_scanned("A1-B2-C3-D4")
    assert dialog.input_rfid.text() == "A1-B2-C3-D4"
    print("  - StudentFormDialog RFID scan capture verified: PASS")

    # Clean up test student
    db.execute("DELETE FROM students WHERE roll_no = 'TEST01'")

    print("\n" + "=" * 60)
    print(">>> ALL PHASE 2 STUDENT REGISTRATION TESTS PASSED! <<<")
    print("=" * 60)


if __name__ == "__main__":
    run_phase2_tests()
