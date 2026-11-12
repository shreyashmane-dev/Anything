# FUSION-AI — API Contracts & Interface Specification

**Document Version:** 1.0.0  
**Base URL:** `http://127.0.0.1:8000`  
**WebSocket URL:** `ws://127.0.0.1:8000/ws`  

---

## 1. Authentication & Session Endpoints

### 1.1 Check Auth Status
- **Method:** `GET /api/auth/status`
- **Response (200 OK):**
```json
{
  "configured": true,
  "local_guest_mode_enabled": true,
  "local_owner_configured": true,
  "google_oauth_enabled": false,
  "free_trial_days": 14
}
```

### 1.2 User Login
- **Method:** `POST /api/auth/login`
- **Headers:** `Content-Type: application/json`, `Origin: http://localhost:3000`
- **Body:**
```json
{
  "email": "user@fusion.local",
  "password": "SecurePassword123!",
  "owner_only": false
}
```
- **Response (200 OK):**
```json
{
  "success": true,
  "user": {
    "id": "usr_991823",
    "email": "user@fusion.local",
    "role": "admin"
  }
}
```
- **Sets Cookie:** `friday_session=<hmac_token>; HttpOnly; SameSite=Strict; Path=/`

### 1.3 Guest Access (Local Loopback Only)
- **Method:** `POST /api/auth/guest`
- **Response (200 OK):**
```json
{
  "success": true,
  "user": {
    "id": "guest_local",
    "email": "guest@local",
    "role": "guest"
  }
}
```

---

## 2. Multi-Agent & AI Commander Endpoints

### 2.1 Chat / Direct Command
- **Method:** `POST /api/chat`
- **Body:**
```json
{
  "prompt": "Create a summary of today's meetings and prepare my schedule",
  "language": "en", // or "mr" for Marathi
  "context": {
    "active_app": "Code.exe",
    "session_id": "sess_8123"
  }
}
```
- **Response (200 OK):**
```json
{
  "task_id": "tsk_01HK98",
  "status": "completed",
  "response": "Here is the summary of your 3 meetings today...",
  "plan": {
    "steps": [
      {
        "agent": "ProductivitySpecialist",
        "action": "get_daily_agenda",
        "status": "success"
      }
    ]
  },
  "requires_confirmation": false
}
```

### 2.2 List Executable Specialists & Status
- **Method:** `GET /api/agents`
- **Response (200 OK):**
```json
{
  "total": 6,
  "active": 6,
  "agents": [
    {
      "name": "Master AI Commander",
      "type": "core",
      "status": "active",
      "description": "Orchestrates multi-agent execution and task decomposition",
      "tool_count": 8
    },
    {
      "name": "System Automation Specialist",
      "type": "automation",
      "status": "active",
      "description": "Executes allowlisted Windows desktop actions",
      "tool_count": 12
    },
    {
      "name": "Android Bridge Specialist",
      "type": "device",
      "status": "active",
      "description": "Two-way mobile synchronization and remote controls",
      "tool_count": 9
    }
  ]
}
```

---

## 3. Voice Subsystem Endpoints

### 3.1 Speech-to-Text (STT)
- **Method:** `POST /api/voice/stt`
- **Body:** Multipart form data with `audio` (WAV/WEBM file) and `language` ("en" or "mr").
- **Response (200 OK):**
```json
{
  "success": true,
  "transcript": "कॅल्क्युलेटर उघडा",
  "language": "mr",
  "confidence": 0.94
}
```

### 3.2 Text-to-Speech (TTS)
- **Method:** `POST /api/voice/tts`
- **Body:**
```json
{
  "text": "नमस्कार! मी फ्यूजन आहे.",
  "language": "mr",
  "voice_engine": "auto"
}
```
- **Response (200 OK):** Binary audio stream (`audio/wav` or `audio/mpeg`).

---

## 4. Watch Me (Task Learning) Endpoints

### 4.1 Start Workflow Recording
- **Method:** `POST /api/automation/record/start`
- **Body:** `{ "workflow_name": "Daily Code Backup" }`
- **Response (200 OK):** `{ "recording": true, "session_id": "rec_0129" }`

### 4.2 Stop & Save Workflow
- **Method:** `POST /api/automation/record/stop`
- **Response (200 OK):**
```json
{
  "workflow_id": "wf_daily_backup",
  "name": "Daily Code Backup",
  "step_count": 5,
  "created_at": "2026-11-06T10:00:00Z"
}
```

### 4.3 Replay Workflow
- **Method:** `POST /api/automation/workflows/{workflow_id}/replay`
- **Body:** `{ "dry_run": false }`
- **Response (200 OK):**
```json
{
  "status": "in_progress",
  "task_id": "tsk_replay_91"
}
```

---

## 5. Android & Cross-Device Endpoints

### 5.1 Device List
- **Method:** `GET /api/android/devices`
- **Response (200 OK):**
```json
{
  "devices": [
    {
      "id": "device_pixel7",
      "name": "Pixel 7 Pro",
      "type": "companion_app",
      "connected": true,
      "battery": 88,
      "last_seen": "2026-11-06T10:14:00Z"
    }
  ]
}
```

### 5.2 Request Device Pairing QR Code
- **Method:** `POST /api/android/pairing/qr`
- **Response (200 OK):**
```json
{
  "session_id": "pair_sess_4981",
  "qr_payload": "fusion://pair?token=xyz981723&host=192.168.1.15&port=8000",
  "expires_in_seconds": 300
}
```

---

## 6. Real-Time WebSocket Protocol

### Connection: `ws://127.0.0.1:8000/ws`
- **Client Heartbeat:** `{ "type": "ping", "timestamp": 1793941000 }`
- **Server Response:** `{ "type": "pong", "timestamp": 1793941000 }`
- **Agent Execution Events:**
```json
{
  "type": "agent_event",
  "task_id": "tsk_01HK98",
  "agent": "SystemAutomationSpecialist",
  "step": 2,
  "total_steps": 3,
  "status": "executing",
  "message": "Launching application 'Notepad'..."
}
```
- **Hologram State Sync:**
```json
{
  "type": "hologram_state",
  "activity": "executing"
}
```

