"""
Students Page for Smart Classroom Attendance System.
Provides student enrollment with real hardware RFID card scanning, search, edit, and soft-disabling.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QDialog, QFormLayout, QMessageBox, QFrame
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from students.student_manager import student_manager, normalize_rfid
from serial.serial_manager import serial_manager


class StudentFormDialog(QDialog):
    """Dialog for registering or editing student records with real RFID scan capture."""

    def __init__(self, student_data=None, parent=None):
        super().__init__(parent)
        self.student_data = student_data
        self.is_edit = student_data is not None
        self.setWindowTitle("Edit Student" if self.is_edit else "Enroll New Student (Scan Card)")
        self.setMinimumWidth(480)
        self.setStyleSheet("""
            QDialog {
                background-color: #0f172a;
                color: #f8fafc;
            }
            QLabel {
                color: #cbd5e1;
                font-weight: 500;
            }
            QLineEdit {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 8px 12px;
                color: #f8fafc;
            }
            QLineEdit:focus {
                border-color: #3b82f6;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Student Registration Details" if not self.is_edit else "Update Student Details")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #38bdf8;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        self.input_name = QLineEdit()
        self.input_roll = QLineEdit()
        self.input_email = QLineEdit()
        self.input_dept = QLineEdit()
        self.input_sem = QLineEdit()
        self.input_sec = QLineEdit()
        self.input_rfid = QLineEdit()

        form.addRow("Student Name *:", self.input_name)
        form.addRow("Roll Number *:", self.input_roll)
        form.addRow("Email Address *:", self.input_email)
        form.addRow("Department:", self.input_dept)
        form.addRow("Semester:", self.input_sem)
        form.addRow("Section:", self.input_sec)

        # RFID Scan Row with Scan Button
        rfid_row = QHBoxLayout()
        rfid_row.addWidget(self.input_rfid)
        self.btn_scan = QPushButton("Scan Card")
        self.btn_scan.setStyleSheet("""
            QPushButton {
                background-color: #8b5cf6;
                color: white;
                font-weight: 600;
                padding: 8px 14px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #7c3aed; }
        """)
        self.btn_scan.clicked.connect(self.request_rfid_scan)
        rfid_row.addWidget(self.btn_scan)

        form.addRow("RFID UID *:", rfid_row)
        layout.addLayout(form)

        # Instruction label
        self.lbl_status = QLabel("Ready. You can type UID or click 'Scan Card' to scan a real tag on Arduino.")
        self.lbl_status.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(self.lbl_status)

        # Action Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #e2e8f0;
                padding: 8px 16px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_save = QPushButton("Save Student")
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: 600;
                padding: 8px 18px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        self.btn_save.clicked.connect(self.save_student)

        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.btn_save)
        layout.addLayout(btn_layout)

        # Connect serial scan signal
        serial_manager.entry_scanned.connect(self.on_rfid_scanned)
        serial_manager.exit_scanned.connect(self.on_rfid_scanned)

        if self.is_edit:
            self.populate_data()

    def populate_data(self):
        s = self.student_data
        self.input_name.setText(s.get("name", ""))
        self.input_roll.setText(s.get("roll_no", ""))
        self.input_email.setText(s.get("email", ""))
        self.input_dept.setText(s.get("department", ""))
        self.input_sem.setText(s.get("semester", ""))
        self.input_sec.setText(s.get("section", ""))
        self.input_rfid.setText(s.get("rfid_uid", ""))

    def request_rfid_scan(self):
        if not serial_manager.is_connected():
            QMessageBox.warning(self, "Hardware Not Connected", "Arduino is disconnected. Connect Arduino via USB to scan real RFID cards.")
            return

        serial_manager.send_register()
        self.lbl_status.setText("Awaiting scan on Arduino reader... Tap card now.")
        self.lbl_status.setStyleSheet("color: #f59e0b; font-weight: 600;")

    def on_rfid_scanned(self, uid: str):
        norm = normalize_rfid(uid)
        self.input_rfid.setText(norm)
        self.lbl_status.setText(f"RFID Captured: {norm}")
        self.lbl_status.setStyleSheet("color: #22c55e; font-weight: 600;")
        # Send confirmation feedback to Arduino
        serial_manager.send_green()
        serial_manager.send_display("CARD CAPTURED", norm, "")

    def save_student(self):
        name = self.input_name.text().strip()
        roll = self.input_roll.text().strip()
        email = self.input_email.text().strip()
        dept = self.input_dept.text().strip()
        sem = self.input_sem.text().strip()
        sec = self.input_sec.text().strip()
        rfid = normalize_rfid(self.input_rfid.text())

        if self.is_edit:
            res = student_manager.update_student(
                self.student_data["id"], name, roll, email, rfid, dept, sem, sec
            )
        else:
            res = student_manager.add_student(
                name, roll, email, rfid, dept, sem, sec
            )

        if res["success"]:
            # Reset Arduino screen to ready
            serial_manager.send_ready()
            self.accept()
        else:
            QMessageBox.warning(self, "Validation Error", res["message"])

    def closeEvent(self, event):
        serial_manager.send_ready()
        super().closeEvent(event)


