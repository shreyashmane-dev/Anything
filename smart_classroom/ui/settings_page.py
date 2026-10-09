"""
Settings Page for Smart Classroom Attendance System.
Handles Arduino COM port selection, connection management, hardware diagnostics,
and Brevo Transactional Email credentials.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QFrame, QTextEdit, QMessageBox
)
from PySide6.QtCore import Qt
from database.database import db
from serial.serial_manager import serial_manager
from email.email_manager import email_manager


class SettingsPage(QWidget):
    """System configuration and hardware diagnostic interface."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(16)

        # Header
        header_text = QVBoxLayout()
        title = QLabel("System Settings & Hardware Diagnostics")
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #f8fafc;")
        subtitle = QLabel("Configure Arduino serial communications, Brevo API keys, and test real hardware")
        subtitle.setStyleSheet("font-size: 13px; color: #64748b;")
        header_text.addWidget(title)
        header_text.addWidget(subtitle)
        main_layout.addLayout(header_text)

        columns_layout = QHBoxLayout()
        columns_layout.setSpacing(16)

        # LEFT COLUMN: Serial Settings & Diagnostics
        left_box = QFrame()
        left_box.setStyleSheet("""
            QFrame {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 16px;
            }
            QLabel { color: #cbd5e1; font-weight: 600; font-size: 13px; }
            QLineEdit, QComboBox {
                background-color: #0f172a;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 8px 10px;
                color: #f8fafc;
            }
        """)
        left_layout = QVBoxLayout(left_box)
        left_layout.setSpacing(12)

        lbl_serial_head = QLabel("ARDUINO HARDWARE CONNECTION")
        lbl_serial_head.setStyleSheet("color: #38bdf8; font-size: 14px; font-weight: 700;")
        left_layout.addWidget(lbl_serial_head)

        # Port Select Row
        port_row = QHBoxLayout()
        self.combo_ports = QComboBox()
        self.btn_refresh_ports = QPushButton("Refresh Ports")
        self.btn_refresh_ports.setStyleSheet("""
            QPushButton { background-color: #334155; color: white; padding: 8px 12px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_refresh_ports.clicked.connect(self.populate_ports)
        port_row.addWidget(self.combo_ports, 3)
        port_row.addWidget(self.btn_refresh_ports, 1)
        left_layout.addWidget(QLabel("Serial COM Port:"))
        left_layout.addLayout(port_row)

        # Baud Rate Row
        self.combo_baud = QComboBox()
        self.combo_baud.addItems(["115200", "9600", "57600"])
        left_layout.addWidget(QLabel("Baud Rate:"))
        left_layout.addWidget(self.combo_baud)

        # Connect / Disconnect Buttons
        conn_row = QHBoxLayout()
        self.btn_connect = QPushButton("Connect Arduino")
        self.btn_connect.setStyleSheet("""
            QPushButton { background-color: #2563eb; color: white; font-weight: 700; padding: 10px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        self.btn_connect.clicked.connect(self.toggle_connection)
        conn_row.addWidget(self.btn_connect)
        left_layout.addLayout(conn_row)

        # Diagnostics Panel
        lbl_diag_head = QLabel("REAL HARDWARE DIAGNOSTICS")
        lbl_diag_head.setStyleSheet("color: #f59e0b; font-size: 13px; font-weight: 700; margin-top: 10px;")
        left_layout.addWidget(lbl_diag_head)

        diag_grid = QHBoxLayout()
        self.btn_test_green = QPushButton("Test Green + Beep")
        self.btn_test_green.setStyleSheet("background-color: #15803d; color: white; padding: 6px; border-radius: 4px;")
        self.btn_test_green.clicked.connect(lambda: serial_manager.send_green())

        self.btn_test_red = QPushButton("Test Red + Warn")
        self.btn_test_red.setStyleSheet("background-color: #b91c1c; color: white; padding: 6px; border-radius: 4px;")
        self.btn_test_red.clicked.connect(lambda: serial_manager.send_red())

        self.btn_test_oled = QPushButton("Test OLED Display")
        self.btn_test_oled.setStyleSheet("background-color: #4338ca; color: white; padding: 6px; border-radius: 4px;")
        self.btn_test_oled.clicked.connect(lambda: serial_manager.send_display("DIAGNOSTIC TEST", "OLED FUNCTIONAL", "OK"))

        diag_grid.addWidget(self.btn_test_green)
        diag_grid.addWidget(self.btn_test_red)
        diag_grid.addWidget(self.btn_test_oled)
        left_layout.addLayout(diag_grid)

        # Console Log for Serial
        left_layout.addWidget(QLabel("Hardware Activity Log:"))
        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumHeight(140)
        self.console.setStyleSheet("background-color: #020617; color: #a3e635; font-family: Consolas, monospace; font-size: 11px;")
        left_layout.addWidget(self.console)

        columns_layout.addWidget(left_box, 1)

        # RIGHT COLUMN: Brevo Email Configuration
        right_box = QFrame()
        right_box.setStyleSheet("""
            QFrame {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 16px;
            }
            QLabel { color: #cbd5e1; font-weight: 600; font-size: 13px; }
            QLineEdit {
                background-color: #0f172a;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 8px 10px;
                color: #f8fafc;
            }
        """)
        right_layout = QVBoxLayout(right_box)
        right_layout.setSpacing(12)

        lbl_email_head = QLabel("BREVO TRANSACTIONAL EMAIL API")
        lbl_email_head.setStyleSheet("color: #38bdf8; font-size: 14px; font-weight: 700;")
        right_layout.addWidget(lbl_email_head)

        self.input_api_key = QLineEdit()
        self.input_api_key.setEchoMode(QLineEdit.Password)
        self.input_api_key.setPlaceholderText("Enter Brevo v3 API key (xkeysib-...)")
        right_layout.addWidget(QLabel("Brevo API Key:"))
        right_layout.addWidget(self.input_api_key)

        self.input_sender_email = QLineEdit()
        self.input_sender_email.setPlaceholderText("verified-sender@yourdomain.com")
        right_layout.addWidget(QLabel("Sender Email (Verified in Brevo):"))
        right_layout.addWidget(self.input_sender_email)

        self.input_sender_name = QLineEdit()
        self.input_sender_name.setPlaceholderText("Smart Classroom Attendance")
        right_layout.addWidget(QLabel("Sender Display Name:"))
        right_layout.addWidget(self.input_sender_name)

        self.input_faculty_email = QLineEdit()
        self.input_faculty_email.setPlaceholderText("faculty@college.edu")
        right_layout.addWidget(QLabel("Default Faculty Summary Recipient:"))
        right_layout.addWidget(self.input_faculty_email)

        btn_save_email = QPushButton("Save Email Settings")
        btn_save_email.setStyleSheet("""
            QPushButton { background-color: #2563eb; color: white; font-weight: 700; padding: 10px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        btn_save_email.clicked.connect(self.save_email_settings)
        right_layout.addWidget(btn_save_email)

        btn_test_email = QPushButton("Send Test Email via Brevo")
        btn_test_email.setStyleSheet("""
            QPushButton { background-color: #475569; color: white; font-weight: 600; padding: 8px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #64748b; }
        """)
        btn_test_email.clicked.connect(self.test_email_dispatch)
        right_layout.addWidget(btn_test_email)

        right_layout.addStretch()
        columns_layout.addWidget(right_box, 1)

        main_layout.addLayout(columns_layout)

        # Wire serial signals to console
        serial_manager.raw_received.connect(self.log_serial_line)
        serial_manager.connected.connect(self.on_serial_connected)
        serial_manager.disconnected.connect(self.on_serial_disconnected)

        self.populate_ports()
        self.load_email_settings()

    def log_serial_line(self, line: str):
        self.console.append(f"> {line}")

    def populate_ports(self):
        self.combo_ports.clear()
        ports = serial_manager.list_available_ports()
        for device, desc in ports:
            self.combo_ports.addItem(f"{device} - {desc}", device)

        if not ports:
            self.combo_ports.addItem("No COM ports detected", "")

    def toggle_connection(self):
        if serial_manager.is_connected():
            serial_manager.disconnect()
        else:
            selected_port = self.combo_ports.currentData()
            if not selected_port:
                selected_port = None  # Allow auto-detect
            baud = int(self.combo_baud.currentText())
            success = serial_manager.connect(port=selected_port, baud=baud)
            if not success:
                QMessageBox.warning(self, "Connection Error", "Could not connect to selected port. Verify cable and board.")

    def on_serial_connected(self, port_name: str):
        self.btn_connect.setText(f"Disconnect ({port_name})")
        self.btn_connect.setStyleSheet("background-color: #dc2626; color: white; font-weight: 700; padding: 10px; border-radius: 6px;")
        self.console.append(f"[SYS] Connected to {port_name} at 115200 baud.")

    def on_serial_disconnected(self):
        self.btn_connect.setText("Connect Arduino")
        self.btn_connect.setStyleSheet("background-color: #2563eb; color: white; font-weight: 700; padding: 10px; border-radius: 6px;")
        self.console.append("[SYS] Disconnected from serial port.")

    def load_email_settings(self):
        config = email_manager.get_config()
        self.input_api_key.setText(config["api_key"])
        self.input_sender_email.setText(config["sender_email"])
        self.input_sender_name.setText(config["sender_name"])
        self.input_faculty_email.setText(config["faculty_email"])

    def save_email_settings(self):
        db.set_setting("BREVO_API_KEY", self.input_api_key.text().strip())
        db.set_setting("BREVO_SENDER_EMAIL", self.input_sender_email.text().strip())
        db.set_setting("BREVO_SENDER_NAME", self.input_sender_name.text().strip())
        db.set_setting("FACULTY_EMAIL", self.input_faculty_email.text().strip())
        QMessageBox.information(self, "Saved", "Brevo email settings saved successfully.")

    def test_email_dispatch(self):
        self.save_email_settings()
        config = email_manager.get_config()
        if not config["api_key"] or not config["sender_email"] or not config["faculty_email"]:
            QMessageBox.warning(self, "Missing Credentials", "Please enter Brevo API key, sender email, and faculty email first.")
            return

        res = email_manager._send_brevo_request(
            to_email=config["faculty_email"],
            to_name="Faculty Tester",
            subject="Smart Attendance - Brevo Connection Test",
            html_content="<p>This is a test email validating your Brevo API integration for the Smart Attendance system.</p>",
            text_content="This is a test email validating your Brevo API integration for the Smart Attendance system.",
        )

        if res["success"]:
            QMessageBox.information(self, "Test Email Delivered", f"Test email sent successfully to {config['faculty_email']}!")
        else:
            QMessageBox.critical(self, "Test Email Failed", f"Delivery error: {res.get('error', 'Unknown error')}")
