"""
Dashboard Page for Smart Classroom Attendance System.
Displays real-time KPI metrics, active session status, and live RFID event feed.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor


class MetricCard(QFrame):
    """Reusable metric indicator card with title, value, and accent color."""

    def __init__(self, title: str, value: str, accent_color: str, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: #1e293b;
                border-radius: 10px;
                border: 1px solid #334155;
                padding: 14px;
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setSpacing(4)
        layout.setContentsMargins(10, 10, 10, 10)

        self.title_label = QLabel(title.upper())
        self.title_label.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 600; letter-spacing: 0.5px;")

        self.value_label = QLabel(value)
        self.value_label.setStyleSheet(f"color: {accent_color}; font-size: 28px; font-weight: 700;")

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)

    def set_value(self, value: str):
        self.value_label.setText(str(value))


class DashboardPage(QWidget):
    """Main operational dashboard."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(20)

        # Header Title & Session Status Banner
        top_bar = QHBoxLayout()
        header_text = QVBoxLayout()
        self.title = QLabel("Classroom Operations Dashboard")
        self.title.setStyleSheet("font-size: 22px; font-weight: 700; color: #f8fafc;")
        self.subtitle = QLabel("Live RFID attendance tracking and room occupancy monitor")
        self.subtitle.setStyleSheet("font-size: 13px; color: #64748b;")
        header_text.addWidget(self.title)
        header_text.addWidget(self.subtitle)
        top_bar.addLayout(header_text)
        top_bar.addStretch()

        # Session Action Buttons
        self.btn_start = QPushButton("Start Attendance (Ctrl+S)")
        self.btn_start.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: 600;
                padding: 10px 18px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #1d4ed8; }
            QPushButton:disabled { background-color: #475569; color: #94a3b8; }
        """)

        self.btn_end = QPushButton("End Attendance (Ctrl+E)")
        self.btn_end.setStyleSheet("""
            QPushButton {
                background-color: #dc2626;
                color: white;
                font-weight: 600;
                padding: 10px 18px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #b91c1c; }
            QPushButton:disabled { background-color: #475569; color: #94a3b8; }
        """)
        self.btn_end.setEnabled(False)

        top_bar.addWidget(self.btn_start)
        top_bar.addWidget(self.btn_end)
        main_layout.addLayout(top_bar)

        # Metric Cards Grid
        metrics_layout = QHBoxLayout()
        metrics_layout.setSpacing(14)

        self.card_total = MetricCard("Total Registered", "0", "#38bdf8")
        self.card_present = MetricCard("Present", "0", "#22c55e")
        self.card_absent = MetricCard("Absent", "0", "#ef4444")
        self.card_late = MetricCard("Late", "0", "#f59e0b")
        self.card_inside = MetricCard("Currently Inside", "0", "#818cf8")
        self.card_exited = MetricCard("Exited", "0", "#cbd5e1")

        metrics_layout.addWidget(self.card_total)
        metrics_layout.addWidget(self.card_present)
        metrics_layout.addWidget(self.card_absent)
        metrics_layout.addWidget(self.card_late)
        metrics_layout.addWidget(self.card_inside)
        metrics_layout.addWidget(self.card_exited)
        main_layout.addLayout(metrics_layout)

        # Active Session Details Banner
        self.session_banner = QFrame()
        self.session_banner.setStyleSheet("""
            QFrame {
                background-color: #0f172a;
                border-radius: 8px;
                border-left: 4px solid #3b82f6;
                padding: 12px 16px;
            }
        """)
        banner_layout = QHBoxLayout(self.session_banner)
        self.lbl_session_info = QLabel("No active session in progress. Click 'Start Attendance' to begin.")
        self.lbl_session_info.setStyleSheet("color: #94a3b8; font-size: 13px; font-weight: 500;")
        banner_layout.addWidget(self.lbl_session_info)
        main_layout.addWidget(self.session_banner)

        # Live RFID Event Feed Table
        table_header = QLabel("LIVE ATTENDANCE FEED")
        table_header.setStyleSheet("color: #f1f5f9; font-size: 14px; font-weight: 700; margin-top: 10px;")
        main_layout.addWidget(table_header)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["TIME", "DIRECTION", "ROLL NO", "STUDENT NAME", "STATUS"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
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
            QTableWidget::item {
                padding: 8px;
            }
        """)
        main_layout.addWidget(self.table)

    def update_metrics(self, total: int, present: int, absent: int, late: int, inside: int, exited: int):
        """Update dashboard card numbers."""
        self.card_total.set_value(str(total))
        self.card_present.set_value(str(present))
        self.card_absent.set_value(str(absent))
        self.card_late.set_value(str(late))
        self.card_inside.set_value(str(inside))
        self.card_exited.set_value(str(exited))

    def update_session_banner(self, session_data):
        """Update session status strip."""
        if session_data:
            text = (
                f"ACTIVE SESSION:  Subject: {session_data['subject']}  |  "
                f"Faculty: {session_data['faculty']}  |  Room: {session_data['room']}  |  "
                f"Started: {session_data['start_time']}  |  Late After: {session_data['late_threshold']} mins"
            )
            self.lbl_session_info.setText(text)
            self.lbl_session_info.setStyleSheet("color: #38bdf8; font-size: 13px; font-weight: 600;")
            self.btn_start.setEnabled(False)
            self.btn_end.setEnabled(True)
        else:
            self.lbl_session_info.setText("No active session in progress. Click 'Start Attendance' to begin.")
            self.lbl_session_info.setStyleSheet("color: #94a3b8; font-size: 13px; font-weight: 500;")
            self.btn_start.setEnabled(True)
            self.btn_end.setEnabled(False)

    def add_live_event(self, time_str: str, direction: str, roll_no: str, name: str, status: str):
        """Prepend a new event to the top of the live event table."""
        self.table.insertRow(0)

        item_time = QTableWidgetItem(time_str)
        item_dir = QTableWidgetItem(direction)
        item_roll = QTableWidgetItem(roll_no)
        item_name = QTableWidgetItem(name)
        item_status = QTableWidgetItem(status)

        # Status badge coloring
        if status in ("PRESENT", "PRESENT_AND_EXITED"):
            item_status.setForeground(QColor("#22c55e"))
        elif status == "LATE":
            item_status.setForeground(QColor("#f59e0b"))
        elif status == "EARLY_EXIT":
            item_status.setForeground(QColor("#a855f7"))
        elif "DENIED" in status or "UNKNOWN" in status:
            item_status.setForeground(QColor("#ef4444"))

        if direction == "ENTRY":
            item_dir.setForeground(QColor("#38bdf8"))
        else:
            item_dir.setForeground(QColor("#fbbf24"))

        self.table.setItem(0, 0, item_time)
        self.table.setItem(0, 1, item_dir)
        self.table.setItem(0, 2, item_roll)
        self.table.setItem(0, 3, item_name)
        self.table.setItem(0, 4, item_status)

        # Keep maximum 100 rows in live view
        if self.table.rowCount() > 100:
            self.table.removeRow(self.table.rowCount() - 1)
