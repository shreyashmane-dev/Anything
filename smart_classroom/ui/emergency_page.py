"""
Emergency Page for Smart Classroom Attendance System.
Handles emergency roll call, unaccounted presence calculations, evacuation alerts,
and commands Arduino hardware red LED and siren warning.
"""

from datetime import datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QFrame, QFileDialog
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from attendance.attendance_manager import attendance_manager
from attendance.session_manager import session_manager
from students.student_manager import student_manager
from serial.serial_manager import serial_manager


class EmergencyPage(QWidget):
    """Emergency management, evacuation roll-call, and alarm dispatch interface."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.emergency_active = False
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header Alert Banner
        self.alert_box = QFrame()
        self.alert_box.setStyleSheet("""
            QFrame {
                background-color: #450a0a;
                border: 2px solid #ef4444;
                border-radius: 8px;
                padding: 16px;
            }
        """)
        alert_layout = QHBoxLayout(self.alert_box)

        banner_text = QVBoxLayout()
        self.lbl_title = QLabel("EMERGENCY & EVACUATION MANAGEMENT")
        self.lbl_title.setStyleSheet("color: #fca5a5; font-size: 20px; font-weight: 800; letter-spacing: 0.5px;")
        self.lbl_subtitle = QLabel("Real-time unaccounted headcount and emergency hardware dispatch")
        self.lbl_subtitle.setStyleSheet("color: #fecaca; font-size: 13px;")
        banner_text.addWidget(self.lbl_title)
        banner_text.addWidget(self.lbl_subtitle)
        alert_layout.addLayout(banner_text)
        alert_layout.addStretch()

        self.btn_toggle_alarm = QPushButton("TRIGGER EMERGENCY ALARM")
        self.btn_toggle_alarm.setStyleSheet("""
            QPushButton {
                background-color: #dc2626;
                color: white;
                font-size: 14px;
                font-weight: 800;
                padding: 12px 24px;
                border-radius: 8px;
                border: 2px solid #f87171;
            }
            QPushButton:hover { background-color: #b91c1c; }
        """)
        self.btn_toggle_alarm.clicked.connect(self.toggle_emergency)
        alert_layout.addWidget(self.btn_toggle_alarm)
        layout.addWidget(self.alert_box)

        # Headcount Cards
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(12)

        self.card_total = self._create_card("Total Registered", "0", "#38bdf8")
        self.card_inside = self._create_card("Currently Inside", "0", "#f59e0b")
        self.card_exited = self._create_card("Safely Exited", "0", "#22c55e")
        self.card_unaccounted = self._create_card("UNACCOUNTED", "0", "#ef4444")

        cards_layout.addWidget(self.card_total)
        cards_layout.addWidget(self.card_inside)
        cards_layout.addWidget(self.card_exited)
        cards_layout.addWidget(self.card_unaccounted)
        layout.addLayout(cards_layout)

        # Action Strip
        action_strip = QHBoxLayout()
        lbl_list_title = QLabel("UNACCOUNTED STUDENTS (INSIDE ROOM)")
        lbl_list_title.setStyleSheet("color: #f8fafc; font-size: 14px; font-weight: 700;")
        action_strip.addWidget(lbl_list_title)
        action_strip.addStretch()

        self.btn_refresh = QPushButton("Refresh Headcount")
        self.btn_refresh.setStyleSheet("""
            QPushButton { background-color: #334155; color: white; padding: 6px 14px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_refresh.clicked.connect(self.refresh_unaccounted)
        action_strip.addWidget(self.btn_refresh)

        self.btn_export_roll = QPushButton("Export Roll Call List")
        self.btn_export_roll.setStyleSheet("""
            QPushButton { background-color: #059669; color: white; padding: 6px 14px; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #047857; }
        """)
        self.btn_export_roll.clicked.connect(self.export_roll_call)
        action_strip.addWidget(self.btn_export_roll)
        layout.addLayout(action_strip)

        # Unaccounted Table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "ROLL NO", "STUDENT NAME", "DEPARTMENT", "ENTRY TIME", "CONTACT EMAIL"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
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
                color: #f87171;
                font-weight: 700;
                padding: 8px;
                border: none;
                border-bottom: 2px solid #ef4444;
            }
        """)
        layout.addWidget(self.table)

        self.refresh_unaccounted()

    def _create_card(self, title: str, val: str, color: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background-color: #1e293b;
                border-radius: 8px;
                border: 1px solid #334155;
                padding: 10px;
            }
        """)
        l = QVBoxLayout(card)
        l.setContentsMargins(8, 8, 8, 8)
        lbl_t = QLabel(title.upper())
        lbl_t.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 600;")
        lbl_v = QLabel(val)
        lbl_v.setObjectName("val_label")
        lbl_v.setStyleSheet(f"color: {color}; font-size: 24px; font-weight: 700;")
        l.addWidget(lbl_t)
        l.addWidget(lbl_v)
        return card

    def _set_card_val(self, card: QFrame, val: str):
        lbl = card.findChild(QLabel, "val_label")
        if lbl:
            lbl.setText(str(val))

    def refresh_unaccounted(self):
        active = session_manager.get_active_session()
        inside_students = attendance_manager.get_currently_inside(active["id"] if active else None)
        total_registered = student_manager.get_active_student_count()

        exited_count = 0
        if active:
            summary = attendance_manager.get_session_summary(active["id"])
            exited_count = summary["exited"]

        unaccounted_count = len(inside_students)

        self._set_card_val(self.card_total, str(total_registered))
        self._set_card_val(self.card_inside, str(len(inside_students)))
        self._set_card_val(self.card_exited, str(exited_count))
        self._set_card_val(self.card_unaccounted, str(unaccounted_count))

        self.table.setRowCount(0)
        for row_idx, s in enumerate(inside_students):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(s["roll_no"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(s["name"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(s.get("department", "")))
            self.table.setItem(row_idx, 3, QTableWidgetItem(s.get("entry_time", "")))
            self.table.setItem(row_idx, 4, QTableWidgetItem(s.get("email", "")))

    def toggle_emergency(self):
        if not self.emergency_active:
            # Activate Emergency
            self.emergency_active = True
            self.btn_toggle_alarm.setText("DEACTIVATE EMERGENCY / STAND DOWN")
            self.btn_toggle_alarm.setStyleSheet("""
                QPushButton {
                    background-color: #15803d;
                    color: white;
                    font-size: 14px;
                    font-weight: 800;
                    padding: 12px 24px;
                    border-radius: 8px;
                    border: 2px solid #4ade80;
                }
                QPushButton:hover { background-color: #166534; }
            """)
            self.alert_box.setStyleSheet("""
                QFrame {
                    background-color: #7f1d1d;
                    border: 3px solid #f87171;
                    border-radius: 8px;
                    padding: 16px;
                }
            """)
            self.lbl_title.setText("!!! EMERGENCY EVACUATION ACTIVE !!!")

            # Dispatch hardware alerts to Arduino
            inside = attendance_manager.get_currently_inside()
            unaccounted = len(inside)
            serial_manager.send_emergency()
            serial_manager.send_display("EMERGENCY", f"INSIDE: {unaccounted}", "CHECK EXITS")

            QMessageBox.critical(
                self,
                "EMERGENCY ACTIVE",
                f"Emergency alert triggered!\n\n"
                f"Currently Unaccounted Inside: {unaccounted} students.\n"
                "Hardware Red LED and Siren Buzzer commanded.",
            )
        else:
            # Stand down
            self.emergency_active = False
            self.btn_toggle_alarm.setText("TRIGGER EMERGENCY ALARM")
            self.btn_toggle_alarm.setStyleSheet("""
                QPushButton {
                    background-color: #dc2626;
                    color: white;
                    font-size: 14px;
                    font-weight: 800;
                    padding: 12px 24px;
                    border-radius: 8px;
                    border: 2px solid #f87171;
                }
                QPushButton:hover { background-color: #b91c1c; }
            """)
            self.alert_box.setStyleSheet("""
                QFrame {
                    background-color: #450a0a;
                    border: 2px solid #ef4444;
                    border-radius: 8px;
                    padding: 16px;
                }
            """)
            self.lbl_title.setText("EMERGENCY & EVACUATION MANAGEMENT")

            # Reset Arduino hardware
            serial_manager.send_ready()
            QMessageBox.information(self, "Stand Down", "Emergency mode stood down. Hardware alarm reset to standby.")

        self.refresh_unaccounted()

    def export_roll_call(self):
        active = session_manager.get_active_session()
        inside_students = attendance_manager.get_currently_inside(active["id"] if active else None)
        if not inside_students:
            QMessageBox.information(self, "Roll Call Clean", "No unaccounted students currently inside the classroom.")
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Emergency Roll Call List", f"Emergency_RollCall_{ts}.txt", "Text Files (*.txt)"
        )
        if not filename:
            return

        with open(filename, "w", encoding="utf-8") as f:
            f.write("=" * 60 + "\n")
            f.write("EMERGENCY EVACUATION ROLL CALL LIST\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Total Unaccounted Inside: {len(inside_students)}\n")
            f.write("=" * 60 + "\n\n")
            for idx, s in enumerate(inside_students, 1):
                f.write(f"{idx}. Roll: {s['roll_no']} | Name: {s['name']} | Entry: {s['entry_time']} | Email: {s['email']}\n")

        QMessageBox.information(self, "Exported", f"Emergency roll call saved to:\n{filename}")
