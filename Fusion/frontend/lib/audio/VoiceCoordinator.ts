"use client";

/**
 * FUSION-AI — Sovereign Voice & Audio Coordinator
 *
 * Enforces single-owner microphone arbitration, duplicate-free audio playback,
 * and an original Web Audio API listening activation chime across all HUD components.
 */

export type MicOwner =
  | "wakeword-transcript"
  | "wakeword-vad"
  | "command-transceiver"
  | "voice-panel"
  | "diagnostics-test"
  | "settings-mic-test";

interface MicLease {
  owner: MicOwner;
  release: () => void;
}

class SovereignVoiceCoordinator {
  private static instance: SovereignVoiceCoordinator;
  private activeMicLease: MicLease | null = null;
  private activeAudioElement: HTMLAudioElement | null = null;
  private activePlaybackToken = 0;
  private audioCtx: AudioContext | null = null;
  private lastChimeTimestamp = 0;
  private readonly defaultSpeechRate = 1.25;
  private readonly defaultSpeechPitch = 1.0;

  private constructor() {}

  public getSpeechPreferences(): { rate: number; pitch: number } {
    if (typeof window === "undefined") {
      return { rate: this.defaultSpeechRate, pitch: this.defaultSpeechPitch };
    }
    try {
      const rawRate = parseFloat(window.localStorage.getItem("fusion.tts_speed") || "");
      const rawPitch = parseFloat(window.localStorage.getItem("fusion.tts_pitch") || "");
      const rate = Number.isFinite(rawRate) ? Math.max(0.6, Math.min(2.0, rawRate)) : this.defaultSpeechRate;
      const pitch = Number.isFinite(rawPitch) ? Math.max(0.6, Math.min(1.5, rawPitch)) : this.defaultSpeechPitch;
      return { rate, pitch };
    } catch {
      return { rate: this.defaultSpeechRate, pitch: this.defaultSpeechPitch };
    }
  }

  public setSpeechPreferences(prefs: { rate?: number; pitch?: number }): void {
    if (typeof window === "undefined") return;
    try {
      if (typeof prefs.rate === "number" && Number.isFinite(prefs.rate)) {
        const clamped = Math.max(0.6, Math.min(2.0, prefs.rate));
        window.localStorage.setItem("fusion.tts_speed", clamped.toFixed(2));
      }
      if (typeof prefs.pitch === "number" && Number.isFinite(prefs.pitch)) {
        const clamped = Math.max(0.6, Math.min(1.5, prefs.pitch));
        window.localStorage.setItem("fusion.tts_pitch", clamped.toFixed(2));
      }
    } catch {
      // Ignore storage quota / private mode failures
    }
  }

  public static getInstance(): SovereignVoiceCoordinator {
    if (!SovereignVoiceCoordinator.instance) {
      SovereignVoiceCoordinator.instance = new SovereignVoiceCoordinator();
    }
    return SovereignVoiceCoordinator.instance;
  }

  private getAudioContext(): AudioContext | null {
    if (typeof window === "undefined") return null;
    const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
    if (!AudioCtx) return null;
    if (!this.audioCtx || this.audioCtx.state === "closed") {
      this.audioCtx = new AudioCtx();
    }
    if (this.audioCtx.state === "suspended") {
      this.audioCtx.resume().catch(() => {});
    }
    return this.audioCtx;
  }

  /**
   * Acquires exclusive microphone ownership for a listener.
   * Stops and cleans up any currently active listener first to avoid simultaneous
   * SpeechRecognition instances or contending getUserMedia streams.
   */
  public acquireMic(owner: MicOwner, onRelease: () => void): void {
    if (this.activeMicLease && this.activeMicLease.owner !== owner) {
      const previous = this.activeMicLease;
      this.activeMicLease = null;
      try {
        previous.release();
      } catch {
        // Ignore errors tearing down previous listener
      }
    }
    this.activeMicLease = { owner, release: onRelease };
  }

  public releaseMic(owner: MicOwner): void {
    if (this.activeMicLease && this.activeMicLease.owner === owner) {
      this.activeMicLease = null;
    }
  }

  public getActiveMicOwner(): MicOwner | null {
    return this.activeMicLease?.owner ?? null;
  }

