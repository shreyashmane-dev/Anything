import { voiceCoordinator } from "./VoiceCoordinator";

/**
 * FUSION-AI — Sovereign Wake-Word Detection Engine
 * Clearly distinguishes transcript-based wake detection (Web Speech API) from
 * continuous acoustic wake-word detection (unavailable without an on-device acoustic model)
 * and provides a functional Web Audio RMS VAD fallback when SpeechRecognition is unavailable.
 *
 * State machine:
 * DISABLED → INITIALIZING → LISTENING → WAKE_DETECTED → COMMAND_LISTENING → PROCESSING → RESPONDING → LISTENING
 */

export type WakeWordState =
  | "DISABLED"
  | "INITIALIZING"
  | "LISTENING"
  | "WAKE_DETECTED"
  | "COMMAND_LISTENING"
  | "PROCESSING"
  | "RESPONDING"
  | "ERROR";

export type WakeDetectionMode =
  | "transcript_based"
  | "vad_fallback"
  | "continuous_acoustic"
  | "unavailable";

export interface WakeCapabilityReport {
  continuousAcousticAvailable: boolean;
  continuousAcousticReason: string;
  activeMode: WakeDetectionMode;
  speechRecognitionAvailable: boolean;
  webAudioVadAvailable: boolean;
}

export interface WakeWordConfig {
  wakeKeywords: string[];
  sensitivity: number; // 0.0 - 1.0
  autoRestart: boolean;
  language: "en" | "mr" | "hi";
  locale?: string;
}

const DEFAULT_WAKE_KEYWORDS = [
  "fusion",
  "hey fusion",
  "ok fusion",
  "फ्युजन",
  "हॅलो फ्युजन",
  "हे फ्युजन",
  "फ्यूजन",
  "हेलो फ्यूजन",
  "हे फ्यूजन",
  "hey rise",
  "rise",
  "arise",
  "राइज",
  "राइज़",
];

export type WakeWordListener = (
  state: WakeWordState,
  detail?: string,
  mode?: WakeDetectionMode
) => void;
export type WakeWordTriggerCallback = (detectedKeyword: string, remainingCommand?: string) => void;

export class SovereignWakeWordEngine {
  private static _instance: SovereignWakeWordEngine | null = null;
  private state: WakeWordState = "DISABLED";
  private listeners: Set<WakeWordListener> = new Set();
  private onTriggerCallback: WakeWordTriggerCallback | null = null;

  private audioCtx: AudioContext | null = null;
  private mediaStream: MediaStream | null = null;
  private analyser: AnalyserNode | null = null;
  private recognition: any = null;
  private vadTimer: ReturnType<typeof setInterval> | null = null;
  private inlineCmdTimer: ReturnType<typeof setTimeout> | null = null;
  private pendingInlineWake: { keyword: string; command: string } | null = null;
  private vadAboveThresholdFrames = 0;
  private detectionMode: WakeDetectionMode = "unavailable";
  private lastDetail: string | undefined = undefined;
  private isExplicitlyStopped = false;
  private config: WakeWordConfig = {
    wakeKeywords: [...DEFAULT_WAKE_KEYWORDS],
    sensitivity: 0.75,
    autoRestart: true,
    language: "en",
  };

