"""
Reports Page for Smart Classroom Attendance System.
Enables query filtering across sessions, detailed attendance logs, and CSV file exports.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QFrame, QFileDialog
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from reports.report_manager import report_manager
from attendance.session_manager import session_manager


class ReportsPage(QWidget):
    """Reports analytics and export interface."""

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
        title = QLabel("Attendance Reports & Analytics")
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #f8fafc;")
        subtitle = QLabel("Filter historical attendance sessions, audit records, and export CSV spreadsheets")
        subtitle.setStyleSheet("font-size: 13px; color: #64748b;")
        header_text.addWidget(title)
        header_text.addWidget(subtitle)
        top_bar.addLayout(header_text)
        top_bar.addStretch()

        self.btn_export_csv = QPushButton("Export CSV")
        self.btn_export_csv.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: white;
                font-weight: 600;
                padding: 10px 14px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_export_csv.clicked.connect(self.export_csv)

        self.btn_export_excel = QPushButton("Export Excel (.xlsx)")
        self.btn_export_excel.setStyleSheet("""
            QPushButton {
                background-color: #059669;
                color: white;
                font-weight: 600;
                padding: 10px 18px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #047857; }
        """)
        self.btn_export_excel.clicked.connect(self.export_excel)

        top_bar.addWidget(self.btn_export_csv)
        top_bar.addWidget(self.btn_export_excel)
        layout.addLayout(top_bar)

        # Filter Controls
        filter_box = QFrame()
        filter_box.setStyleSheet("""
            QFrame {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 10px 14px;
            }
            QLineEdit {
                background-color: #0f172a;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 10px;
                color: #f8fafc;
            }
        """)
        filter_layout = QHBoxLayout(filter_box)

        self.input_date = QLineEdit()
        self.input_date.setPlaceholderText("Date (YYYY-MM-DD)")

        self.input_subject = QLineEdit()
        self.input_subject.setPlaceholderText("Filter Subject")

        self.input_faculty = QLineEdit()
        self.input_faculty.setPlaceholderText("Filter Faculty")

        self.input_room = QLineEdit()
        self.input_room.setPlaceholderText("Filter Room")

        btn_filter = QPushButton("Apply Filters")
        btn_filter.setStyleSheet("""
            QPushButton { background-color: #2563eb; color: white; padding: 6px 14px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        btn_filter.clicked.connect(self.load_report_data)

        btn_reset = QPushButton("Reset")
        btn_reset.setStyleSheet("""
            QPushButton { background-color: #475569; color: white; padding: 6px 12px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #64748b; }
        """)
        btn_reset.clicked.connect(self.reset_filters)

        filter_layout.addWidget(self.input_date)
        filter_layout.addWidget(self.input_subject)
        filter_layout.addWidget(self.input_faculty)
        filter_layout.addWidget(self.input_room)
        filter_layout.addWidget(btn_filter)
        filter_layout.addWidget(btn_reset)
        layout.addWidget(filter_box)

        # Stats summary row
        self.lbl_stats = QLabel("Records: 0 | Present: 0 | Absent: 0 | Late: 0 | Early Exit: 0 | Attendance Rate: 0.0%")
        self.lbl_stats.setStyleSheet("color: #38bdf8; font-weight: 600; font-size: 13px;")
        layout.addWidget(self.lbl_stats)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels([
            "DATE", "SUBJECT", "ROLL NO", "STUDENT NAME", "ENTRY", "EXIT", "STATUS", "LATE (MINS)", "EARLY (MINS)"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)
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

        self.current_records = []
        self.load_report_data()

    def reset_filters(self):
        self.input_date.clear()
        self.input_subject.clear()
        self.input_faculty.clear()
        self.input_room.clear()
        self.load_report_data()

    def load_report_data(self):
        d = self.input_date.text().strip() or None
        s = self.input_subject.text().strip() or None
        f = self.input_faculty.text().strip() or None
        r = self.input_room.text().strip() or None

        self.current_records = report_manager.get_filtered_records(
            date_filter=d, subject_filter=s, faculty_filter=f, room_filter=r
        )

        total = len(self.current_records)
        present = sum(1 for x in self.current_records if x["status"] in ("PRESENT", "PRESENT_AND_EXITED", "LATE", "EARLY_EXIT"))
        absent = sum(1 for x in self.current_records if x["status"] == "ABSENT")
        late = sum(1 for x in self.current_records if x["status"] == "LATE")
        early = sum(1 for x in self.current_records if x["status"] == "EARLY_EXIT")
        pct = round((present / total * 100), 1) if total > 0 else 0.0

        self.lbl_stats.setText(
            f"Records: {total} | Present: {present} | Absent: {absent} | Late: {late} | Early Exit: {early} | Attendance Rate: {pct}%"
        )

        self.table.setRowCount(0)
        for row_idx, item in enumerate(self.current_records):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(item["session_date"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(item["subject"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(item["roll_no"]))
            self.table.setItem(row_idx, 3, QTableWidgetItem(item["student_name"]))
            self.table.setItem(row_idx, 4, QTableWidgetItem(item["entry_time"] or "N/A"))
            self.table.setItem(row_idx, 5, QTableWidgetItem(item["exit_time"] or "--"))

            status_item = QTableWidgetItem(item["status"])
            if item["status"] in ("PRESENT", "PRESENT_AND_EXITED"):
                status_item.setForeground(QColor("#22c55e"))
            elif item["status"] == "LATE":
                status_item.setForeground(QColor("#f59e0b"))
            elif item["status"] == "EARLY_EXIT":
                status_item.setForeground(QColor("#a855f7"))
            elif item["status"] == "ABSENT":
                status_item.setForeground(QColor("#ef4444"))

            self.table.setItem(row_idx, 6, status_item)
            self.table.setItem(row_idx, 7, QTableWidgetItem(str(item["late_minutes"])))
            self.table.setItem(row_idx, 8, QTableWidgetItem(str(item["early_exit_minutes"])))

    def export_csv(self):
        if not self.current_records:
            QMessageBox.information(self, "No Records", "No records found matching current filters to export.")
            return

        # If a single session is targeted, use export_session_to_csv, otherwise export currently displayed rows
        session_id = self.current_records[0]["session_id"]
        res = report_manager.export_session_to_csv(session_id)
        if res["success"]:
            QMessageBox.information(
                self,
                "CSV Export Complete",
                f"Successfully exported {res['record_count']} records to CSV.\n\nFile saved to:\n{res['file_path']}",
            )
        else:
            QMessageBox.warning(self, "Export Failed", res["message"])

    def export_excel(self):
        if not self.current_records:
            QMessageBox.information(self, "No Records", "No records found matching current filters to export.")
            return

        session_id = self.current_records[0]["session_id"]
        res = report_manager.export_session_to_excel(session_id)
        if res["success"]:
            QMessageBox.information(
                self,
                "Excel Export Complete",
                f"Successfully generated Excel workbook ({res['record_count']} records).\n\nFile saved to:\n{res['file_path']}",
            )
        else:
            QMessageBox.warning(self, "Export Failed", res["message"])
