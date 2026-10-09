# Smart Classroom Attendance, Live Presence & Emergency Management System

A production-grade, college engineering system combining **Arduino UNO embedded hardware** (Dual RC522 RFID, I2C SSD1306 OLED, status LEDs, buzzer) with a modern **Python Desktop application (PySide6)**, **SQLite database**, **FastAPI WebSocket live web dashboard**, **openpyxl Excel reporting**, and **Brevo Transactional Email delivery**.

---

## 1. System Architecture

```
       REAL RFID CARD / TAG
               │
       ┌───────┴───────┐
       ▼               ▼
ENTRY RC522 (D10)   EXIT RC522 (D4)
       │               │
       └───────┬───────┘
               ▼
          Arduino UNO  <─── USB Serial (115200 Baud) ───>  Laptop Python Brain
          ├── SSD1306 OLED (I2C A4/A5)                     ├── PySide6 Desktop GUI
          ├── Green LED (D6)                               ├── SQLite Database (attendance.db)
          ├── Red LED (D7)                                 ├── FastAPI Web Server (Port 8000)
          └── Piezo Buzzer (D8)                            ├── WebSockets Live Feed
                                                           ├── Excel / CSV Report Generation
                                                           └── Brevo Transactional Email API
```

- **Arduino UNO = Hardware Controller:** Reads cards, suppresses rapid duplicate scans, executes OLED render commands, triggers LED patterns, and sounds buzzer frequencies.
- **Laptop = Application Brain:** Maintains the student database, applies attendance window logic against the laptop system clock, manages occupancy and emergency states, broadcasts WebSockets, and dispatches email notifications.

---

## 2. Hardware Pin Architecture

### Arduino UNO Pin Connections

| Peripheral | Pin Name | Arduino UNO Pin | Power / Voltage Note |
|---|---|---|---|
| **ENTRY RC522** | SDA / SS | **D10** | **3.3V ONLY** (Do NOT connect to 5V!) |
| | RST | **D9** | Connect to Arduino GND |
| | MOSI | **D11** (Shared SPI) | |
| | MISO | **D12** (Shared SPI) | |
| | SCK | **D13** (Shared SPI) | |
| **EXIT RC522** | SDA / SS | **D4** | **3.3V ONLY** (Do NOT connect to 5V!) |
| | RST | **D5** | Connect to Arduino GND |
| | MOSI | **D11** (Shared SPI) | Shared SPI bus |
| | MISO | **D12** (Shared SPI) | Shared SPI bus |
| | SCK | **D13** (Shared SPI) | Shared SPI bus |
| **0.96" SSD1306 OLED** | SDA | **A4** | 5V and GND |
| | SCL | **A5** | I2C Bus Address: `0x3C` |
| **Green LED** | Anode (+) | **D6** (via 220Ω resistor) | Cathode to GND |
| **Red LED** | Anode (+) | **D7** (via 220Ω resistor) | Cathode to GND |
| **Piezo Buzzer** | Positive (+) | **D8** | Negative to GND |

> [!CAUTION]
> The **RC522 RFID readers operate strictly at 3.3V**. Powering an RC522 module directly from Arduino 5V will permanently damage the RFID reader chips!

---

## 3. Arduino IDE Setup & Firmware Upload

1. Connect your **Arduino UNO** to your computer via USB cable.
2. Open **Arduino IDE**.
3. Install required libraries from **Tools → Manage Libraries...**:
   - `MFRC522` by GithubCommunity
   - `Adafruit SSD1306` by Adafruit
   - `Adafruit GFX Library` by Adafruit
4. Open the firmware sketch located at:
   `smart_classroom/arduino/smart_attendance.ino`
5. Select Board: **Tools → Board → Arduino UNO**.
6. Select Port: **Tools → Port → COMx** (the detected Arduino port).
7. Click **Upload**.
8. Once uploaded, the OLED will immediately display:
   ```
   RFID ATTENDANCE
   Scan Card...
   ```

---

## 4. Python Environment & Installation

Navigate to the project root directory:

```powershell
cd "d:\Projects\RDIf attedance\smart_classroom"
```

Create and activate a virtual environment (optional but recommended):

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Install all dependencies:

```powershell
pip install -r requirements.txt
```

---

## 5. Configuration (`.env`)

Configure your credentials in `smart_classroom/.env`:

