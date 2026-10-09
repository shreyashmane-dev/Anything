"""
Email Logs Page for Smart Classroom Attendance System.
Monitors transactional email delivery via Brevo API, displays failure diagnostics,
and provides background retry execution.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor
from email.email_manager import email_manager


class RetryWorker(QThread):
    """Background worker to retry failed emails without blocking the Qt event loop."""

    finished_result = Signal(dict)

    def run(self):
        result = email_manager.retry_failed_emails()
        self.finished_result.emit(result)


class EmailLogsPage(QWidget):
    """Email dispatch ledger and error retry control page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.retry_worker = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header
        top_bar = QHBoxLayout()
        header_text = QVBoxLayout()
        title = QLabel("Transactional Email Delivery Logs")
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #f8fafc;")
        subtitle = QLabel("Brevo API delivery status, failure diagnostics, and duplicate prevention audit")
        subtitle.setStyleSheet("font-size: 13px; color: #64748b;")
        header_text.addWidget(title)
        header_text.addWidget(subtitle)
        top_bar.addLayout(header_text)
        top_bar.addStretch()

        self.btn_refresh = QPushButton("Refresh Logs")
        self.btn_refresh.setStyleSheet("""
            QPushButton { background-color: #334155; color: white; padding: 10px 16px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_refresh.clicked.connect(self.load_logs)
        top_bar.addWidget(self.btn_refresh)

        self.btn_retry = QPushButton("Retry Failed Emails")
        self.btn_retry.setStyleSheet("""
            QPushButton { background-color: #f59e0b; color: #0f172a; font-weight: 700; padding: 10px 18px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #d97706; }
        """)
        self.btn_retry.clicked.connect(self.start_retry)
        top_bar.addWidget(self.btn_retry)

        layout.addLayout(top_bar)

        # Logs Table
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "ID", "SENT TIME", "RECIPIENT", "STUDENT", "EMAIL TYPE", "STATUS", "ERROR DIAGNOSTICS"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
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

        self.load_logs()

    def load_logs(self):
        logs = email_manager.get_email_logs(limit=200)
        self.table.setRowCount(0)

        for row_idx, item in enumerate(logs):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(str(item["id"])))
            self.table.setItem(row_idx, 1, QTableWidgetItem(item["sent_at"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(item["recipient"]))

            student_name = f"{item['student_name']} ({item['roll_no']})" if item.get("student_name") else "Faculty / General"
            self.table.setItem(row_idx, 3, QTableWidgetItem(student_name))
            self.table.setItem(row_idx, 4, QTableWidgetItem(item["email_type"]))

            status_item = QTableWidgetItem(item["status"])
            if item["status"] == "SENT":
                status_item.setForeground(QColor("#22c55e"))
            elif item["status"] == "FAILED":
                status_item.setForeground(QColor("#ef4444"))
            else:
                status_item.setForeground(QColor("#f59e0b"))

            self.table.setItem(row_idx, 5, status_item)
            self.table.setItem(row_idx, 6, QTableWidgetItem(item.get("error_message") or "None"))

    def start_retry(self):
        self.btn_retry.setEnabled(False)
        self.btn_retry.setText("Retrying...")

        self.retry_worker = RetryWorker()
        self.retry_worker.finished_result.connect(self.on_retry_complete)
        self.retry_worker.start()

    def on_retry_complete(self, result: dict):
        self.btn_retry.setEnabled(True)
        self.btn_retry.setText("Retry Failed Emails")
        self.load_logs()

        QMessageBox.information(
            self,
            "Retry Complete",
            f"Result: {result.get('message', 'Completed')}",
        )
