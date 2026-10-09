"""
Serial Manager for Smart Classroom Attendance System.
Handles robust asynchronous communication with Arduino UNO at 115200 baud,
auto-detection of COM ports, line-based protocol decoding, and hardware dispatching.
"""

import sys
import time
import threading
from typing import List, Optional, Tuple
import serial
import serial.tools.list_ports
from PySide6.QtCore import QObject, Signal, QThread


class SerialReaderWorker(QThread):
    """Background worker thread to continuously read lines from Arduino serial port without blocking UI."""

    line_received = Signal(str)
    connection_lost = Signal(str)

    def __init__(self, serial_conn: serial.Serial):
        super().__init__()
        self.serial_conn = serial_conn
        self.running = True

    def run(self):
        while self.running and self.serial_conn and self.serial_conn.is_open:
            try:
                if self.serial_conn.in_waiting:
                    line = self.serial_conn.readline().decode("utf-8", errors="replace").strip()
                    if line:
                        self.line_received.emit(line)
                else:
                    time.sleep(0.02)  # Avoid busy-waiting
            except (serial.SerialException, OSError) as e:
                if self.running:
                    self.connection_lost.emit(str(e))
                break

    def stop(self):
        self.running = False
        self.wait(1000)


class SerialManager(QObject):
    """Coordinates Arduino connection, message dispatching, and incoming signal routing."""

    connected = Signal(str)           # Port name
    disconnected = Signal()
    entry_scanned = Signal(str)       # UID
    exit_scanned = Signal(str)        # UID
    arduino_ready = Signal()
    arduino_error = Signal(str)
    raw_received = Signal(str)

    def __init__(self, default_baud: int = 115200):
        super().__init__()
        self.baud = default_baud
        self.port: Optional[str] = None
        self.serial_conn: Optional[serial.Serial] = None
        self.worker: Optional[SerialReaderWorker] = None
        self._lock = threading.Lock()

    @staticmethod
    def list_available_ports() -> List[Tuple[str, str]]:
        """Returns list of available (port_name, description)."""
        ports = serial.tools.list_ports.comports()
        return [(p.device, p.description) for p in ports]

    def auto_detect_arduino_port(self) -> Optional[str]:
        """Scans system serial ports to detect connected Arduino UNO or compatible boards."""
        ports = serial.tools.list_ports.comports()
        for p in ports:
            desc = p.description.lower()
            hwid = p.hwid.lower()
            if any(k in desc or k in hwid for k in ["arduino", "ch340", "cp210", "ftdi", "usb-serial", "uno"]):
                return p.device
        # If only 1 COM port exists and is not COM1, return it as likely target
        for p in ports:
            if p.device != "COM1":
                return p.device
        return None

    def connect(self, port: Optional[str] = None, baud: Optional[int] = None) -> bool:
        """Connects to the specified port or auto-detects."""
        self.disconnect()

        target_port = port or self.auto_detect_arduino_port()
        if not target_port:
            return False

        target_baud = baud or self.baud

        try:
            self.serial_conn = serial.Serial(
                port=target_port,
                baudrate=target_baud,
                timeout=1,
                write_timeout=1,
            )
            # Allow Arduino bootloader reset to settle
            time.sleep(1.8)

            self.port = target_port
            self.baud = target_baud

            # Start worker thread
            self.worker = SerialReaderWorker(self.serial_conn)
            self.worker.line_received.connect(self._handle_incoming_line)
            self.worker.connection_lost.connect(self._handle_connection_loss)
            self.worker.start()

            self.connected.emit(target_port)
            # Ask Arduino for READY status
            self.send_ready()
            return True
        except Exception as e:
            self.serial_conn = None
            self.arduino_error.emit(f"Failed to connect to {target_port}: {str(e)}")
            return False

    def disconnect(self):
        """Cleanly disconnects the serial port."""
        if self.worker:
            self.worker.stop()
            self.worker = None

        if self.serial_conn and self.serial_conn.is_open:
            try:
                self.serial_conn.close()
            except Exception:
                pass

        self.serial_conn = None
        self.port = None
        self.disconnected.emit()

    def is_connected(self) -> bool:
        return bool(self.serial_conn and self.serial_conn.is_open)

    def _handle_incoming_line(self, line: str):
        """Parses protocol lines received from Arduino."""
        self.raw_received.emit(line)

        if line == "READY":
            self.arduino_ready.emit()
        elif line.startswith("ENTRY:"):
            uid = line[len("ENTRY:") :].strip()
            self.entry_scanned.emit(uid)
        elif line.startswith("EXIT:"):
            uid = line[len("EXIT:") :].strip()
            self.exit_scanned.emit(uid)
        elif line.startswith("ERROR:"):
            msg = line[len("ERROR:") :].strip()
            self.arduino_error.emit(msg)

    def _handle_connection_loss(self, err: str):
        """Triggered if USB cable is unplugged or port closes unexpectedly."""
        self.disconnect()
        self.arduino_error.emit(f"Connection lost: {err}")

    def send_command(self, cmd: str) -> bool:
        """Sends a single line-terminated command to Arduino."""
        with self._lock:
            if not self.is_connected():
                return False
            try:
                formatted = f"{cmd.strip()}\n"
                self.serial_conn.write(formatted.encode("utf-8"))
                self.serial_conn.flush()
                return True
            except Exception as e:
                self.arduino_error.emit(f"Serial send error: {str(e)}")
                return False

    def send_display(self, line1: str = "", line2: str = "", line3: str = "") -> bool:
        """Instructs Arduino OLED to render 3 text lines."""
        # Sanitize pipes
        l1 = line1.replace("|", " ").strip()[:18]
        l2 = line2.replace("|", " ").strip()[:18]
        l3 = line3.replace("|", " ").strip()[:18]
        return self.send_command(f"DISPLAY:{l1}|{l2}|{l3}")

    def send_green(self) -> bool:
        """Commands Green LED flash."""
        return self.send_command("GREEN")

    def send_red(self) -> bool:
        """Commands Red LED flash."""
        return self.send_command("RED")

    def send_beep(self) -> bool:
        """Commands short success beep."""
        return self.send_command("BEEP")

    def send_emergency(self) -> bool:
        """Commands Emergency alarm pattern on LED and Buzzer."""
        return self.send_command("EMERGENCY")

    def send_register(self) -> bool:
        """Puts Arduino in Registration mode OLED display."""
        return self.send_command("REGISTER")

    def send_ready(self) -> bool:
        """Resets Arduino to default standby state."""
        return self.send_command("READY")


# Singleton serial manager
serial_manager = SerialManager()
