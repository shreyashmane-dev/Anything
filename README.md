# Anything

A collection of projects and systems.

---

## Smart Classroom Attendance, Live Presence & Emergency Management System

**Project Name:** `smart_classroom` (Smart Classroom Attendance System)

### Working Summary
The system integrates Arduino UNO hardware with dual RC522 RFID readers (entry/exit) and a Python (PySide6) desktop brain backed by SQLite. When students scan their RFID cards at classroom doors, attendance and real-time room occupancy are logged and broadcasted via WebSockets to a live dashboard. In addition, it automatically generates Excel attendance reports, sends transactional email alerts through Brevo, and provides instant roll-call headcounts during emergency evacuation mode.