class StudentsPage(QWidget):
    """Students catalog page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header
        top_bar = QHBoxLayout()
        header_text = QVBoxLayout()
        title = QLabel("Student Management")
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #f8fafc;")
        subtitle = QLabel("Register students and associate physical RFID card UIDs")
        subtitle.setStyleSheet("font-size: 13px; color: #64748b;")
        header_text.addWidget(title)
        header_text.addWidget(subtitle)
        top_bar.addLayout(header_text)
        top_bar.addStretch()

        self.btn_add = QPushButton("+ Add Student (Ctrl+N)")
        self.btn_add.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: 600;
                padding: 10px 18px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        self.btn_add.clicked.connect(self.open_add_dialog)
        top_bar.addWidget(self.btn_add)
        layout.addLayout(top_bar)

        # Search Bar & Action Controls
        filter_bar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by Name, Roll Number, or RFID UID...")
        self.search_input.setStyleSheet("""
            QLineEdit {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 8px 14px;
                color: #f8fafc;
                font-size: 13px;
            }
        """)
        self.search_input.textChanged.connect(self.load_students)
        filter_bar.addWidget(self.search_input)

        self.btn_edit = QPushButton("Edit Selected")
        self.btn_edit.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #f8fafc;
                padding: 8px 14px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_edit.clicked.connect(self.open_edit_dialog)
        filter_bar.addWidget(self.btn_edit)

        self.btn_toggle_active = QPushButton("Enable / Disable")
        self.btn_toggle_active.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #f8fafc;
                padding: 8px 14px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_toggle_active.clicked.connect(self.toggle_student_status)
        filter_bar.addWidget(self.btn_toggle_active)

        layout.addLayout(filter_bar)

        # Students Table
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "ID", "ROLL NO", "NAME", "EMAIL", "DEPT", "SEM", "RFID UID", "STATUS"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
                gridline-color: #334155;
                color: #e2e8f0;
                font-size: 13px;
            }
            QHeaderView::section {
                background-color: #0f172a;
                color: #94a3b8;
                font-weight: 600;
                padding: 8px;
                border: none;
                border-bottom: 2px solid #334155;
            }
        """)
        layout.addWidget(self.table)
        self.load_students()

    def load_students(self):
        query = self.search_input.text().strip()
        students = student_manager.get_all_students(search_query=query)

        self.table.setRowCount(0)
        for row_idx, s in enumerate(students):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(str(s["id"])))
            self.table.setItem(row_idx, 1, QTableWidgetItem(s["roll_no"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(s["name"]))
            self.table.setItem(row_idx, 3, QTableWidgetItem(s["email"]))
            self.table.setItem(row_idx, 4, QTableWidgetItem(s.get("department", "")))
            self.table.setItem(row_idx, 5, QTableWidgetItem(s.get("semester", "")))
            self.table.setItem(row_idx, 6, QTableWidgetItem(s["rfid_uid"]))

            is_active = bool(s.get("active", 1))
            status_item = QTableWidgetItem("Active" if is_active else "Disabled")
            status_item.setForeground(QColor("#22c55e" if is_active else "#ef4444"))
            self.table.setItem(row_idx, 7, status_item)

    def get_selected_student(self):
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        row = selected_rows[0].row()
        student_id = int(self.table.item(row, 0).text())
        return student_manager.get_student_by_id(student_id)

    def open_add_dialog(self):
        dialog = StudentFormDialog(parent=self)
        if dialog.exec() == QDialog.Accepted:
            self.load_students()

    def open_edit_dialog(self):
        student = self.get_selected_student()
        if not student:
            QMessageBox.information(self, "Selection Required", "Please select a student from the table to edit.")
            return
        dialog = StudentFormDialog(student_data=student, parent=self)
        if dialog.exec() == QDialog.Accepted:
            self.load_students()

    def toggle_student_status(self):
        student = self.get_selected_student()
        if not student:
            QMessageBox.information(self, "Selection Required", "Please select a student from the table.")
            return

        if student.get("active", 1):
            student_manager.disable_student(student["id"])
        else:
            student_manager.enable_student(student["id"])
        self.load_students()
