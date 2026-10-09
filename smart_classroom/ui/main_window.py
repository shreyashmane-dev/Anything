"""
Main Application Window for Smart Classroom Attendance System.
Coordinates PySide6 views, global keyboard shortcuts, hardware signal routing,
and live status indicators.
"""

from datetime import datetime
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton,
    QStackedWidget, QLabel, QFrame, QMessageBox
)
from PySide6.QtCore import Qt, QTimer, QKeyCombination
from PySide6.QtGui import QKeySequence, QShortcut, QColor

from database.database import db
from serial.serial_manager import serial_manager
from attendance.session_manager import session_manager
from attendance.attendance_manager import attendance_manager
from students.student_manager import student_manager

from ui.dashboard import DashboardPage
from ui.students_page import StudentsPage
from ui.attendance_page import AttendancePage
from ui.reports_page import ReportsPage
from ui.emergency_page import EmergencyPage
from ui.email_logs_page import EmailLogsPage
from ui.settings_page import SettingsPage
from web.server import notify_web_clients_event, notify_web_clients_session


class MainWindow(QMainWindow):
    """Root application window with sidebar navigation, hardware dispatch, and keyboard shortcuts."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Classroom Attendance & Emergency Management System")
        self.resize(1280, 800)
        self.setMinimumSize(1024, 680)

        # Initialize SQLite database
        db.init_db()

        self.init_ui()
        self.setup_shortcuts()
        self.setup_serial_listeners()

        # Digital Clock Timer
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)

        # Refresh dashboard metrics timer
        self.sync_timer = QTimer(self)
        self.sync_timer.timeout.connect(self.sync_active_metrics)
        self.sync_timer.start(3000)

        # Initial Auto-Connect attempt to Arduino
        QTimer.singleShot(600, self.auto_connect_arduino)

    def init_ui(self):
        # Global Dark Theme stylesheet
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0b0f19;
            }
            QWidget {
                color: #f8fafc;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            }
        """)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. LEFT SIDEBAR
        sidebar = QFrame()
        sidebar.setFixedWidth(240)
        sidebar.setStyleSheet("""
            QFrame {
                background-color: #0f172a;
                border-right: 1px solid #1e293b;
            }
        """)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(14, 20, 14, 20)
        sidebar_layout.setSpacing(6)

        # Brand / Title in Sidebar
        brand_box = QVBoxLayout()
        lbl_app = QLabel("SMART CLASSROOM")
        lbl_app.setStyleSheet("font-size: 16px; font-weight: 800; color: #38bdf8; letter-spacing: 0.5px;")
        lbl_sub = QLabel("Attendance • Presence • Safety")
        lbl_sub.setStyleSheet("font-size: 11px; font-weight: 600; color: #64748b; letter-spacing: 0.5px;")
        brand_box.addWidget(lbl_app)
        brand_box.addWidget(lbl_sub)
        sidebar_layout.addLayout(brand_box)
        sidebar_layout.addSpacing(20)

        # Navigation Buttons
        self.nav_buttons = []
        self.btn_nav_dash = self._create_nav_button("Dashboard (F1)", 0)
        self.btn_nav_students = self._create_nav_button("Students (F2)", 1)
        self.btn_nav_attendance = self._create_nav_button("Attendance (F3)", 2)
        self.btn_nav_reports = self._create_nav_button("Reports (F4)", 3)
        self.btn_nav_emergency = self._create_nav_button("Emergency (F5)", 4)
        self.btn_nav_emails = self._create_nav_button("Email Logs", 5)
        self.btn_nav_settings = self._create_nav_button("Settings (F6)", 6)

        sidebar_layout.addWidget(self.btn_nav_dash)
        sidebar_layout.addWidget(self.btn_nav_students)
        sidebar_layout.addWidget(self.btn_nav_attendance)
        sidebar_layout.addWidget(self.btn_nav_reports)
        sidebar_layout.addWidget(self.btn_nav_emergency)
        sidebar_layout.addWidget(self.btn_nav_emails)
        sidebar_layout.addWidget(self.btn_nav_settings)

        sidebar_layout.addStretch()

        # Hardware connection badge at bottom of sidebar
        self.lbl_hw_sidebar = QLabel("Arduino: Detecting...")
        self.lbl_hw_sidebar.setStyleSheet("color: #64748b; font-size: 11px; padding: 6px;")
        sidebar_layout.addWidget(self.lbl_hw_sidebar)

        root_layout.addWidget(sidebar)

        # 2. MAIN CONTENT AREA (TOP STATUS BAR + STACKED PAGES)
        content_container = QWidget()
        content_layout = QVBoxLayout(content_container)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # TOP BAR
        top_bar = QFrame()
        top_bar.setFixedHeight(54)
        top_bar.setStyleSheet("""
            QFrame {
                background-color: #0f172a;
                border-bottom: 1px solid #1e293b;
                padding: 0 20px;
            }
        """)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(20, 0, 20, 0)
        top_layout.setSpacing(14)

        # Status Pills
        self.pill_hardware = QLabel("ARDUINO DISCONNECTED")
        self.pill_hardware.setStyleSheet("""
            background-color: #450a0a;
            color: #ef4444;
            font-size: 11px;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 12px;
            border: 1px solid #7f1d1d;
        """)

        self.pill_session = QLabel("SESSION: NONE")
        self.pill_session.setStyleSheet("""
            background-color: #1e293b;
            color: #94a3b8;
            font-size: 11px;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 12px;
            border: 1px solid #334155;
        """)

        top_layout.addWidget(self.pill_hardware)
        top_layout.addWidget(self.pill_session)
        top_layout.addStretch()

        # Digital Clock
        self.lbl_clock = QLabel(datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))
        self.lbl_clock.setStyleSheet("color: #cbd5e1; font-size: 13px; font-weight: 600; font-family: Consolas, monospace;")
        top_layout.addWidget(self.lbl_clock)

        content_layout.addWidget(top_bar)

        # 3. STACKED PAGES
        self.stack = QStackedWidget()
        self.page_dashboard = DashboardPage()
        self.page_students = StudentsPage()
        self.page_attendance = AttendancePage()
        self.page_reports = ReportsPage()
        self.page_emergency = EmergencyPage()
        self.page_email_logs = EmailLogsPage()
        self.page_settings = SettingsPage()

        self.stack.addWidget(self.page_dashboard)    # 0
        self.stack.addWidget(self.page_students)     # 1
        self.stack.addWidget(self.page_attendance)   # 2
        self.stack.addWidget(self.page_reports)      # 3
        self.stack.addWidget(self.page_emergency)    # 4
        self.stack.addWidget(self.page_email_logs)   # 5
        self.stack.addWidget(self.page_settings)     # 6

        content_layout.addWidget(self.stack)
        root_layout.addWidget(content_container)

        # Connect Dashboard buttons
        self.page_dashboard.btn_start.clicked.connect(self.page_attendance.open_start_dialog)
        self.page_dashboard.btn_end.clicked.connect(self.page_attendance.confirm_end_session)
        self.page_attendance.session_changed.connect(self.sync_active_metrics)

        # Set default active navigation tab
        self.switch_page(0)

    def _create_nav_button(self, text: str, page_index: int) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #94a3b8;
                text-align: left;
                padding: 10px 14px;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 500;
                border: none;
            }
            QPushButton:hover {
                background-color: #1e293b;
                color: #f8fafc;
            }
            QPushButton:checked {
                background-color: #1e3a8a;
                color: #38bdf8;
                font-weight: 700;
            }
        """)
        btn.clicked.connect(lambda: self.switch_page(page_index))
        self.nav_buttons.append(btn)
        return btn

    def switch_page(self, index: int):
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)

        # Refresh page specific data on switch
        if index == 0:
            self.sync_active_metrics()
        elif index == 1:
            self.page_students.load_students()
        elif index == 2:
            self.page_attendance.refresh_session_state()
        elif index == 3:
            self.page_reports.load_report_data()
        elif index == 4:
            self.page_emergency.refresh_unaccounted()
        elif index == 5:
            self.page_email_logs.load_logs()

    def setup_shortcuts(self):
        """Global Function Key shortcuts as specified in Section 24."""
        QShortcut(QKeySequence("F1"), self, lambda: self.switch_page(0))
        QShortcut(QKeySequence("F2"), self, lambda: self.switch_page(1))
        QShortcut(QKeySequence("F3"), self, lambda: self.switch_page(2))
        QShortcut(QKeySequence("F4"), self, lambda: self.switch_page(3))
        QShortcut(QKeySequence("F5"), self, lambda: self.switch_page(4))
        QShortcut(QKeySequence("F6"), self, lambda: self.switch_page(6))

        QShortcut(QKeySequence("Ctrl+N"), self, self.page_students.open_add_dialog)
        QShortcut(QKeySequence("Ctrl+S"), self, self.page_attendance.open_start_dialog)
        QShortcut(QKeySequence("Ctrl+E"), self, self.page_attendance.confirm_end_session)

    def setup_serial_listeners(self):
        """Routes real Arduino events directly to attendance processors and OLED dispatch."""
        serial_manager.connected.connect(self.on_arduino_connected)
        serial_manager.disconnected.connect(self.on_arduino_disconnected)
        serial_manager.entry_scanned.connect(self.handle_rfid_entry)
        serial_manager.exit_scanned.connect(self.handle_rfid_exit)

    def auto_connect_arduino(self):
        """Auto-detects and connects Arduino UNO on startup."""
        port = serial_manager.auto_detect_arduino_port()
        if port:
            serial_manager.connect(port=port, baud=115200)

    def on_arduino_connected(self, port_name: str):
        self.pill_hardware.setText(f"ARDUINO CONNECTED: {port_name}")
        self.pill_hardware.setStyleSheet("""
            background-color: #052e16;
            color: #22c55e;
            font-size: 11px;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 12px;
            border: 1px solid #166534;
        """)
        self.lbl_hw_sidebar.setText(f"Connected: {port_name} (115200)")
        self.lbl_hw_sidebar.setStyleSheet("color: #22c55e; font-size: 11px; padding: 6px;")

    def on_arduino_disconnected(self):
        self.pill_hardware.setText("ARDUINO DISCONNECTED")
        self.pill_hardware.setStyleSheet("""
            background-color: #450a0a;
            color: #ef4444;
            font-size: 11px;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 12px;
            border: 1px solid #7f1d1d;
        """)
        self.lbl_hw_sidebar.setText("Arduino: Disconnected")
        self.lbl_hw_sidebar.setStyleSheet("color: #ef4444; font-size: 11px; padding: 6px;")

    def handle_rfid_entry(self, uid: str):
        """Processes real ENTRY scan from RC522 Reader 1 (D10)."""
        res = attendance_manager.process_entry(uid)
        time_str = res["timestamp"]

        if res["success"]:
            student = res["student"]
            status = res["status"]

            # Visual & sound feedback on Arduino
            serial_manager.send_green()
            serial_manager.send_beep()

            if status == "PRESENT":
                serial_manager.send_display("WELCOME!", student["name"], "PRESENT")
            else:  # LATE
                serial_manager.send_display(student["name"], "LATE", res["entry_time"])

            # Add to dashboard live feed
            self.page_dashboard.add_live_event(
                time_str, "ENTRY", student["roll_no"], student["name"], status
            )
            notify_web_clients_event({
                "time": time_str,
                "direction": "ENTRY",
                "roll_no": student["roll_no"],
                "name": student["name"],
                "status": status,
            })
        else:
            code = res.get("code")
            student = res.get("student")

            serial_manager.send_red()

            if code == "ALREADY_INSIDE":
                serial_manager.send_display("ALREADY INSIDE", student["name"], "")
                self.page_dashboard.add_live_event(
                    time_str, "ENTRY", student["roll_no"], student["name"], "ALREADY INSIDE"
                )
            elif code == "ALREADY_MARKED":
                serial_manager.send_display("ALREADY MARKED", student["name"], "")
                self.page_dashboard.add_live_event(
                    time_str, "ENTRY", student["roll_no"], student["name"], "ALREADY MARKED"
                )
            elif code == "UNKNOWN_CARD":
                serial_manager.send_display("ACCESS DENIED", "Unknown Card", "Not Registered")
                self.page_dashboard.add_live_event(
                    time_str, "ENTRY", "--", "Unknown Tag", "ACCESS DENIED"
                )
            elif code == "NO_ACTIVE_SESSION":
                serial_manager.send_display("NO ACTIVE SESSION", "Start Session", "On Laptop")
                self.page_dashboard.add_live_event(
                    time_str, "ENTRY", "--", "--", "NO ACTIVE SESSION"
                )

        self.sync_active_metrics()

    def handle_rfid_exit(self, uid: str):
        """Processes real EXIT scan from RC522 Reader 2 (D4)."""
        res = attendance_manager.process_exit(uid)
        time_str = res["timestamp"]

        if res["success"]:
            student = res["student"]
            serial_manager.send_green()
            serial_manager.send_beep()
            serial_manager.send_display("GOODBYE", student["name"], "EXIT RECORDED")

            self.page_dashboard.add_live_event(
                time_str, "EXIT", student["roll_no"], student["name"], res["status"]
            )
            notify_web_clients_event({
                "time": time_str,
                "direction": "EXIT",
                "roll_no": student["roll_no"],
                "name": student["name"],
                "status": res["status"],
            })
        else:
            code = res.get("code")
            student = res.get("student")
            serial_manager.send_red()

            if code == "INVALID_EXIT":
                name = student["name"] if student else "Unregistered"
                serial_manager.send_display("INVALID EXIT", name, "No Entry Record")
                self.page_dashboard.add_live_event(
                    time_str, "EXIT", student["roll_no"] if student else "--", name, "INVALID EXIT"
                )
            elif code == "ALREADY_EXITED":
                serial_manager.send_display("ALREADY EXITED", student["name"], "")
                self.page_dashboard.add_live_event(
                    time_str, "EXIT", student["roll_no"], student["name"], "ALREADY EXITED"
                )
            elif code == "UNKNOWN_CARD":
                serial_manager.send_display("ACCESS DENIED", "Unknown Card", "Not Registered")
                self.page_dashboard.add_live_event(
                    time_str, "EXIT", "--", "Unknown Tag", "ACCESS DENIED"
                )
            elif code == "NO_ACTIVE_SESSION":
                serial_manager.send_display("NO ACTIVE SESSION", "Start Session", "On Laptop")

        self.sync_active_metrics()

    def sync_active_metrics(self):
        """Syncs all KPI cards on the dashboard and top status bar with SQLite data."""
        active = session_manager.get_active_session()
        total_registered = student_manager.get_active_student_count()

        if active:
            self.pill_session.setText(f"SESSION: {active['subject']} ({active['room']})")
            self.pill_session.setStyleSheet("""
                background-color: #0c4a6e;
                color: #38bdf8;
                font-size: 11px;
                font-weight: 700;
                padding: 4px 10px;
                border-radius: 12px;
                border: 1px solid #0284c7;
            """)
            self.page_dashboard.update_session_banner(active)

            summary = attendance_manager.get_session_summary(active["id"])
            metrics_dict = {
                "total": total_registered,
                "present": summary["present"],
                "absent": summary["absent"],
                "late": summary["late"],
                "inside": summary["inside"],
                "exited": summary["exited"],
            }
            self.page_dashboard.update_metrics(
                total=total_registered,
                present=summary["present"],
                absent=summary["absent"],
                late=summary["late"],
                inside=summary["inside"],
                exited=summary["exited"],
            )
            notify_web_clients_session(active, metrics_dict)
            # If on Attendance page, refresh roster table as well
            if self.stack.currentIndex() == 2:
                self.page_attendance.load_active_records(active["id"])
        else:
            self.pill_session.setText("SESSION: NONE")
            self.pill_session.setStyleSheet("""
                background-color: #1e293b;
                color: #94a3b8;
                font-size: 11px;
                font-weight: 700;
                padding: 4px 10px;
                border-radius: 12px;
                border: 1px solid #334155;
            """)
            self.page_dashboard.update_session_banner(None)
            self.page_dashboard.update_metrics(
                total=total_registered,
                present=0,
                absent=0,
                late=0,
                inside=0,
                exited=0,
            )
            notify_web_clients_session(None, {"total": total_registered, "present": 0, "absent": 0, "late": 0, "inside": 0, "exited": 0})

    def update_clock(self):
        self.lbl_clock.setText(datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))

    def closeEvent(self, event):
        """Cleanly close hardware serial worker before shutdown."""
        serial_manager.disconnect()
        event.accept()
