"use client";

import React, { useState, useEffect, useRef } from "react";
import { wakeWordEngine, WakeWordState, type WakeDetectionMode } from "@/lib/audio/WakeWordEngine";
import { voiceCoordinator } from "@/lib/audio/VoiceCoordinator";

interface VoiceDiagnosticsModalProps {
  isOpen: boolean;
  onClose: () => void;
  language: "en" | "mr" | "hi";
  onLanguageChange: (lang: "en" | "mr" | "hi") => void;
}

export default function VoiceDiagnosticsModal({
  isOpen,
  onClose,
  language,
  onLanguageChange,
}: VoiceDiagnosticsModalProps) {
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>("");
  const [hasSpeechRecognition, setHasSpeechRecognition] = useState(false);
  const [hasAudioContext, setHasAudioContext] = useState(false);
  const [micPermission, setMicPermission] = useState<string>("checking");
  const [wakeState, setWakeState] = useState<WakeWordState>("DISABLED");
  const [wakeDetectionMode, setWakeDetectionMode] = useState<WakeDetectionMode>("unavailable");
  const [audioLevel, setAudioLevel] = useState<number>(0);
  const [testResult, setTestResult] = useState<string>("");
  const [isTesting, setIsTesting] = useState(false);

  const animFrameRef = useRef<number | null>(null);
  const testRecRef = useRef<any>(null);

  useEffect(() => {
    if (!isOpen) return;

    // Check APIs
    if (typeof window !== "undefined") {
      setHasSpeechRecognition(
        "SpeechRecognition" in window || "webkitSpeechRecognition" in window
      );
      setHasAudioContext(
        "AudioContext" in window || "webkitAudioContext" in window
      );

      // Check devices
      if (navigator.mediaDevices?.enumerateDevices) {
        navigator.mediaDevices
          .enumerateDevices()
          .then((devs) => {
            const audioInputs = devs.filter((d) => d.kind === "audioinput");
            setDevices(audioInputs);
            if (audioInputs.length > 0 && !selectedDeviceId) {
              setSelectedDeviceId(audioInputs[0].deviceId);
            }
          })
          .catch(() => {});
      }

      // Check mic permission
      if (navigator.permissions && (navigator.permissions as any).query) {
        (navigator.permissions as any)
          .query({ name: "microphone" })
          .then((p: any) => {
            setMicPermission(p.state);
            p.onchange = () => setMicPermission(p.state);
          })
          .catch(() => setMicPermission("unknown"));
      } else {
        setMicPermission("unknown");
      }
    }

    // Subscribe to WakeWordEngine state & detection mode
    const unsub = wakeWordEngine.subscribe((state, _detail, mode) => {
      setWakeState(state);
      if (mode) setWakeDetectionMode(mode);
    });

    // Audio level meter loop
    const updateLevel = () => {
      const level = wakeWordEngine.getAudioLevel();
      setAudioLevel(level);
      animFrameRef.current = requestAnimationFrame(updateLevel);
    };
    animFrameRef.current = requestAnimationFrame(updateLevel);

    return () => {
      unsub();
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      if (testRecRef.current) {
        try {
          testRecRef.current.abort();
        } catch {}
      }
      voiceCoordinator.releaseMic("diagnostics-test");
    };
  }, [isOpen, selectedDeviceId]);

  const handleTestRecognition = () => {
    if (typeof window === "undefined") return;
    const SpeechRec =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setTestResult("SpeechRecognition not supported in this browser; VAD RMS fallback is used in Wake-Word mode.");
      return;
    }

    if (isTesting) {
      if (testRecRef.current) {
        try {
          testRecRef.current.stop();
        } catch {}
      }
      voiceCoordinator.releaseMic("diagnostics-test");
      setIsTesting(false);
      return;
    }

    voiceCoordinator.acquireMic("diagnostics-test", () => {
      if (testRecRef.current) {
        try {
          testRecRef.current.abort();
        } catch {}
        testRecRef.current = null;
      }
      setIsTesting(false);
    });

    setIsTesting(true);
    setTestResult("Listening... Speak a phrase into your microphone...");

    const rec = new SpeechRec();
    testRecRef.current = rec;
    rec.continuous = false;
    rec.interimResults = true;
    rec.lang = language === "mr" ? "mr-IN" : language === "hi" ? "hi-IN" : "en-IN";

    rec.onresult = (evt: any) => {
      let phrase = "";
      for (let i = evt.resultIndex; i < evt.results.length; ++i) {
        phrase += evt.results[i][0].transcript;
      }
      setTestResult(`Heard: "${phrase}"`);
    };

    rec.onerror = (evt: any) => {
      setTestResult(`Test error: ${evt.error || "unknown"}`);
      voiceCoordinator.releaseMic("diagnostics-test");
      setIsTesting(false);
    };

    rec.onend = () => {
      voiceCoordinator.releaseMic("diagnostics-test");
      setIsTesting(false);
    };

    try {
      rec.start();
    } catch (e: any) {
      setTestResult(`Failed to start: ${e.message}`);
      voiceCoordinator.releaseMic("diagnostics-test");
      setIsTesting(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 100,
        background: "rgba(3, 7, 18, 0.8)",
        backdropFilter: "blur(12px)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "20px",
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: "100%",
          maxWidth: "580px",
          background: "rgba(7, 18, 36, 0.95)",
          border: "1px solid rgba(0, 240, 255, 0.3)",
          borderRadius: "18px",
          padding: "24px",
          boxShadow: "0 12px 48px rgba(0, 0, 0, 0.8), 0 0 24px rgba(0, 240, 255, 0.15)",
          display: "flex",
          flexDirection: "column",
          gap: "18px",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <span
              style={{
                width: 10,
                height: 10,
                borderRadius: "50%",
                background: "var(--fusion-cyan)",
                boxShadow: "0 0 10px var(--fusion-cyan)",
              }}
            />
            <h3 style={{ margin: 0, fontSize: "16px", color: "#f8fafc", fontWeight: 600 }}>
              Voice & Wake-Word Hardware Diagnostics
            </h3>
          </div>
          <button
            onClick={onClose}
            style={{
              background: "transparent",
              border: "none",
              color: "#94a3b8",
              fontSize: "18px",
              cursor: "pointer",
            }}
          >
            ✕
          </button>
        </div>

        {/* API Support Badges */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "10px" }}>
          <div
            style={{
              padding: "10px",
              borderRadius: "10px",
              background: "rgba(11, 23, 44, 0.6)",
              border: `1px solid ${hasSpeechRecognition ? "rgba(16, 185, 129, 0.4)" : "rgba(239, 68, 68, 0.4)"}`,
            }}
          >
            <div style={{ fontSize: "10.5px", color: "#94a3b8" }}>Speech Recognition</div>
            <div style={{ fontSize: "12px", color: hasSpeechRecognition ? "#10b981" : "#ef4444", fontWeight: 600 }}>
              {hasSpeechRecognition ? "✓ Supported" : "✗ Missing"}
            </div>
          </div>

          <div
            style={{
              padding: "10px",
              borderRadius: "10px",
              background: "rgba(11, 23, 44, 0.6)",
              border: `1px solid ${hasAudioContext ? "rgba(16, 185, 129, 0.4)" : "rgba(239, 68, 68, 0.4)"}`,
            }}
          >
            <div style={{ fontSize: "10.5px", color: "#94a3b8" }}>Web Audio API</div>
            <div style={{ fontSize: "12px", color: hasAudioContext ? "#10b981" : "#ef4444", fontWeight: 600 }}>
              {hasAudioContext ? "✓ Active" : "✗ Inactive"}
            </div>
          </div>

          <div
            style={{
              padding: "10px",
              borderRadius: "10px",
              background: "rgba(11, 23, 44, 0.6)",
              border: `1px solid ${micPermission === "granted" ? "rgba(16, 185, 129, 0.4)" : "rgba(245, 158, 11, 0.4)"}`,
            }}
          >
            <div style={{ fontSize: "10.5px", color: "#94a3b8" }}>Mic Permission</div>
            <div
              style={{
                fontSize: "12px",
                color: micPermission === "granted" ? "#10b981" : "#f59e0b",
                fontWeight: 600,
                textTransform: "capitalize",
              }}
            >
              {micPermission}
            </div>
          </div>
        </div>

        {/* Live Audio Level Meter */}
        <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11px", color: "#94a3b8" }}>
            <span>Live Microphone RMS Amplitude</span>
            <span>{Math.round(audioLevel * 100)}%</span>
          </div>
          <div
            style={{
              width: "100%",
              height: "8px",
              background: "rgba(15, 23, 42, 0.8)",
              borderRadius: "4px",
              overflow: "hidden",
              border: "1px solid rgba(0, 240, 255, 0.2)",
            }}
          >
            <div
              style={{
                width: `${Math.min(100, audioLevel * 100)}%`,
                height: "100%",
                background:
                  audioLevel > 0.6
                    ? "linear-gradient(90deg, #10b981, #f59e0b, #ef4444)"
                    : "linear-gradient(90deg, #00f0ff, #10b981)",
                transition: "width 0.08s ease",
              }}
            />
          </div>
        </div>

        {/* Wake-Word Engine State */}
        <div
          style={{
            padding: "12px 14px",
            borderRadius: "12px",
            background: "rgba(11, 23, 44, 0.8)",
            border: "1px solid rgba(0, 240, 255, 0.2)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div>
            <div style={{ fontSize: "12px", color: "#f8fafc", fontWeight: 600 }}>
              Sovereign Wake-Word Engine
            </div>
            <div style={{ fontSize: "11px", color: "#94a3b8" }}>
              Keywords: "Rise", "Hey Rise", "Hey Fusion", "हे फ्युजन", "हेलो फ्यूजन"
            </div>
            <div style={{ fontSize: "10.5px", color: "#38bdf8", marginTop: "3px" }}>
              Active Method:{" "}
              {wakeDetectionMode === "transcript_based"
                ? "Transcript-Based (Web Speech API)"
                : wakeDetectionMode === "vad_fallback"
                ? "VAD Acoustic Energy Fallback (SpeechRecognition unavailable)"
                : "Continuous Acoustic: Unavailable (uses Transcript-Based + VAD/PTT fallback)"}
            </div>
          </div>
          <div
            style={{
              fontSize: "11px",
              fontFamily: "monospace",
              padding: "4px 8px",
              borderRadius: "6px",
              background: "rgba(0, 240, 255, 0.15)",
              color: "var(--fusion-cyan)",
              border: "1px solid rgba(0, 240, 255, 0.3)",
            }}
          >
            {wakeState}
          </div>
        </div>

        {/* Language Selection */}
        <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          <label style={{ fontSize: "11.5px", color: "#94a3b8" }}>Active Voice Language</label>
          <div style={{ display: "flex", gap: "8px" }}>
            {[
              { id: "en", label: "English (en-IN)" },
              { id: "mr", label: "Marathi (mr-IN)" },
              { id: "hi", label: "Hindi (hi-IN)" },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onLanguageChange(item.id as any)}
                style={{
                  flex: 1,
                  padding: "8px 10px",
                  borderRadius: "8px",
                  fontSize: "12px",
                  cursor: "pointer",
                  background: language === item.id ? "rgba(0, 240, 255, 0.2)" : "rgba(11, 23, 44, 0.6)",
                  border: language === item.id ? "1px solid var(--fusion-cyan)" : "1px solid rgba(0, 240, 255, 0.15)",
                  color: language === item.id ? "#f8fafc" : "#94a3b8",
                  fontWeight: language === item.id ? 600 : 400,
                }}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        {/* Speech Recognition Test */}
        <div
          style={{
            padding: "12px",
            borderRadius: "12px",
            background: "rgba(11, 23, 44, 0.6)",
            border: "1px solid rgba(0, 240, 255, 0.15)",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: "12px", color: "#f8fafc", fontWeight: 600 }}>
              Live Recognition Test
            </span>
            <button
              type="button"
              onClick={handleTestRecognition}
              style={{
                padding: "6px 14px",
                borderRadius: "8px",
                fontSize: "11.5px",
                fontWeight: 600,
                cursor: "pointer",
                background: isTesting ? "#ef4444" : "var(--fusion-cyan)",
                color: "#030712",
                border: "none",
              }}
            >
              {isTesting ? "Stop Test" : "Speak to Test"}
            </button>
          </div>
          {testResult && (
            <div
              style={{
                fontSize: "12px",
                fontFamily: "monospace",
                color: "var(--fusion-cyan)",
                background: "rgba(3, 7, 18, 0.6)",
                padding: "8px",
                borderRadius: "6px",
              }}
            >
              {testResult}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
