# FUSION-AI — VOICE REMAINING ISSUES & DISCLOSURES

**Project:** FUSION-AI Personal Autonomous AI Operating Environment  
**Date:** 2026-11-07  

---

## 1. Resolved Issues

| Issue | Resolution |
| :--- | :--- |
| `Speech recognition warning: aborted` in browser console | Resolved via `isExplicitStopRef` flag and silent intentional teardowns. |
| Continuous voice mode crashing with `InvalidStateError` | Resolved with 250ms debounced reconnection in `onend`. |
| Hindi spoken directives misclassified as Marathi | Resolved by adding Hindi keyword discriminant sets in `BuiltinHeuristicEngine`. |
| Settings resetting to defaults on page refresh | Resolved by expanding SQLite schema with 9 voice columns and adding startup sync in `page.tsx`. |
| Inability to test mic or TTS without executing commands | Resolved by adding the interactive "Voice & Speech Lab" in Settings with audio visualizer and sample playback. |

---

## 2. Technical Disclosures & External Limitations

1. **Browser Engine Requirement for Web Speech API:**
   - Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`) is natively supported in Chromium-based browsers (Google Chrome, Microsoft Edge, Brave, Opera) and Safari.
   - Firefox on Windows does not support `SpeechRecognition` out of the box without special flags. For Firefox operators, FUSION-AI recommends typing into the transceiver or using Chromium/Edge.

2. **Microphone Hardware Permissions:**
   - The browser requires explicit one-time operator permission to access the local microphone hardware. If the user permanently denies access in browser site settings, the UI will report permission error until re-enabled in browser settings (`chrome://settings/content/microphone`).

3. **Wake-Word Processing Model:**
   - Web Speech API in the browser runs an acoustic keyword filter in JavaScript. For zero-battery background sleep when the browser tab is suspended or minimized, an edge neural wake-word engine (such as Porcupine or OpenWakeWord) can be coupled as a native Windows service in a future enhancement.

