/*
  ====================================================================================
  SMART CLASSROOM ATTENDANCE, PRESENCE & EMERGENCY MANAGEMENT SYSTEM
  Arduino UNO Firmware (2 x RC522 RFID, SSD1306 OLED, Status LEDs, Buzzer)
  ====================================================================================

  WIRING ARCHITECTURE:
  --------------------
  ENTRY RC522:
    - SDA (SS) : D10
    - RST      : D9
    - MOSI     : D11 (Shared)
    - MISO     : D12 (Shared)
    - SCK      : D13 (Shared)
    - 3.3V     : Arduino 3.3V (DO NOT CONNECT TO 5V!)
    - GND      : Arduino GND

  EXIT RC522:
    - SDA (SS) : D4
    - RST      : D5
    - MOSI     : D11 (Shared)
    - MISO     : D12 (Shared)
    - SCK      : D13 (Shared)
    - 3.3V     : Arduino 3.3V (DO NOT CONNECT TO 5V!)
    - GND      : Arduino GND

  OLED (SSD1306 0.96" I2C):
    - SDA      : A4
    - SCL      : A5
    - VCC      : 5V
    - GND      : GND

  OUTPUTS:
    - Green LED: D6
    - Red LED  : D7
    - Buzzer   : D8

  SERIAL PROTOCOL:
    - Baud Rate: 115200
    - Line-based commands
  ====================================================================================
*/

#include <SPI.h>
#include <MFRC522.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// OLED Configuration
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1
#define SCREEN_ADDRESS 0x3C

Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

// Pin Definitions
#define PIN_ENTRY_SS   10
#define PIN_ENTRY_RST  9
#define PIN_EXIT_SS    4
#define PIN_EXIT_RST   5

#define PIN_LED_GREEN  6
#define PIN_LED_RED    7
#define PIN_BUZZER     8

// RFID Readers
MFRC522 rfidEntry(PIN_ENTRY_SS, PIN_ENTRY_RST);
MFRC522 rfidExit(PIN_EXIT_SS, PIN_EXIT_RST);

// Anti-spam debounce state
char lastScannedUID[16] = "";
unsigned long lastScanMillis = 0;
const unsigned long DEBOUNCE_DELAY_MS = 2500;

// Serial reception buffer
char serialBuffer[64];
byte bufferIndex = 0;

// Emergency state
bool emergencyActive = false;

// Function Prototypes
void showReadyScreen();
void showDisplayLines(const char* l1, const char* l2, const char* l3);
void triggerGreenFeedback();
void triggerRedFeedback();
void triggerBeep(unsigned int frequency, unsigned int duration);
void triggerEmergencyAlert();
void processIncomingCommand(char* cmd);
bool readCardUID(MFRC522 &reader, char* uidStr);

void setup() {
  Serial.begin(115200);

  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);

  digitalWrite(PIN_LED_GREEN, LOW);
  digitalWrite(PIN_LED_RED, LOW);
  digitalWrite(PIN_BUZZER, LOW);

  // Initialize SPI
  SPI.begin();

  // Initialize Entry RC522
  rfidEntry.PCD_Init();
  delay(10);
  rfidEntry.PCD_SetAntennaGain(MFRC522::RxGain_max);

  // Initialize Exit RC522
  rfidExit.PCD_Init();
  delay(10);
  rfidExit.PCD_SetAntennaGain(MFRC522::RxGain_max);

  // Initialize OLED
  if (!display.begin(SSD1306_SWITCHCAPVCC, SCREEN_ADDRESS)) {
    Serial.println(F("ERROR:OLED_INIT_FAILED"));
  } else {
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    showReadyScreen();
  }

  // Welcome beep
  triggerBeep(2400, 100);

  // Send READY over serial
  Serial.println(F("READY"));
}

void loop() {
  // 1. Process incoming commands from Python desktop app
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (bufferIndex > 0) {
        serialBuffer[bufferIndex] = '\0';
        processIncomingCommand(serialBuffer);
        bufferIndex = 0;
      }
    } else {
      if (bufferIndex < sizeof(serialBuffer) - 1) {
        serialBuffer[bufferIndex++] = c;
      }
    }
  }

  // If emergency is active, pulse red LED and buzzer pattern
  if (emergencyActive) {
    digitalWrite(PIN_LED_RED, HIGH);
    tone(PIN_BUZZER, 1800, 150);
    delay(200);
    digitalWrite(PIN_LED_RED, LOW);
    tone(PIN_BUZZER, 1200, 150);
    delay(200);
    return;
  }

  // 2. Scan Entry RFID Reader
  char entryUID[16];
  if (readCardUID(rfidEntry, entryUID)) {
    unsigned long now = millis();
    if (strcmp(entryUID, lastScannedUID) != 0 || (now - lastScanMillis > DEBOUNCE_DELAY_MS)) {
      strcpy(lastScannedUID, entryUID);
      lastScanMillis = now;

      // Immediate visual & sound feedback
      triggerBeep(2000, 60);
      showDisplayLines("ENTRY SCAN", "Processing...", entryUID);

      // Send to Laptop
      Serial.print(F("ENTRY:"));
      Serial.println(entryUID);
    }
  }

  // 3. Scan Exit RFID Reader
  char exitUID[16];
  if (readCardUID(rfidExit, exitUID)) {
    unsigned long now = millis();
    if (strcmp(exitUID, lastScannedUID) != 0 || (now - lastScanMillis > DEBOUNCE_DELAY_MS)) {
      strcpy(lastScannedUID, exitUID);
      lastScanMillis = now;

      // Immediate visual & sound feedback
      triggerBeep(1800, 60);
      showDisplayLines("EXIT SCAN", "Processing...", exitUID);

      // Send to Laptop
      Serial.print(F("EXIT:"));
      Serial.println(exitUID);
    }
  }
}

