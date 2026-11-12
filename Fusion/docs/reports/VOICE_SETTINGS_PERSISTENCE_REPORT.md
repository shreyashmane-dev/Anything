# FUSION-AI — VOICE & SYSTEM SETTINGS PERSISTENCE REPORT

**Project:** FUSION-AI Personal Autonomous AI Operating Environment  
**Module:** SQLite Database Schema, `/api/settings` REST endpoints, React Context & Startup Hooks  
**Status:** PERSISTENT & VERIFIED  
**Date:** 2026-11-07  

---

## 1. Schema Expansion & Automatic Migration

The `user_settings` table in `backend/core/database/schema.py` and `connection.py` was extended with 9 dedicated columns to guarantee persistent voice and language configurations across sessions:

| Column | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `voice_activation_mode` | `TEXT` | `'ptt'` | `'ptt'`, `'wake_word'`, or `'continuous'` |
| `wake_phrase` | `TEXT` | `'Hey Fusion'` | Customizable activation trigger phrase |
| `auto_interrupt` | `BOOLEAN` | `TRUE` | Halts TTS playback when operator starts speaking |
| `voice_recognition_locale` | `TEXT` | `'en-IN'` | Locale passed to `SpeechRecognition.lang` |
| `language_detection_mode` | `TEXT` | `'auto'` | Automatic code-switching vs explicit locking |
| `output_language` | `TEXT` | `'match_input'` | Speech synthesis response language preference |
| `tts_voice` | `TEXT` | `'default'` | SAPI5 / neural voice identifier |
| `tts_speed` | `REAL` | `1.0` | Playback speed multiplier (0.5x - 2.0x) |
| `tts_pitch` | `REAL` | `1.0` | Voice pitch multiplier (0.5x - 1.5x) |

---

## 2. API Endpoints

### 1. `GET /api/settings`
- Reads preferences from SQLite `user_settings`.
- If the user has no existing record, automatically seeds default settings with current storage root.
- Returns JSON payload:
```json
{
  "settings": {
    "language": "hi",
    "output_language": "hi",
    "voice_activation_mode": "wake_word",
    "wake_phrase": "हेलो फ्यूजन",
    "voice_recognition_locale": "hi-IN",
    "auto_interrupt": 1,
    "voice_rate": 1.0,
    "voice_pitch": 1.0,
    "ai_provider": "offline_fallback",
    "ai_model": "heuristic-trilingual"
  }
}
```

### 2. `PUT/POST /api/settings`
- Accepts partial updates.
- Guaranteed Upsert: Checks if user row exists; if not, inserts default row first before applying partial update, preventing 0-row silent drops.
- Enforces Origin and loopback validation.

### 3. `POST /api/settings/reset`
- Clears custom user configuration and reinstates factory default parameters.
- Restores language to `'en'`, activation mode to `'ptt'`, locale to `'en-IN'`, and wake phrase to `'Hey Fusion'`.

---

## 3. Frontend Startup Synchronization

In `frontend/app/page.tsx`:
```typescript
useEffect(() => {
  let isMounted = true;
  const loadStartupSettings = async () => {
    try {
      const host = window.location.hostname || "localhost";
      const res = await fetch(`http://${host}:8000/api/settings`, {
        credentials: "include",
        cache: "no-store",
      });
      if (res.ok && isMounted) {
        const data = await res.json();
        const s = data.settings || {};
        const savedLang = s.output_language || s.language;
        if (savedLang === "mr" || savedLang === "hi" || savedLang === "en") {
          setLanguage(savedLang);
        }
      }
    } catch {}
  };
  loadStartupSettings();
  return () => { isMounted = false; };
}, []);
```

When changing language via the header pill or settings panel, the change is asynchronously committed to SQLite via `PUT /api/settings` and stays persistent after refreshing the browser or rebooting the server.

