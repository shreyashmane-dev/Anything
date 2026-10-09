"""
Attendance Page for Smart Classroom Attendance System.
Handles session initialization, active session tracking, live roster updates,
and session finalization with automatic absent calculation.
"""

from datetime import datetime, timedelta
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QDialog,
    QFormLayout, QLineEdit, QSpinBox, QMessageBox, QFrame
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from attendance.session_manager import session_manager
from attendance.attendance_manager import attendance_manager
from reports.report_manager import report_manager
from email.email_manager import email_manager
from serial.serial_manager import serial_manager


class StartSessionDialog(QDialog):
    """Dialog to initiate a new classroom attendance session."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Start Attendance Session")
        self.setMinimumWidth(440)
        self.setStyleSheet("""
            QDialog { background-color: #0f172a; color: #f8fafc; }
            QLabel { color: #cbd5e1; font-weight: 500; }
            QLineEdit, QSpinBox {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 8px 12px;
                color: #f8fafc;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("New Attendance Session")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #38bdf8;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        now = datetime.now()
        end_time_default = (now + timedelta(hours=1)).strftime("%H:%M")

        self.input_subject = QLineEdit()
        self.input_subject.setPlaceholderText("e.g. Computer Networks")

        self.input_faculty = QLineEdit()
        self.input_faculty.setPlaceholderText("e.g. Professor XYZ")

        self.input_room = QLineEdit()
        self.input_room.setPlaceholderText("e.g. CSE Lab 2")

        self.input_start = QLineEdit(now.strftime("%H:%M"))
        self.input_end = QLineEdit(end_time_default)

        self.spin_late = QSpinBox()
        self.spin_late.setRange(1, 60)
        self.spin_late.setValue(10)

        form.addRow("Subject Name *:", self.input_subject)
        form.addRow("Faculty Name *:", self.input_faculty)
        form.addRow("Room / Hall *:", self.input_room)
        form.addRow("Start Time (HH:MM):", self.input_start)
        form.addRow("Expected End Time (HH:MM):", self.input_end)
        form.addRow("Late Threshold (mins):", self.spin_late)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setStyleSheet("""
            QPushButton { background-color: #334155; color: #e2e8f0; padding: 8px 16px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #475569; }
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_start = QPushButton("Start Session")
        btn_start.setStyleSheet("""
            QPushButton { background-color: #2563eb; color: white; font-weight: 600; padding: 8px 18px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        btn_start.clicked.connect(self.start_session)

        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_start)
        layout.addLayout(btn_layout)

    def start_session(self):
        subj = self.input_subject.text().strip()
        fac = self.input_faculty.text().strip()
        room = self.input_room.text().strip()
        st = self.input_start.text().strip()
        et = self.input_end.text().strip()
        late_th = self.spin_late.value()

        if not subj or not fac or not room:
            QMessageBox.warning(self, "Validation Error", "Subject, Faculty, and Room are required.")
            return

        res = session_manager.create_session(
            subject=subj,
            faculty=fac,
            room=room,
            start_time=st,
            expected_end_time=et,
            late_threshold=late_th,
        )

        if res["success"]:
            # Command Arduino OLED
            serial_manager.send_display(subj[:18], "SESSION ACTIVE", f"Room: {room}")
            self.accept()
        else:
            QMessageBox.warning(self, "Error", res["message"])


class AttendancePage(QWidget):
    """Attendance session monitoring and management page."""

    session_changed = Signal()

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
        title = QLabel("Live Attendance Roster")
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #f8fafc;")
        subtitle = QLabel("Active session roll call, check-in, check-out, and duration calculations")
        subtitle.setStyleSheet("font-size: 13px; color: #64748b;")
        header_text.addWidget(title)
        header_text.addWidget(subtitle)
        top_bar.addLayout(header_text)
        top_bar.addStretch()

        self.btn_start = QPushButton("Start Attendance (Ctrl+S)")
        self.btn_start.setStyleSheet("""
            QPushButton { background-color: #2563eb; color: white; font-weight: 600; padding: 10px 18px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #1d4ed8; }
            QPushButton:disabled { background-color: #475569; color: #94a3b8; }
        """)
        self.btn_start.clicked.connect(self.open_start_dialog)

        self.btn_end = QPushButton("End Attendance (Ctrl+E)")
        self.btn_end.setStyleSheet("""
            QPushButton { background-color: #dc2626; color: white; font-weight: 600; padding: 10px 18px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #b91c1c; }
            QPushButton:disabled { background-color: #475569; color: #94a3b8; }
        """)
        self.btn_end.clicked.connect(self.confirm_end_session)

        top_bar.addWidget(self.btn_start)
        top_bar.addWidget(self.btn_end)
        layout.addLayout(top_bar)

        # Session Detail Card
        self.session_box = QFrame()
        self.session_box.setStyleSheet("""
            QFrame {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 12px;
            }
        """)
        box_layout = QHBoxLayout(self.session_box)
        self.lbl_details = QLabel("No active attendance session.")
        self.lbl_details.setStyleSheet("color: #94a3b8; font-size: 13px;")
        box_layout.addWidget(self.lbl_details)
        layout.addWidget(self.session_box)

        # Roster Table
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "ROLL NO", "STUDENT NAME", "DEPT", "ENTRY TIME", "EXIT TIME",
            "STATUS", "LATE (MINS)", "EARLY EXIT (MINS)"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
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

        self.refresh_session_state()

    def refresh_session_state(self):
        active = session_manager.get_active_session()
        if active:
            txt = (
                f"Active Session: {active['subject']} | Faculty: {active['faculty']} | "
                f"Room: {active['room']} | Date: {active['session_date']} | "
                f"Window: {active['start_time']} - {active['expected_end_time']}"
            )
            self.lbl_details.setText(txt)
            self.lbl_details.setStyleSheet("color: #38bdf8; font-weight: 600; font-size: 13px;")
            self.btn_start.setEnabled(False)
            self.btn_end.setEnabled(True)
            self.load_active_records(active["id"])
        else:
            self.lbl_details.setText("No active session in progress. Press 'Start Attendance' to begin scanning.")
            self.lbl_details.setStyleSheet("color: #94a3b8; font-size: 13px;")
            self.btn_start.setEnabled(True)
            self.btn_end.setEnabled(False)
            self.table.setRowCount(0)

    def load_active_records(self, session_id: int):
        records = attendance_manager.get_live_records(session_id)
        self.table.setRowCount(0)
        for row_idx, r in enumerate(records):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(r["roll_no"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(r["name"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(r.get("department", "")))
            self.table.setItem(row_idx, 3, QTableWidgetItem(r["entry_time"] or "N/A"))
            self.table.setItem(row_idx, 4, QTableWidgetItem(r["exit_time"] or "--"))

            status_item = QTableWidgetItem(r["status"])
            if r["status"] in ("PRESENT", "PRESENT_AND_EXITED"):
                status_item.setForeground(QColor("#22c55e"))
            elif r["status"] == "LATE":
                status_item.setForeground(QColor("#f59e0b"))
            elif r["status"] == "EARLY_EXIT":
                status_item.setForeground(QColor("#a855f7"))
            elif r["status"] == "ABSENT":
                status_item.setForeground(QColor("#ef4444"))

            self.table.setItem(row_idx, 5, status_item)
            self.table.setItem(row_idx, 6, QTableWidgetItem(str(r["late_minutes"])))
            self.table.setItem(row_idx, 7, QTableWidgetItem(str(r["early_exit_minutes"])))

    def open_start_dialog(self):
        dialog = StartSessionDialog(parent=self)
        if dialog.exec() == QDialog.Accepted:
            self.refresh_session_state()
            self.session_changed.emit()

    def confirm_end_session(self):
        active = session_manager.get_active_session()
        if not active:
            return

        reply = QMessageBox.question(
            self,
            "End Attendance Confirmation",
            f"Are you sure you want to end the session for '{active['subject']}'?\n\n"
            "This will mark all active students who haven't scanned as ABSENT.",
            QMessageBox.Yes | QMessageBox.No,
        )

        if reply == QMessageBox.Yes:
            res = attendance_manager.end_attendance_session(active["id"])
            if res["success"]:
                summary = res["summary"]
                summary_msg = (
                    f"Session ended successfully!\n\n"
                    f"Total Students: {summary['total_students']}\n"
                    f"Present: {summary['present']}\n"
                    f"Absent: {summary['absent']}\n"
                    f"Late: {summary['late']}\n"
                    f"Early Exits: {summary['early_exit']}\n"
                    f"Still Inside: {summary['inside']}\n"
                    f"Attendance: {summary['attendance_percentage']}%\n\n"
                    "Would you like to export the CSV report and send notification emails now?"
                )

                post_reply = QMessageBox.question(
                    self,
                    "Session Finalized",
                    summary_msg,
                    QMessageBox.Yes | QMessageBox.No,
                )

                if post_reply == QMessageBox.Yes:
                    # 1. Export CSV
                    csv_res = report_manager.export_session_to_csv(active["id"])
                    # 2. Dispatch Emails
                    email_manager.send_all_absence_emails_for_session(active["id"])
                    email_manager.send_faculty_summary_email(active, summary)

                    QMessageBox.information(
                        self,
                        "Export & Email Dispatched",
                        f"CSV Report saved to: {csv_res.get('filename', '')}\n"
                        f"Absence & Faculty emails queued for delivery.",
                    )

                # Reset Arduino display
                serial_manager.send_ready()
                self.refresh_session_state()
                self.session_changed.emit()
