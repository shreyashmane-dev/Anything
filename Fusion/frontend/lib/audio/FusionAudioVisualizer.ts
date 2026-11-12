/**
 * FUSION-AI — Multi-Frequency Web Audio API Frequency & Amplitude Analyzer
 * 
 * Extracts real-time frequency bands (bass, midrange, treble) and overall amplitude
 * from live microphone input and HTMLAudioElement TTS speech playback.
 */

export interface AudioSpectrumBands {
  level: number;
  bass: number;
  mid: number;
  treble: number;
}

export class FusionAudioVisualizer {
  private audioCtx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private dataArray: Uint8Array<ArrayBuffer> | null = null;
  private micSource: MediaStreamAudioSourceNode | null = null;
  private elementSource: MediaElementAudioSourceNode | null = null;
  private isListeningToMic: boolean = false;
  private isListeningToElement: boolean = false;

  private ensureContext(): AudioContext {
    if (!this.audioCtx) {
      const AudioContextClass = window.AudioContext || (window as any).webkitAudioContext;
      this.audioCtx = new AudioContextClass();
    }
    if (this.audioCtx.state === "suspended") {
      this.audioCtx.resume();
    }
    if (!this.analyser) {
      this.analyser = this.audioCtx.createAnalyser();
      this.analyser.fftSize = 256;
      this.analyser.smoothingTimeConstant = 0.82;
      const bufferLength = this.analyser.frequencyBinCount;
      this.dataArray = new Uint8Array(bufferLength);
    }
    return this.audioCtx;
  }

  /**
   * Connect microphone stream to the real-time audio analyzer
   */
  public attachMediaStream(stream: MediaStream): void {
    try {
      this.ensureContext();
      if (!this.audioCtx || !this.analyser) return;

      if (this.micSource) {
        this.micSource.disconnect();
      }

      this.micSource = this.audioCtx.createMediaStreamSource(stream);
      this.micSource.connect(this.analyser);
      this.isListeningToMic = true;
    } catch (err) {
      console.warn("Failed to attach microphone stream to audio visualizer:", err);
    }
  }

  /**
   * Disconnect microphone stream
   */
  public detachMediaStream(): void {
    if (this.micSource) {
      try {
        this.micSource.disconnect();
      } catch {}
      this.micSource = null;
    }
    this.isListeningToMic = false;
  }

  /**
   * Connect HTMLAudioElement (TTS playback) to the analyzer
   */
  public attachAudioElement(audioElement: HTMLAudioElement): void {
    try {
      this.ensureContext();
      if (!this.audioCtx || !this.analyser) return;

      if (!this.elementSource) {
        this.elementSource = this.audioCtx.createMediaElementSource(audioElement);
        this.elementSource.connect(this.analyser);
        this.analyser.connect(this.audioCtx.destination);
      }
      this.isListeningToElement = true;
    } catch (err) {
      console.warn("Failed to attach audio element to visualizer:", err);
    }
  }

  /**
   * Get normalized overall audio energy level [0.0, 1.0]
   */
  public getAudioLevel(): number {
    return this.getSpectrumBands().level;
  }

  /**
   * Get decomposed multi-frequency spectrum bands
   */
  public getSpectrumBands(): AudioSpectrumBands {
    if (!this.analyser || !this.dataArray) {
      return { level: 0.0, bass: 0.0, mid: 0.0, treble: 0.0 };
    }

    this.analyser.getByteFrequencyData(this.dataArray);
    const len = this.dataArray.length;

    // Split bins into bass (0-15%), mid (15-60%), treble (60-100%)
    const bassEnd = Math.floor(len * 0.15);
    const midEnd = Math.floor(len * 0.60);

    let bassSum = 0;
    for (let i = 0; i < bassEnd; i++) {
      bassSum += this.dataArray[i];
    }
    const bass = Math.min(1.0, (bassSum / (bassEnd * 128)) ** 1.3);

    let midSum = 0;
    for (let i = bassEnd; i < midEnd; i++) {
      midSum += this.dataArray[i];
    }
    const mid = Math.min(1.0, (midSum / ((midEnd - bassEnd) * 110)) ** 1.3);

    let trebleSum = 0;
    for (let i = midEnd; i < len; i++) {
      trebleSum += this.dataArray[i];
    }
    const treble = Math.min(1.0, (trebleSum / ((len - midEnd) * 96)) ** 1.3);

    const overall = Math.min(1.0, bass * 0.45 + mid * 0.35 + treble * 0.20);

    return {
      level: overall,
      bass,
      mid,
      treble,
    };
  }

  public dispose(): void {
    this.detachMediaStream();
    if (this.elementSource) {
      try {
        this.elementSource.disconnect();
      } catch {}
      this.elementSource = null;
    }
    if (this.audioCtx && this.audioCtx.state !== "closed") {
      this.audioCtx.close().catch(() => {});
    }
    this.audioCtx = null;
    this.analyser = null;
    this.dataArray = null;
  }
}

export const audioVisualizer = typeof window !== "undefined" ? new FusionAudioVisualizer() : null;
