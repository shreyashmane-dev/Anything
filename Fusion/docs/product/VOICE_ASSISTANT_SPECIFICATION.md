# FUSION-AI — VOICE-FIRST CONVERSATIONAL ASSISTANT SPECIFICATION

**Document ID:** `FUSION-SPEC-VOI-03`  
**Date:** 2026-11-08  
**Component:** Voice Interaction Engine, State Machine & Audio Visualizer Pipeline  
**Target Locales:** `en-IN` (Indian English), `mr-IN` (Marathi), `hi-IN` (Hindi)  
**Status:** SPECIFIED & IMPLEMENTED  

---

## 1. Executive Summary

FUSION-AI is engineered as a voice-first operating environment. Users interact through continuous spoken dialogue, natural push-to-talk, or hands-free wake-word detection. The assistant provides sub-second conversational turn-taking, seamless audio visualizer synchronization, instant barge-in cancellation, and code-switching across English, Marathi, and Hindi.

---

## 2. Nine-State Voice Interaction State Machine

```mermaid
stateDiagram-v2
    [*] --> IDLE
    
    IDLE --> REQUESTING_PERMISSION : User clicks Mic / Starts Session
    REQUESTING_PERMISSION --> READY : Microphone Granted
    REQUESTING_PERMISSION --> ERROR : Permission Denied
    
    READY --> LISTENING : Audio Stream Active
    LISTENING --> SPEAKING : Speech Detected while TTS Playing (Barge-In)
    LISTENING --> INTERRUPTED : User Interrupts Assistant Speaking
    LISTENING --> PROCESSING : Speech Finalized (Pause Detected)
    
    PROCESSING --> DISPATCHING : Instruction Parsed
    DISPATCHING --> SPEAKING : Synthesizing Audio Response
    DISPATCHING --> ERROR : Backend Exception / Network Failure
    
    SPEAKING --> INTERRUPTED : User Starts Speaking (Barge-In)
    SPEAKING --> IDLE : Audio Playback Ended
    
    INTERRUPTED --> LISTENING : Immediate Listening Resume
    
    LISTENING --> STOPPING : Explicit User Stop
    STOPPING --> IDLE : Resources Released
    
    ERROR --> IDLE : Timeout / Reset (3000ms)
```

### State Definitions & Behavioral Invariants

| State | Visual Core Feedback | Audio Hardware State | Invariants & Constraints |
| :--- | :--- | :--- | :--- |
| **`IDLE`** | Standby pulse (cyan, low turbulence) | Microphone closed, TTS quiet | No listening timers active; zero background CPU. |
| **`REQUESTING_PERMISSION`** | Pulsing cyan halo | Triggering `getUserMedia({ audio: true })` | UI displays permission banner; graceful catch on denial. |
| **`READY`** | Stable electric-blue ribbon | Stream attached to visualizer | Speech recognition instantiated; locale bound. |
| **`LISTENING`** | High-reactivity audio ribbons; particles expand | Active audio capture; Web Speech running | `onspeechstart` armed for barge-in; interim results suppressed. |
| **`PROCESSING`** | Accelerating rotation; amber/cyan orbit | Audio capture paused | Submitting instruction to `agentsApi.sendCommand()`. |
| **`DISPATCHING`** | High-velocity core swirl | Awaiting specialist response | Orchestrating multi-agent DAG or cloud model response. |
| **`SPEAKING`** | Ribbons deform synchronously with audio FFT | Audio playback via `audioRef` or browser TTS | Audio element coupled to `FusionAudioVisualizer`. |
| **`INTERRUPTED`** | Rapid inward particle contraction | Immediate audio pause (`stopAudioPlayback`) | Halts TTS in <50ms; returns immediately to `LISTENING`. |
| **`STOPPING`** | Linear fade-down | Stopping recognition and audio tracks | Suppresses `Speech recognition warning: aborted`. |
| **`ERROR`** | Crimson red particle pulse | Hardware reset | Displays human-readable message; returns to `IDLE` in 3s. |

---

## 3. Acoustic Pipeline & Full Barge-In (Interruption)

### 3.1 Barge-In Mechanics
When FUSION is speaking (`SPEAKING`), users do not have to wait for the assistant to finish long explanations:
1. `rec.onspeechstart` and `rec.onsoundstart` fire immediately when the user begins speaking.
2. `stopAudioPlayback()` is triggered synchronously:
   - Sets `audioRef.current.pause()` and `currentTime = 0`.
   - Calls `window.speechSynthesis.cancel()`.
   - Transitions state to `INTERRUPTED`.
3. The visualizer detaches the audio source, resetting waveform levels to 0.0.
4. The recognition engine captures the user's interruption transcript and dispatches the new directive.

### 3.2 Spurious Abort Warning Eradication
Browser `SpeechRecognition` implementations fire an `onerror` event with `error: "aborted"` whenever `abort()` or `stop()` is called programmatically (e.g., during PTT release, tab backgrounding, or panel transitions).
- **Rule:** If `errType === "aborted"`, the event handler suppresses any console warning and exits cleanly without error banners.

---

## 4. Wake-Word Activation Architecture

FUSION supports three activation modes:
1. **Push-To-Talk (`ptt`):** Microphone active only while toggled. Automatically stops after speech input is received.
2. **Continuous Listening (`continuous`):** Microphone stays active across conversational turns with 250ms debounced restart.
3. **Wake-Word Mode (`wakeword`):**
   - Transcribes continuously in low-power standby.
   - Evaluates incoming acoustic transcripts against registered wake patterns:
     - **English:** `"Hey Fusion"`, `"Hello Fusion"`, `"Fusion"`
     - **Marathi:** `"हॅलो फ्युजन"`, `"हे फ्युजन"`, `"फ्युजन"`
     - **Hindi:** `"हेलो फ्यूजन"`, `"हे फ्यूजन"`, `"फ्यूजन"`
   - If a wake pattern is detected, the remaining text is extracted and immediately dispatched as a task. If no command follows, FUSION replies with a prompt earcon and enters `LISTENING`.

---

## 5. Multilingual Code-Switching & Devanagari Differentiation

Unlike basic translation engines that treat all Devanagari script identically, FUSION-AI distinguishes Marathi (`mr-IN`) from Hindi (`hi-IN`):
- **Lexical Morphological Discrimination:**
  - Marathi verb stems: `करा`, `उघडा`, `दाखवा`, `द्या`, `झाले`, `करायला`, `आहे`, `नाही`.
  - Hindi verb stems: `करो`, `करें`, `खोलो`, `दिखाओ`, `दीजिए`, `हुआ`, `है`, `नहीं`.
- **Code-Switching Support:** Handles mixed colloquial expressions ("Fusion, udya sakali 9 AM la assignment complete karayala remind kar", "Hey Fusion, ye folder open karo").

