"use client";

import React, { useState, useRef, useEffect } from "react";
import { agentsApi, voiceApi } from "@/lib/fusionApi";
import type { CoreActivity } from "@/lib/three/FusionCoreEngine";

interface CommandTransceiverProps {
  language: "en" | "mr";
  onActivityChange: (act: CoreActivity) => void;
  onAudioLevelChange?: (level: number) => void;
}

export default function CommandTransceiver({
  language,
  onActivityChange,
}: CommandTransceiverProps) {
  const [inputText, setInputText] = useState("");
  const [isProcessing, setIsProcessing] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [lastResponse, setLastResponse] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!inputText.trim() || isProcessing) return;

    const query = inputText.trim();
    setInputText("");
    setIsProcessing(true);
    onActivityChange("thinking");

    try {
      const result = await agentsApi.sendCommand({
        instruction: query,
        language,
      });

      setLastResponse(result.response_text);
      onActivityChange("speaking");

      try {
        const tts = await voiceApi.synthesizeSpeech({
          text: result.response_text,
          language,
        });

        if (tts.audio_base64 && audioRef.current) {
          audioRef.current.src = `data:audio/wav;base64,${tts.audio_base64}`;
          audioRef.current.play().catch(() => {});
        }
      } catch {
        if (typeof window !== "undefined" && "speechSynthesis" in window) {
          const u = new SpeechSynthesisUtterance(result.response_text);
          u.lang = language === "mr" ? "mr-IN" : "en-US";
          window.speechSynthesis.speak(u);
        }
      }

      setTimeout(() => onActivityChange("standby"), 4500);
    } catch (err: any) {
      console.error("Execution error:", err);
      setLastResponse(`Unable to complete directive: ${err.message || err}`);
      onActivityChange("error");
      setTimeout(() => onActivityChange("standby"), 3000);
    } finally {
      setIsProcessing(false);
    }
  };

  const toggleMic = () => {
    if (isListening) {
      setIsListening(false);
      onActivityChange("standby");
      return;
    }

    if (typeof window !== "undefined" && ("webkitSpeechRecognition" in window || "SpeechRecognition" in window)) {
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      const rec = new SpeechRecognition();
      rec.lang = language === "mr" ? "mr-IN" : "en-US";
      rec.continuous = false;

      rec.onstart = () => {
        setIsListening(true);
        onActivityChange("listening");
      };

      rec.onresult = (evt: any) => {
        const transcript = evt.results[0][0].transcript;
        setInputText(transcript);
        setIsListening(false);
        agentsApi
          .sendCommand({ instruction: transcript, language })
          .then((res) => {
            setLastResponse(res.response_text);
            onActivityChange("speaking");
            setTimeout(() => onActivityChange("standby"), 4000);
          })
          .catch((err) => {
            setLastResponse(`Voice error: ${err.message}`);
            onActivityChange("error");
            setTimeout(() => onActivityChange("standby"), 3000);
          });
      };

      rec.onerror = () => {
        setIsListening(false);
        onActivityChange("standby");
      };

      rec.onend = () => {
        setIsListening(false);
      };

      rec.start();
    } else {
      alert("Browser speech recognition unavailable. You can type commands directly into the prompt.");
    }
  };

  // Keyboard shortcut for Voice ('v' / 'V')
  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === "v" || e.key === "V") {
        e.preventDefault();
        toggleMic();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  });

  return (
    <div className="minimal-command-container">
      <audio ref={audioRef} style={{ display: "none" }} />

      {/* Assistant Response Card */}
      {lastResponse && (
        <div className="minimal-response-card">
          <div className="minimal-response-header">
            <div className="minimal-response-title">
              <span className="minimal-response-dot" />
              <span>FUSION-AI</span>
            </div>
            <button
              onClick={() => setLastResponse(null)}
              className="minimal-response-close"
              title="Dismiss"
            >
              ✕
            </button>
          </div>
          <p className="minimal-response-body">
            {lastResponse}
          </p>
        </div>
      )}

      {/* Wide Elegant Rounded Glass Input */}
      <form onSubmit={handleSubmit} className="minimal-command-bar">
        {/* Voice Input Button */}
        <button
          type="button"
          onClick={toggleMic}
          title={isListening ? "Listening... Press V or click to cancel" : "Voice input (V)"}
          className={`minimal-voice-btn ${isListening ? "active" : ""}`}
        >
          <svg style={{ width: 17, height: 17 }} fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3z" />
            <path d="M17 11c0 2.76-2.24 5-5 5s-5-2.24-5-5H5c0 3.53 2.61 6.43 6 6.92V21h2v-3.08c3.39-.49 6-3.39 6-6.92h-2z" />
          </svg>
        </button>

        {/* Input Text */}
        <input
          type="text"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder={
            language === "mr"
              ? "मला काहीही विचारा..."
              : "Ask me anything..."
          }
          className="minimal-input-field"
        />

        {/* Send Button */}
        <button
          type="submit"
          disabled={isProcessing || !inputText.trim()}
          className="minimal-send-btn"
          title="Execute Command"
        >
          <span>{isProcessing ? "Processing..." : "Send"}</span>
          {!isProcessing && (
            <svg style={{ width: 13, height: 13 }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M14 5l7 7m0 0l-7 7m7-7H3" />
            </svg>
          )}
        </button>
      </form>
    </div>
  );
}
