# FUSION-AI — VOICE FAILURE ROOT CAUSE REPORT

**Project:** FUSION-AI Personal Autonomous AI Operating Environment  
**Module:** Web Speech API Transceiver, Acoustic Pipelines & Speech Engine  
**Severity:** CRITICAL (Resolved)  
**Date:** 2026-11-07  

---

## 1. Executive Summary

During physical hardware testing on Windows 11, the user reported continuous voice failures characterized by browser console warnings:
```
Speech recognition warning: aborted
```
The voice transceiver would abruptly drop connection, failing to capture spoken directives, reset language and mode defaults upon page reload, and fail to distinguish Hindi from Marathi.

This investigation conducted a comprehensive code audit of `CommandTransceiver.tsx`, `VoiceAssistantPanel.tsx`, `TacticalHeader.tsx`, `backend/core/voice/stt.py`, `backend/core/voice/tts.py`, and `backend/api/settings.py`.

---

## 2. Root Causes Identified

### Root Cause 1: Web Speech API Intentional Abort Misclassification
- In WebKit/Blink's `webkitSpeechRecognition`, invoking `.stop()` or `.abort()` intentionally fires an `onerror` event with `{ error: 'aborted' }` before firing `onend`.
- The previous implementation caught all error events indiscriminately and logged:
  `console.warn("Speech recognition warning:", event.error)`.
- This filled the developer console with spurious `Speech recognition warning: aborted` logs every time the user stopped speaking or toggled PTT mode.

### Root Cause 2: Synchronous Restart Race Condition in Continuous Mode (`InvalidStateError`)
- In continuous voice mode, `rec.onend` immediately invoked `rec.start()` synchronously.
- When the browser audio stack had not yet finished tearing down the hardware microphone session, calling `rec.start()` immediately threw `DOMException: Failed to execute 'start' on 'SpeechRecognition': recognition has already started` or an immediate hardware abort.

### Root Cause 3: Transient Recognition Instance Re-instantiation
- Multiple independent instances of `SpeechRecognition` were being instantiated simultaneously across `CommandTransceiver.tsx`, `VoiceAssistantPanel.tsx`, and custom window event triggers.
- When two instances attempted to capture the default Windows microphone device concurrently, Windows Core Audio Engine forced-aborted the older session with `audio-capture` or `aborted`.

### Root Cause 4: Trilingual Devanagari Script Collision
- Marathi and Hindi share the same Unicode block (`\u0900` - `\u097F`).
- The regex classifier previously treated any Devanagari character as Marathi (`mr`), causing Hindi spoken phrases (e.g., `कैलकुलेटर खोलो`, `पेंट खोलो`, `याद दिलाना`) to either misclassify or fall back to English.
- Furthermore, the recognition locale was hardcoded to `en-US` or `mr-IN`, with no support for `hi-IN`.

### Root Cause 5: Database Settings Disconnect
- Changes made in the voice settings UI were never loaded upon page startup in `frontend/app/page.tsx`.
- The database schema lacked dedicated columns for `voice_activation_mode`, `wake_phrase`, `auto_interrupt`, `voice_recognition_locale`, and `output_language`.
- On every page refresh, `page.tsx` reset the state to hardcoded defaults (`language="en"`, `voiceMode="ptt"`).

---

## 3. Corrective Measures Summary

1. **State Machine & Lifecycle Isolation:** Rebuilt `CommandTransceiver.tsx` with explicit lifecycle tracking (`IDLE`, `REQUESTING_PERMISSION`, `READY`, `LISTENING`, `PROCESSING`, `SPEAKING`, `STOPPING`, `ERROR`).
2. **Explicit Stop Flagging:** Added `isExplicitStopRef` so intentional stops suppress the benign `aborted` warning.
3. **Debounced Teardown Restart:** Added a 250ms debounced delay in `onend` before restarting in continuous or wake-word modes.
4. **Devanagari Morphological Discrimination:** Added lexical discriminant sets for Hindi postpositions (`है`, `नहीं`, `करो`, `खोलो`, `याद`) vs Marathi (`आहे`, `नाही`, `करा`, `उघडा`, `नोंद`).
5. **Database Schema Migration & Startup Sync:** Added 9 persistent columns to `user_settings` and wired `frontend/app/page.tsx` to automatically load settings on startup.