```env
# Brevo (Sendinblue) Transactional Email Configuration
BREVO_API_KEY=xsmtpsib-...
BREVO_SMTP_LOGIN=bd4fa0001@smtp-brevo.com
BREVO_SMTP_SERVER=smtp-relay.brevo.com
BREVO_SMTP_PORT=587
BREVO_SENDER_EMAIL=shreyashmane649@gmail.com
BREVO_SENDER_NAME=Smart Classroom Attendance
FACULTY_EMAIL=shreyashmane649@gmail.com

# Serial Configuration
SERIAL_BAUD=115200
```

> [!NOTE]
> In your Brevo dashboard under **Settings → SMTP & API**, make sure your current IP address is added if prompted by the Brevo IP authorization banner.

---

## 6. Running the System

Start the full system with a single command:

```powershell
python app.py
```

This simultaneously:
1. Initializes the SQLite database (`data/attendance.db`).
2. Launches the **PySide6 Desktop Application**.
3. Starts the **FastAPI Live Web Dashboard & WebSocket Server** on `http://127.0.0.1:8000`.
4. Auto-detects and connects to the Arduino UNO at 115200 baud.

### Accessing the Live Web Dashboard
Open any browser on your computer:
**`http://127.0.0.1:8000`**

The web dashboard updates in real time over WebSockets as cards are scanned at the physical door.

---

## 7. Keyboard Shortcuts Reference

| Shortcut | Action |
|---|---|
| **F1** | Switch to Dashboard |
| **F2** | Switch to Students Catalog |
| **F3** | Switch to Attendance Session Roster |
| **F4** | Switch to Reports & Analytics |
| **F5** | Switch to Emergency Evacuation Roll Call |
| **F6** | Switch to Settings & Hardware Diagnostics |
| **Ctrl+N** | Open Add Student Registration Dialog |
| **Ctrl+S** | Open Start Attendance Session Dialog |
| **Ctrl+E** | End Active Attendance Session (with Absent calculations) |
| **ESC** | Close Active Dialog Window |

---

## 8. Verification & Tomorrow's Hardware Checklist

You can run the complete automated software test suite anytime:

```powershell
python test_all.py
```

### Tomorrow's Physical Hardware Testing Checklist

| Step | Action | Expected Hardware Result |
|---|---|---|
| **1. Plug In USB** | Connect Arduino UNO via USB cable | PySide6 displays `ARDUINO CONNECTED: COMx`, OLED shows `RFID ATTENDANCE / Scan Card...`. |
| **2. Diagnostics** | In Settings (F6), click "Test Green + Beep" and "Test Red + Warn" | Green LED flashes with high-pitch beep; Red LED flashes with warning tone. |
| **3. Registration** | Go to Students (F2), press Ctrl+N, click "Scan Card", tap tag on Entry RC522 | OLED shows `REGISTER STUDENT / Scan Card...`, captures UID into the form, Green LED flashes. |
| **4. Start Session** | Press Ctrl+S, enter Subject (e.g. "Computer Networks"), Room, click "Start" | OLED shows `COMPUTER NETWORKS / SESSION ACTIVE`, status pill turns cyan. |
| **5. Valid Entry** | Tap registered card on **Entry RC522 (D10)** | Green LED flashes, beep sounds, OLED displays student name and `PRESENT`, Live feed appends row. |
| **6. Duplicate Entry**| Tap the same card again on Entry RC522 | Red LED flashes, OLED displays `ALREADY INSIDE / <Name>`, no duplicate created in DB. |
| **7. Unknown Card** | Tap an unassigned card | Red LED flashes, warning beep, OLED displays `ACCESS DENIED / Unknown Card`. |
| **8. Valid Exit** | Tap registered card on **Exit RC522 (D4)** | Green LED flashes, beep sounds, OLED displays `GOODBYE / <Name> / EXIT RECORDED`, occupancy count decreases. |
| **9. Emergency Mode**| Click Emergency Mode (F5) → "Trigger Emergency Alarm" | Red LED pulses, siren pattern sounds, OLED displays `EMERGENCY / INSIDE: X / CHECK EXITS`, unaccounted students listed. |
| **10. End Session** | Press Ctrl+E, confirm ending session | Automatically marks unscanned students as `ABSENT`, generates styled Excel report, updates website. |
