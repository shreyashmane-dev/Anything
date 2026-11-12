"use client";

import React, { useState, useEffect, useRef } from "react";
import { voiceApi } from "@/lib/fusionApi";
import { audioVisualizer } from "@/lib/audio/FusionAudioVisualizer";
import { voiceCoordinator } from "@/lib/audio/VoiceCoordinator";

interface VoiceAssistantPanelProps {
  language: "en" | "mr" | "hi";
  onLanguageChange: (lang: "en" | "mr" | "hi") => void;
  onClose: () => void;
}

export default function VoiceAssistantPanel({
  language,
  onLanguageChange,
  onClose,
}: VoiceAssistantPanelProps) {
  const [isListening, setIsListening] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [synthesizing, setSynthesizing] = useState(false);
  const [backendConfig, setBackendConfig] = useState<any>(null);
  const [wakeWordActive, setWakeWordActive] = useState<boolean>(false);
  const [wakeWordToggling, setWakeWordToggling] = useState<boolean>(false);
  const getPromptForLang = (l: "en" | "mr" | "hi") => {
    if (l === "mr") return "नमस्कार, मी फ्युजन एआय आहे. मी आपली कशी मदत करू शकतो?";
    if (l === "hi") return "नमस्ते कमांडर, फ्यूजन एआई ध्वनि प्रयोगशाला पूरी तरह तैयार है।";
    return "Hello Commander, FUSION-AI voice laboratory is operational.";
  };
  const [testText, setTestText] = useState(getPromptForLang(language));
  const [micLevel, setMicLevel] = useState(0);
  const [statusText, setStatusText] = useState("Speech synthesis and recognition subsystems calibrated.");
  const [voiceEngine, setVoiceEngine] = useState<"sapi5" | "gtts" | "browser">("sapi5");
  const recognitionRef = useRef<any>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    setTestText(getPromptForLang(language));
  }, [language]);

  // Fetch backend voice configuration & wake-word status on mount
  useEffect(() => {
    voiceApi
      .getConfig()
      .then((res) => {
        if (res?.success) {
          setBackendConfig(res);
          setWakeWordActive(!!res.wakeword?.enabled);
        }
      })
      .catch((err) => {
        console.warn("Backend voice config load note:", err);
      });

    voiceApi
      .getWakeWordStatus()
      .then((res) => {
        if (res) {
          setWakeWordActive(!!res.enabled);
        }
      })
      .catch(() => {});
  }, []);

  const handleToggleWakeWord = async () => {
    setWakeWordToggling(true);
    try {
      const nextState = !wakeWordActive;
      const res = await voiceApi.toggleWakeWord(nextState);
      if (res) {
        setWakeWordActive(res.enabled);
        setStatusText(res.enabled ? "Wake-word detection online ('Hey Fusion')." : "Wake-word detection paused.");
      }
    } catch (err: any) {
      setStatusText(`Wake-word toggle failed: ${err.message || err}`);
    } finally {
      setWakeWordToggling(false);
    }
  };

  // Real Web Audio API poll for the voice lab visualizer
  useEffect(() => {
    let animId: number;
    const poll = () => {
      if (audioVisualizer) {
        setMicLevel(audioVisualizer.getAudioLevel());
      }
      animId = requestAnimationFrame(poll);
    };
    animId = requestAnimationFrame(poll);
    return () => cancelAnimationFrame(animId);
  }, []);

  const toggleListen = () => {
    if (isListening) {
      if (recognitionRef.current) {
        recognitionRef.current.stop();
      }
      voiceCoordinator.releaseMic("voice-panel");
      setIsListening(false);
      setStatusText("Voice recognition stopped.");
      return;
    }

    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setStatusText("Web Speech API unavailable in this browser. Please use Chrome, Edge or Safari.");
      return;
    }

    voiceCoordinator.acquireMic("voice-panel", () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {}
        recognitionRef.current = null;
      }
      setIsListening(false);
    });

    try {
      const recognition = new SpeechRecognition();
      recognition.lang = language === "mr" ? "mr-IN" : language === "hi" ? "hi-IN" : "en-IN";
      recognition.continuous = true;
      recognition.interimResults = true;

      recognition.onstart = () => {
        setIsListening(true);
        voiceCoordinator.playListeningChime();
        setStatusText(language === "mr" ? "ऐकत आहे..." : language === "hi" ? "सुन रहा हूँ..." : "Listening to live microphone...");
      };

      recognition.onresult = (event: any) => {
        let currentTranscript = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
          currentTranscript += event.results[i][0].transcript;
        }
        setTranscript(currentTranscript);
        setTestText(currentTranscript);
      };

      recognition.onerror = (event: any) => {
        setStatusText(`Microphone Event: ${event.error}`);
        voiceCoordinator.releaseMic("voice-panel");
        setIsListening(false);
      };

      recognition.onend = () => {
        voiceCoordinator.releaseMic("voice-panel");
        setIsListening(false);
        setStatusText("Speech capture finalized.");
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err: any) {
      voiceCoordinator.releaseMic("voice-panel");
      setStatusText(`Hardware error: ${err.message}`);
      setIsListening(false);
    }
  };

  const handleSynthesize = async () => {
    if (!testText.trim() || synthesizing) return;

    const token = voiceCoordinator.beginPlaybackSession();
    setSynthesizing(true);
    setStatusText("Synthesizing neural speech audio...");

    if (audioVisualizer && audioRef.current) {
      audioVisualizer.attachAudioElement(audioRef.current);
    }

    await voiceCoordinator.speakChunked({
      text: testText,
      language,
      audioEl: audioRef.current,
      token,
      synthesize: (req) => voiceApi.synthesizeSpeech(req),
      onChunkPlay: (_idx, provider) => {
        setStatusText(`Playing ${provider} speech...`);
      },
      onEnd: () => {
        setSynthesizing(false);
        setStatusText("Speech synthesis completed.");
      },
    });
  };

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 880 }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#20E6D0" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
              </svg>
              <span>Voice & Speech Acoustics Laboratory</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Configure speech recognition, local neural text-to-speech engines, bilingual Marathi/English phonetics, and audio devices
            </p>
          </div>
          <div className="fusion-workspace-actions">
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {/* Status Strip */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "10px 14px", borderRadius: 8, background: "rgba(0, 217, 255, 0.08)", border: "1px solid rgba(0, 217, 255, 0.2)", marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span className="sidebar-pulse-dot" />
            <span style={{ fontSize: 12, color: "#F4F7FC" }}>{statusText}</span>
          </div>
          <span className="fusion-badge cyan">
            Web Audio API 48kHz
          </span>
        </div>

        {/* Configuration Row */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginBottom: 16 }}>
          <div style={{ padding: 14, borderRadius: 10, background: "rgba(7, 17, 31, 0.6)", border: "1px solid var(--border-subtle)" }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", display: "block", marginBottom: 6 }}>
              Acoustic Language Model
            </label>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                onClick={() => onLanguageChange("en")}
                className={`fusion-btn-secondary ${language === "en" ? "active" : ""}`}
                style={{ flex: 1, borderColor: language === "en" ? "var(--accent-cyan)" : undefined, color: language === "en" ? "var(--accent-cyan)" : undefined }}
              >
                English
              </button>
              <button
                type="button"
                onClick={() => onLanguageChange("mr")}
                className={`fusion-btn-secondary ${language === "mr" ? "active" : ""}`}
                style={{ flex: 1, borderColor: language === "mr" ? "var(--accent-amber)" : undefined, color: language === "mr" ? "var(--accent-amber)" : undefined }}
              >
                मराठी
              </button>
              <button
                type="button"
                onClick={() => onLanguageChange("hi")}
                className={`fusion-btn-secondary ${language === "hi" ? "active" : ""}`}
                style={{ flex: 1, borderColor: language === "hi" ? "#10b981" : undefined, color: language === "hi" ? "#10b981" : undefined }}
              >
                हिंदी
              </button>
            </div>
          </div>

          <div style={{ padding: 14, borderRadius: 10, background: "rgba(7, 17, 31, 0.6)", border: "1px solid var(--border-subtle)" }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", display: "block", marginBottom: 6 }}>
              Speech Synthesis Pipeline
            </label>
            <select
              value={voiceEngine}
              onChange={(e) => setVoiceEngine(e.target.value as any)}
              style={{ width: "100%", background: "#07111F", border: "1px solid var(--border-subtle)", borderRadius: 8, color: "#F4F7FC", padding: "8px 10px", fontSize: 12 }}
            >
              <option value="browser">Browser Neural Speech API (Web Speech)</option>
              <option value="sapi5">Windows Local SAPI5 Direct Voice</option>
              <option value="gtts">Google Cloud Neural Speech Fallback</option>
            </select>
          </div>
        </div>

        {/* Phase 9 Backend Voice & Wake-Word Architecture Telemetry */}
        <div style={{ padding: "12px 14px", borderRadius: 10, background: "rgba(10, 25, 47, 0.7)", border: "1px solid rgba(32, 230, 208, 0.25)", marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 12, fontWeight: 700, color: "#20E6D0", textTransform: "uppercase", letterSpacing: 0.5 }}>
                Local Voice Subsystem (Phase 9)
              </span>
              <span className="fusion-badge green" style={{ fontSize: 10 }}>₹0 Spend Local AI</span>
            </div>
            <button
              type="button"
              onClick={handleToggleWakeWord}
              disabled={wakeWordToggling}
              className={`fusion-btn-secondary ${wakeWordActive ? "active" : ""}`}
              style={{
                padding: "4px 10px",
                fontSize: 11,
                borderColor: wakeWordActive ? "#10b981" : "rgba(255,255,255,0.2)",
                color: wakeWordActive ? "#10b981" : "#94a3b8",
              }}
            >
              {wakeWordToggling ? "Switching..." : wakeWordActive ? "🟢 Wake-Word Active" : "⚪ Wake-Word Inactive"}
            </button>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 10, fontSize: 11, color: "var(--text-secondary)" }}>
            <div>
              <span style={{ display: "block", color: "#64748b", fontSize: 10 }}>Active STT</span>
              <strong style={{ color: "#F4F7FC" }}>{backendConfig?.active_stt || "whisper / speech_rec"}</strong>
            </div>
            <div>
              <span style={{ display: "block", color: "#64748b", fontSize: 10 }}>Active TTS</span>
              <strong style={{ color: "#F4F7FC" }}>{backendConfig?.active_tts || "pyttsx3 / sapi5"}</strong>
            </div>
            <div>
              <span style={{ display: "block", color: "#64748b", fontSize: 10 }}>Wake Phrases</span>
              <strong style={{ color: "#F4F7FC" }}>&quot;Rise&quot;, &quot;Hey Fusion&quot;, &quot;हॅलो फ्युजन&quot;</strong>
            </div>
            <div>
              <span style={{ display: "block", color: "#64748b", fontSize: 10 }}>Audio Payload Limit</span>
              <strong style={{ color: "#F4F7FC" }}>15 MB (WAV/MP3/WebM/OGG)</strong>
            </div>
          </div>
        </div>

        {/* Audio Visualizer & Spectrum Meter */}
        <div style={{ padding: 16, borderRadius: 12, background: "#020408", border: "1px solid var(--border-subtle)", marginBottom: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <span style={{ fontSize: 11, fontWeight: 600, color: "var(--text-secondary)", textTransform: "uppercase" }}>
              Real-Time Frequency Telemetry
            </span>
            <span style={{ fontSize: 11, fontFamily: "monospace", color: "var(--accent-cyan)" }}>
              Level: {Math.round(micLevel * 100)}%
            </span>
          </div>

          {/* Equalizer Bars */}
          <div style={{ display: "flex", alignItems: "center", gap: 4, height: 42, justifyContent: "center" }}>
            {Array.from({ length: 32 }).map((_, i) => {
              const h = Math.max(4, Math.sin((i / 32) * Math.PI) * (micLevel * 38 + 4) + (isListening ? Math.random() * 12 : 0));
              return (
                <div
                  key={i}
                  style={{
                    width: 5,
                    height: `${h}px`,
                    borderRadius: 2,
                    background: i < 10 ? "#1677FF" : i < 22 ? "#00D9FF" : "#20E6D0",
                    transition: "height 0.05s ease",
                  }}
                />
              );
            })}
          </div>
        </div>

        {/* Test Speech Formulation & Trigger */}
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)" }}>
            Voice Calibration Phrase / Directive
          </label>
          <textarea
            rows={2}
            value={testText}
            onChange={(e) => setTestText(e.target.value)}
            className="fusion-search-bar fusion-search-input"
            style={{ padding: "8px 12px", borderRadius: 8, resize: "none" }}
          />

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <button
              type="button"
              onClick={toggleListen}
              className={`fusion-btn-secondary ${isListening ? "active" : ""}`}
              style={{
                borderColor: isListening ? "#f43f5e" : undefined,
                color: isListening ? "#f43f5e" : undefined,
              }}
            >
              {isListening ? "⏹ Stop Listening" : "🎤 Test Microphone Stream"}
            </button>

            <button
              type="button"
              onClick={handleSynthesize}
              disabled={synthesizing || !testText.trim()}
              className="fusion-btn-primary"
            >
              {synthesizing ? "Synthesizing..." : "🔊 Synthesize & Play"}
            </button>
          </div>
        </div>

        <audio ref={audioRef} style={{ display: "none" }} />
      </div>
    </div>
  );
}