  /**
   * Immediately halts all active TTS audio elements and Web Speech synthesis,
   * and invalidates any in-flight async playback requests.
   */
  public stopAllAudio(): number {
    this.activePlaybackToken += 1;

    if (this.activeAudioElement) {
      try {
        this.activeAudioElement.pause();
        this.activeAudioElement.currentTime = 0;
      } catch {}
      this.activeAudioElement = null;
    }

    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {}
    }

    return this.activePlaybackToken;
  }

  /**
   * Reserves an exclusive playback token before starting an async TTS request
   * so superseded responses cannot play over newer audio.
   */
  public beginPlaybackSession(): number {
    return this.stopAllAudio();
  }

  public isCurrentPlaybackToken(token: number): boolean {
    return token === this.activePlaybackToken;
  }

  /**
   * Plays an audio element exclusively if its token is still current.
   */
  public async playAudioElement(
    audioEl: HTMLAudioElement,
    src: string,
    token?: number,
    options?: { playbackRate?: number }
  ): Promise<boolean> {
    const activeToken = token ?? this.stopAllAudio();
    if (activeToken !== this.activePlaybackToken) return false;

    if (this.activeAudioElement && this.activeAudioElement !== audioEl) {
      try {
        this.activeAudioElement.pause();
        this.activeAudioElement.currentTime = 0;
      } catch {}
    }

    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {}
    }

    this.activeAudioElement = audioEl;
    audioEl.src = src;
    const targetRate = Math.max(0.6, Math.min(2.0, options?.playbackRate ?? 1.0));
    try {
      (audioEl as any).preservesPitch = true;
      (audioEl as any).webkitPreservesPitch = true;
      audioEl.playbackRate = targetRate;
    } catch {}
    try {
      await audioEl.play();
      // Some browsers reset playbackRate on load/play unless re-applied immediately
      try {
        audioEl.playbackRate = targetRate;
      } catch {}
      return true;
    } catch {
      return false;
    }
  }

  /**
   * Splits spoken text into natural sentence chunks (~160 chars max) so multi-sentence
   * replies begin speaking rapidly on chunk 1 while prefetching later chunks in parallel.
   */
  public splitSpeechChunks(text: string, maxChunkLen = 170): string[] {
    const clean = this.sanitizeForSpeech(text) || (text || "").trim();
    if (!clean) return [];
    if (clean.length <= maxChunkLen) return [clean];

    const sentences = clean.split(/(?<=[.!?।])\s+/).filter(Boolean);
    const chunks: string[] = [];
    let current = "";
    for (const s of sentences) {
      if (!current) {
        current = s;
      } else if (current.length + 1 + s.length <= maxChunkLen) {
        current = `${current} ${s}`;
      } else {
        chunks.push(current);
        current = s;
      }
    }
    if (current) chunks.push(current);
    return chunks.length > 0 ? chunks : [clean];
  }

  /**
   * Speaks arbitrary-length text smoothly:
   * - Splits into natural sentence chunks with parallel prefetch of the next chunk
   * - Applies crisp neural rate on backend + exact pitch-preserving playbackRate in browser
   * - Falls back cleanly to Web SpeechSynthesis when needed
   */
  public async speakChunked(params: {
    text: string;
    language: "en" | "mr" | "hi";
    audioEl: HTMLAudioElement | null;
    token: number;
    rate?: number;
    pitch?: number;
    synthesize: (req: { text: string; language: "en" | "mr" | "hi"; rate: number; pitch: number }) => Promise<{
      audio_base64?: string;
      format?: string;
      mime_type?: string;
      provider?: string;
    }>;
    onChunkPlay?: (chunkIndex: number, provider: string) => void;
    onEnd?: () => void;
  }): Promise<void> {
    const { text, language, audioEl, token, synthesize, onChunkPlay, onEnd } = params;
    const prefs = this.getSpeechPreferences();
    const desiredRate = Math.max(0.6, Math.min(2.0, params.rate ?? prefs.rate));
    const desiredPitch = Math.max(0.6, Math.min(1.5, params.pitch ?? prefs.pitch));

    // Keep neural engine prosody clean (max ~1.22x) and achieve true cadence via preservesPitch playbackRate
    const synthRate = desiredRate > 1.0 ? Math.min(1.22, desiredRate) : desiredRate;
    const playbackRate = Math.max(0.8, Math.min(1.8, desiredRate / synthRate));
    const langTag = language === "mr" ? "mr-IN" : language === "hi" ? "hi-IN" : "en-US";

    const chunks = this.splitSpeechChunks(text);
    if (!chunks.length || !audioEl) {
      if (!audioEl && chunks.length) {
        this.speakFallback(text, langTag, { token, rate: desiredRate, pitch: desiredPitch, onEnd });
      } else {
        onEnd?.();
      }
      return;
    }

    const playSingleAudio = async (src: string): Promise<boolean> => {
      return new Promise<boolean>(async (resolve) => {
        if (!this.isCurrentPlaybackToken(token)) {
          resolve(false);
          return;
        }
        const handleDone = () => {
          audioEl.removeEventListener("ended", handleDone);
          audioEl.removeEventListener("error", handleErr);
          resolve(true);
        };
        const handleErr = () => {
          audioEl.removeEventListener("ended", handleDone);
          audioEl.removeEventListener("error", handleErr);
          resolve(false);
        };
        audioEl.addEventListener("ended", handleDone, { once: true });
        audioEl.addEventListener("error", handleErr, { once: true });
        const started = await this.playAudioElement(audioEl, src, token, { playbackRate });
        if (!started) {
          audioEl.removeEventListener("ended", handleDone);
          audioEl.removeEventListener("error", handleErr);
          resolve(false);
        }
      });
    };

    try {
      let nextPromise: Promise<any> | null = synthesize({
        text: chunks[0],
        language,
        rate: synthRate,
        pitch: desiredPitch,
      });

      for (let i = 0; i < chunks.length; i++) {
        if (!this.isCurrentPlaybackToken(token)) return;
        const ttsRes = await nextPromise;
        if (!this.isCurrentPlaybackToken(token)) return;

        // Immediately start synthesizing next chunk while playing current chunk
        nextPromise =
          i + 1 < chunks.length
            ? synthesize({ text: chunks[i + 1], language, rate: synthRate, pitch: desiredPitch })
            : null;

        if (ttsRes?.audio_base64 && ttsRes.provider !== "mock") {
          const mime = ttsRes.mime_type || `audio/${ttsRes.format || "wav"}`;
          onChunkPlay?.(i, ttsRes.provider || "local");
          const ok = await playSingleAudio(`data:${mime};base64,${ttsRes.audio_base64}`);
          if (!ok && this.isCurrentPlaybackToken(token)) {
            this.speakFallback(chunks.slice(i).join(" "), langTag, {
              token,
              rate: desiredRate,
              pitch: desiredPitch,
              onEnd,
            });
            return;
          }
        } else {
          this.speakFallback(chunks.slice(i).join(" "), langTag, {
            token,
            rate: desiredRate,
            pitch: desiredPitch,
            onEnd,
          });
          return;
        }
      }
      if (this.isCurrentPlaybackToken(token)) {
        onEnd?.();
      }
    } catch {
      if (this.isCurrentPlaybackToken(token)) {
        this.speakFallback(text, langTag, { token, rate: desiredRate, pitch: desiredPitch, onEnd });
      }
    }
  }

  /**
   * Strips markdown symbols and raw URLs so spoken audio stays clean and conversational.
   */
  public sanitizeForSpeech(text: string): string {
    return (text || "")
      .replace(/\[([^\]]+)\]\(https?:\/\/[^\)]+\)/g, "$1")
      .replace(/https?:\/\/\S+/g, "")
      .replace(/[`*_~>#]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  /**
   * Selects the clearest natural/neural browser voice available for the requested locale.
   */
  public selectBestVoice(lang: string): SpeechSynthesisVoice | null {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
    const voices = window.speechSynthesis.getVoices() || [];
    if (!voices.length) return null;

    const baseLang = (lang || "en").split("-")[0].toLowerCase();
    const matching = voices.filter((v) => v.lang.toLowerCase().startsWith(baseLang));
    const pool = matching.length > 0 ? matching : voices;

    const preferredPatterns = [
      /online \(natural\)/i,
      /\bava\b|\bemma\b|\baria\b|\bjenny\b|\bneerja\b|\bswara\b|\baarohi\b/i,
      /google\s+(us|uk)\s+english\s+female|google\s+us\s+english|google\s+हिन्दी/i,
      /natural|neural|zira|hazel|heera/i,
    ];

    for (const pat of preferredPatterns) {
      const hit = pool.find((v) => pat.test(v.name));
      if (hit) return hit;
    }

    return pool.find((v) => !/david/i.test(v.name)) || pool[0] || null;
  }

  /**
   * Speaks text via browser SpeechSynthesis with natural voice selection & duplicate suppression.
   */
  public speakFallback(
    text: string,
    lang: string,
    options?: { rate?: number; pitch?: number; onEnd?: () => void; token?: number }
  ): boolean {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return false;
    const token = options?.token ?? this.stopAllAudio();
    if (token !== this.activePlaybackToken) return false;

    try {
      window.speechSynthesis.cancel();
    } catch {}

    const prefs = this.getSpeechPreferences();
    const spokenText = this.sanitizeForSpeech(text) || text;
    const utter = new SpeechSynthesisUtterance(spokenText);
    utter.lang = lang;
    const bestVoice = this.selectBestVoice(lang);
    if (bestVoice) utter.voice = bestVoice;
    utter.rate = options?.rate ?? prefs.rate;
    utter.pitch = options?.pitch ?? prefs.pitch;
    let settled = false;
    const settle = () => {
      if (settled) return;
      settled = true;
      options?.onEnd?.();
    };
    const watchdog = window.setTimeout(settle, Math.max(4000, Math.min(25000, spokenText.length * 110)));
    utter.onend = () => {
      window.clearTimeout(watchdog);
      settle();
    };
    utter.onerror = () => {
      window.clearTimeout(watchdog);
      settle();
    };
    try {
      window.speechSynthesis.resume();
    } catch {}
    window.speechSynthesis.speak(utter);
    return true;
  }

  /**
   * Short, original two-note harmonic listening activation chime (~220 ms)
   * synthesized cleanly with Web Audio API. Debounced to prevent duplicate chimes.
   */
  public playListeningChime(): void {
    const nowMs = Date.now();
    if (nowMs - this.lastChimeTimestamp < 450) return;
    this.lastChimeTimestamp = nowMs;

    const ctx = this.getAudioContext();
    if (!ctx) return;

    try {
      const start = ctx.currentTime + 0.01;
      const master = ctx.createGain();
      master.gain.setValueAtTime(0.0001, start);
      master.gain.exponentialRampToValueAtTime(0.11, start + 0.025);
      master.gain.exponentialRampToValueAtTime(0.0001, start + 0.24);
      master.connect(ctx.destination);

      // First note: D5 (587.33 Hz) -> warm initial cue
      const osc1 = ctx.createOscillator();
      osc1.type = "sine";
      osc1.frequency.setValueAtTime(587.33, start);
      osc1.frequency.exponentialRampToValueAtTime(659.25, start + 0.075);

      const gain1 = ctx.createGain();
      gain1.gain.setValueAtTime(0.85, start);
      gain1.gain.exponentialRampToValueAtTime(0.001, start + 0.13);
      osc1.connect(gain1);
      gain1.connect(master);

      // Second shimmer note: A5 (880 Hz) -> crisp upward fifth confirmation
      const osc2 = ctx.createOscillator();
      osc2.type = "triangle";
      osc2.frequency.setValueAtTime(880.0, start + 0.075);
      osc2.frequency.exponentialRampToValueAtTime(987.77, start + 0.21);

      const gain2 = ctx.createGain();
      gain2.gain.setValueAtTime(0.0001, start);
      gain2.gain.setValueAtTime(0.0001, start + 0.07);
      gain2.gain.exponentialRampToValueAtTime(0.7, start + 0.095);
      gain2.gain.exponentialRampToValueAtTime(0.001, start + 0.24);
      osc2.connect(gain2);
      gain2.connect(master);

      osc1.start(start);
      osc1.stop(start + 0.14);
      osc2.start(start + 0.07);
      osc2.stop(start + 0.25);
    } catch {
      // Non-fatal if browser autoplay policy blocks audio context before gesture
    }
  }
}

export const voiceCoordinator = SovereignVoiceCoordinator.getInstance();