// Reads RFID UID into formatted string "01-02-03-04"
bool readCardUID(MFRC522 &reader, char* uidStr) {
  // Select reader CS pin explicitly
  if (!reader.PICC_IsNewCardPresent()) {
    return false;
  }
  if (!reader.PICC_ReadCardSerial()) {
    return false;
  }

  // Format UID as XX-XX-XX-XX
  char temp[4];
  uidStr[0] = '\0';
  for (byte i = 0; i < reader.uid.size; i++) {
    sprintf(temp, "%02X", reader.uid.uidByte[i]);
    strcat(uidStr, temp);
    if (i < reader.uid.size - 1) {
      strcat(uidStr, "-");
    }
  }

  reader.PICC_HaltA();
  reader.PCD_StopCrypto1();
  return true;
}

// Process serial commands from Laptop
void processIncomingCommand(char* cmd) {
  if (strncmp(cmd, "DISPLAY:", 8) == 0) {
    char* content = cmd + 8;
    char l1[20] = "";
    char l2[20] = "";
    char l3[20] = "";

    char* p1 = strtok(content, "|");
    char* p2 = strtok(NULL, "|");
    char* p3 = strtok(NULL, "|");

    if (p1) strncpy(l1, p1, sizeof(l1) - 1);
    if (p2) strncpy(l2, p2, sizeof(l2) - 1);
    if (p3) strncpy(l3, p3, sizeof(l3) - 1);

    showDisplayLines(l1, l2, l3);
  }
  else if (strcmp(cmd, "GREEN") == 0) {
    triggerGreenFeedback();
  }
  else if (strcmp(cmd, "RED") == 0) {
    triggerRedFeedback();
  }
  else if (strcmp(cmd, "BEEP") == 0) {
    triggerBeep(2200, 100);
  }
  else if (strcmp(cmd, "REGISTER") == 0) {
    emergencyActive = false;
    digitalWrite(PIN_LED_GREEN, LOW);
    digitalWrite(PIN_LED_RED, LOW);
    showDisplayLines("REGISTER STUDENT", "Scan Card...", "");
    triggerBeep(1500, 80);
  }
  else if (strcmp(cmd, "EMERGENCY") == 0) {
    emergencyActive = true;
    showDisplayLines("EMERGENCY ALERT", "EVACUATE CLASS", "CHECK EXIT");
  }
  else if (strcmp(cmd, "READY") == 0) {
    emergencyActive = false;
    digitalWrite(PIN_LED_GREEN, LOW);
    digitalWrite(PIN_LED_RED, LOW);
    noTone(PIN_BUZZER);
    showReadyScreen();
  }
}

void showReadyScreen() {
  display.clearDisplay();
  display.setTextSize(1);
  display.setCursor(16, 8);
  display.println(F("RFID ATTENDANCE"));
  display.drawFastHLine(0, 20, 128, SSD1306_WHITE);
  display.setCursor(20, 36);
  display.println(F("Scan Card..."));
  display.display();
}

void showDisplayLines(const char* l1, const char* l2, const char* l3) {
  display.clearDisplay();
  display.setTextSize(1);
  display.setCursor(0, 4);
  display.println(l1);
  display.drawFastHLine(0, 18, 128, SSD1306_WHITE);
  display.setCursor(0, 26);
  display.println(l2);
  display.setCursor(0, 46);
  display.println(l3);
  display.display();
}

void triggerGreenFeedback() {
  digitalWrite(PIN_LED_GREEN, HIGH);
  triggerBeep(2400, 120);
  delay(150);
  digitalWrite(PIN_LED_GREEN, LOW);
}

void triggerRedFeedback() {
  digitalWrite(PIN_LED_RED, HIGH);
  // Warning two-tone beep
  tone(PIN_BUZZER, 800, 120);
  delay(140);
  tone(PIN_BUZZER, 600, 180);
  delay(200);
  digitalWrite(PIN_LED_RED, LOW);
}

void triggerBeep(unsigned int frequency, unsigned int duration) {
  tone(PIN_BUZZER, frequency, duration);
  delay(duration);
}
