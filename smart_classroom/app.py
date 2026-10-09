"""
Smart Classroom Attendance, Live Presence & Emergency Management System.
Main Application Entry Point.
"""

import sys
import os
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.database import db
from ui.main_window import MainWindow


def main():
    # Set high-DPI scaling attributes if supported
    app = QApplication(sys.argv)
    app.setApplicationName("SMART CLASSROOM")
    app.setOrganizationName("College Engineering")

    # Set default clean modern font
    font = QFont("Segoe UI", 10)
    app.setFont(font)

    # Initialize SQLite Database & Schema
    db.init_db()

    # Launch FastAPI Live Website & WebSocket server on http://127.0.0.1:8000
    try:
        from web.server import start_web_server
        start_web_server(host="127.0.0.1", port=8000)
    except Exception as e:
        print(f"[WARN] Could not start web server: {e}")

    # Launch Desktop GUI Window
    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