  public setWakePhrase(phrase?: string): void {
    const clean = (phrase || "").trim();
    if (!clean) {
      this.config.wakeKeywords = [...DEFAULT_WAKE_KEYWORDS];
      return;
    }
    const lower = clean.toLowerCase();
    const merged = [clean, lower, "fusion", "hey fusion", "ok fusion", ...DEFAULT_WAKE_KEYWORDS];
    const seen = new Set<string>();
    this.config.wakeKeywords = merged.filter((kw) => {
      const k = kw.trim().toLowerCase();
      if (!k || seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }

  private constructor() {}

  public static getInstance(): SovereignWakeWordEngine {
    if (!SovereignWakeWordEngine._instance) {
      SovereignWakeWordEngine._instance = new SovereignWakeWordEngine();
    }
    return SovereignWakeWordEngine._instance;
  }

  public subscribe(listener: WakeWordListener): () => void {
    this.listeners.add(listener);
    listener(this.state, this.lastDetail, this.detectionMode);
    return () => this.listeners.delete(listener);
  }

  public onWake(callback: WakeWordTriggerCallback): void {
    this.onTriggerCallback = callback;
  }

  public getState(): WakeWordState {
    return this.state;
  }

  public getDetectionMode(): WakeDetectionMode {
    return this.detectionMode;
  }

  public getCapabilityReport(): WakeCapabilityReport {
    const hasSpeechRec =
      typeof window !== "undefined" &&
      Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
    const hasAudioCtx =
      typeof window !== "undefined" &&
      Boolean(window.AudioContext || (window as any).webkitAudioContext);
    return {
      continuousAcousticAvailable: false,
      continuousAcousticReason:
        "Browser runtime uses transcript-based keyword spotting via Web Speech API; no continuous acoustic wake-word model (e.g. Porcupine/openWakeWord) is present.",
      activeMode: this.detectionMode,
      speechRecognitionAvailable: hasSpeechRec,
      webAudioVadAvailable: hasAudioCtx,
    };
  }

  private setState(newState: WakeWordState, detail?: string): void {
    this.state = newState;
    this.lastDetail = detail;
    this.listeners.forEach((l) => l(newState, detail, this.detectionMode));
  }

  public setLanguage(lang: "en" | "mr" | "hi"): void {
    this.config.language = lang;
    if (this.recognition && this.state === "LISTENING") {
      this.recognition.lang =
        this.config.locale || (lang === "mr" ? "mr-IN" : lang === "hi" ? "hi-IN" : "en-IN");
    }
  }

  public setConfig(partial: Partial<WakeWordConfig>): void {
    this.config = { ...this.config, ...partial };
    if (partial.locale && this.recognition && this.state === "LISTENING") {
      this.recognition.lang = partial.locale;
    }
  }

  /**
   * Initializes exclusive microphone stream, acoustic analyser, and wake detector.
   * Uses transcript-based detection when SpeechRecognition is available, and falls back
   * cleanly to Web Audio RMS voice-activity detection (VAD) when it is unavailable.
   */
  public async start(): Promise<boolean> {
    if (typeof window === "undefined") return false;
    if (this.state === "LISTENING" || this.state === "COMMAND_LISTENING") return true;

    this.isExplicitlyStopped = false;
    this.setState("INITIALIZING");

    // Guarantee single active microphone owner across HUD components
    voiceCoordinator.acquireMic("wakeword-transcript", () => {
      this.pauseForHandoff();
    });

    try {
      // 1. Audio Stream Acquisition (only if navigator.mediaDevices is available)
      if (!this.mediaStream && navigator.mediaDevices?.getUserMedia) {
        this.mediaStream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
      }

      // 2. Audio Context & Analyser
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (AudioCtx && this.mediaStream) {
        if (!this.audioCtx || this.audioCtx.state === "closed") {
          this.audioCtx = new AudioCtx();
        }
        if (this.audioCtx.state === "suspended") {
          await this.audioCtx.resume();
        }

        const source = this.audioCtx.createMediaStreamSource(this.mediaStream);
        this.analyser = this.audioCtx.createAnalyser();
        this.analyser.fftSize = 512;
        source.connect(this.analyser);
      }

      // 3. Try Transcript-Based Keyword Spotter first; fall back to Web Audio VAD if unavailable
      const startedTranscript = this.initRecognition();
      if (startedTranscript) {
        this.detectionMode = "transcript_based";
        this.setState("LISTENING", "Transcript-based keyword spotting active");
        return true;
      }

      // Functional fallback: Web Audio acoustic Voice-Activity Detection (VAD)
      if (this.analyser) {
        this.startVadFallback();
        this.detectionMode = "vad_fallback";
        this.setState("LISTENING", "VAD voice-activity fallback active (SpeechRecognition unavailable)");
        return true;
      }

      this.detectionMode = "unavailable";
      this.setState("ERROR", "No speech recognition or microphone analyser available");
      return false;
    } catch (err: any) {
      console.warn("WakeWordEngine: start failed", err);
      this.detectionMode = "unavailable";
      voiceCoordinator.releaseMic("wakeword-transcript");
      this.setState("ERROR", err?.message || "Microphone initialization failed");
      return false;
    }
  }

  private startVadFallback(): void {
    this.stopVadFallback();
    this.vadAboveThresholdFrames = 0;
    const threshold = Math.max(0.1, 0.32 - this.config.sensitivity * 0.22);

    this.vadTimer = setInterval(() => {
      if (this.state !== "LISTENING" || this.isExplicitlyStopped) return;
      const level = this.getAudioLevel();
      if (level >= threshold) {
        this.vadAboveThresholdFrames += 1;
        if (this.vadAboveThresholdFrames >= 2) {
          this.vadAboveThresholdFrames = 0;
          this.stopVadFallback();
          this.handleWakeDetected("Voice Activity Fallback");
        }
      } else {
        this.vadAboveThresholdFrames = 0;
      }
    }, 90);
  }

  private stopVadFallback(): void {
    if (this.vadTimer) {
      clearInterval(this.vadTimer);
      this.vadTimer = null;
    }
    this.vadAboveThresholdFrames = 0;
  }

  private initRecognition(): boolean {
    if (typeof window === "undefined") return false;
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      return false;
    }

    if (this.recognition) {
      try {
        this.recognition.abort();
      } catch {}
      this.recognition = null;
    }

    const rec = new SpeechRecognition();
    this.recognition = rec;
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    rec.lang =
      this.config.locale ||
      (this.config.language === "mr"
        ? "mr-IN"
        : this.config.language === "hi"
        ? "hi-IN"
        : "en-IN");

    rec.onresult = (evt: any) => {
      if (this.state !== "LISTENING") return;

      for (let i = evt.resultIndex; i < evt.results.length; ++i) {
        const resultItem = evt.results[i];
        const rawTranscript = (resultItem[0]?.transcript || "").trim();
        const lower = rawTranscript.toLowerCase();
        if (!lower) continue;

        for (const kw of this.config.wakeKeywords) {
          const kwLower = kw.toLowerCase().trim();
          const isAscii = /^[a-z0-9\s]+$/.test(kwLower);
          let matched = false;
          let remaining = "";

          if (isAscii) {
            const escaped = kwLower.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
            const m = rawTranscript.match(new RegExp(`(?:^|\\s)${escaped}(?:[\\s,!?:.\\-]+(.*))?$`, "i"));
            if (m) {
              matched = true;
              remaining = (m[1] || "").trim();
            }
          } else if (lower.includes(kwLower)) {
            matched = true;
            const idx = lower.indexOf(kwLower);
            remaining = rawTranscript.slice(idx + kwLower.length).replace(/^[\s,!?:.\-]+/, "").trim();
          }

          if (matched) {
            if (remaining) {
              // If user spoke a trailing command right after "fusion", capture the full phrase cleanly
              if (resultItem.isFinal) {
                this.clearInlineWakeTimer();
                this.handleWakeDetected(kw, remaining);
              } else {
                this.pendingInlineWake = { keyword: kw, command: remaining };
                if (this.inlineCmdTimer) clearTimeout(this.inlineCmdTimer);
                this.inlineCmdTimer = setTimeout(() => {
                  const pending = this.pendingInlineWake;
                  this.clearInlineWakeTimer();
                  if (pending && this.state === "LISTENING") {
                    this.handleWakeDetected(pending.keyword, pending.command);
                  }
                }, 380);
              }
            } else {
              // Standalone wake word ("fusion"): immediately chime and open listening
              this.clearInlineWakeTimer();
              this.handleWakeDetected(kw, undefined);
            }
            return;
          }
        }
      }
    };

    rec.onerror = (evt: any) => {
      const err = evt.error || "unknown";
      if (err === "no-speech" || err === "aborted") return;
      if (err === "not-allowed") {
        this.setState("ERROR", "Microphone access blocked");
        return;
      }
      // If speech service fails (e.g., offline / network / service-not-allowed), switch to VAD fallback
      if (err === "network" || err === "service-not-allowed") {
        try {
          rec.abort();
        } catch {}
        this.recognition = null;
        if (this.analyser && !this.isExplicitlyStopped) {
          this.detectionMode = "vad_fallback";
          this.startVadFallback();
          this.setState("LISTENING", `VAD fallback (${err})`);
        }
      }
    };

    rec.onend = () => {
      if (this.isExplicitlyStopped) return;
      if (this.state === "LISTENING" && this.config.autoRestart && this.recognition === rec) {
        // Safe auto-restart debounce
        setTimeout(() => {
          if (this.state === "LISTENING" && !this.isExplicitlyStopped && this.recognition === rec) {
            try {
              rec.start();
            } catch {}
          }
        }, 300);
      }
    };

    try {
      rec.start();
      return true;
    } catch (e) {
      console.warn("WakeWordEngine: rec.start error", e);
      this.recognition = null;
      return false;
    }
  }

  private clearInlineWakeTimer(): void {
    if (this.inlineCmdTimer) {
      clearTimeout(this.inlineCmdTimer);
      this.inlineCmdTimer = null;
    }
    this.pendingInlineWake = null;
  }

  /**
   * Releases active recognition/stream cleanly without setting state to DISABLED
   * when handing microphone control to CommandTransceiver.
   */
  public pauseForHandoff(): void {
    this.clearInlineWakeTimer();
    this.stopVadFallback();
    if (this.recognition) {
      try {
        this.recognition.abort();
      } catch {}
      this.recognition = null;
    }
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach((t) => t.stop());
      this.mediaStream = null;
    }
  }

  private handleWakeDetected(keyword: string, remainingCommand?: string): void {
    // Pause wake listener BEFORE triggering command capture so two SpeechRecognition
    // sessions never contend for the microphone simultaneously.
    this.pauseForHandoff();
    voiceCoordinator.releaseMic("wakeword-transcript");

    this.setState("WAKE_DETECTED", keyword);

    // Original activation chime played through shared coordinator (deduplicated)
    voiceCoordinator.playListeningChime();

    // Trigger registered consumer callback (hands off to CommandTransceiver)
    if (this.onTriggerCallback) {
      this.onTriggerCallback(keyword, remainingCommand);
    }

    // Transition to COMMAND_LISTENING
    setTimeout(() => {
      if (this.state === "WAKE_DETECTED") {
        this.setState("COMMAND_LISTENING");
      }
    }, 250);
  }

  public notifyProcessing(): void {
    this.setState("PROCESSING");
  }

  public notifyResponding(): void {
    this.setState("RESPONDING");
  }

  public resumeListening(): void {
    if (this.isExplicitlyStopped) return;
    if (this.state === "LISTENING") return;
    this.start().catch(() => {});
  }

  public stop(): void {
    this.isExplicitlyStopped = true;
    this.clearInlineWakeTimer();
    this.stopVadFallback();
    if (this.recognition) {
      try {
        this.recognition.abort();
      } catch {}
      this.recognition = null;
    }
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach((t) => t.stop());
      this.mediaStream = null;
    }
    if (this.audioCtx && this.audioCtx.state !== "closed") {
      try {
        this.audioCtx.close();
      } catch {}
      this.audioCtx = null;
    }
    this.analyser = null;
    voiceCoordinator.releaseMic("wakeword-transcript");
    this.setState("DISABLED");
  }

  public getAudioLevel(): number {
    if (!this.analyser) return 0;
    const data = new Uint8Array(this.analyser.frequencyBinCount);
    this.analyser.getByteTimeDomainData(data);
    let sum = 0;
    for (let i = 0; i < data.length; i++) {
      const v = (data[i] - 128) / 128;
      sum += v * v;
    }
    const rms = Math.sqrt(sum / data.length);
    return Math.min(1.0, rms * 4.0);
  }
}

export const wakeWordEngine = SovereignWakeWordEngine.getInstance();
