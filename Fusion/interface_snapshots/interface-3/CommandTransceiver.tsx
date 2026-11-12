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
    <div className="reference-command-wrapper">
      <audio ref={audioRef} style={{ display: "none" }} />

      {/* Response Card */}
      {lastResponse && (
        <div className="reference-response-bubble">
          <div className="reference-response-top">
            <span className="reference-response-dot" />
            <span className="reference-response-tag">FUSION-AI</span>
            <button
              onClick={() => setLastResponse(null)}
              className="reference-response-dismiss"
            >
              ✕
            </button>
          </div>
          <p className="reference-response-text">{lastResponse}</p>
        </div>
      )}

      {/* Wide Rounded Capsule Command Bar (Exact Reference Image Design) */}
      <form onSubmit={handleSubmit} className="reference-command-capsule">
        {/* Left: Waveform Icon */}
        <div className="reference-waveform-box">
          <svg
            viewBox="0 0 24 24"
            fill="currentColor"
            style={{ width: 22, height: 22, color: "#8B9BB4", opacity: 0.85 }}
          >
            <rect x="2" y="9" width="2" height="6" rx="1" />
            <rect x="7" y="5" width="2" height="14" rx="1" />
            <rect x="12" y="2" width="2" height="20" rx="1" />
            <rect x="17" y="6" width="2" height="12" rx="1" />
            <rect x="22" y="10" width="2" height="4" rx="1" />
          </svg>
        </div>

        {/* Text Input */}
        <input
          type="text"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder={
            language === "mr"
              ? "मला काहीही विचारा..."
              : "Ask me anything..."
          }
          className="reference-text-input"
        />

        {/* Right Buttons: Amber Circle Mic & Sleek Send Plane */}
        <div className="reference-command-actions">
          {/* Circular Amber Mic Button */}
          <button
            type="button"
            onClick={toggleMic}
            title={isListening ? "Listening... Click to cancel" : "Voice Input (V)"}
            className={`reference-mic-circle ${isListening ? "listening" : ""}`}
          >
            <svg style={{ width: 16, height: 16 }} fill="currentColor" viewBox="0 0 24 24">
              <path d="M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3z" />
              <path d="M17 11c0 2.76-2.24 5-5 5s-5-2.24-5-5H5c0 3.53 2.61 6.43 6 6.92V21h2v-3.08c3.39-.49 6-3.39 6-6.92h-2z" />
            </svg>
          </button>

          {/* Paper Airplane Send Button */}
          <button
            type="submit"
            disabled={isProcessing || !inputText.trim()}
            title="Send Directive"
            className="reference-send-plane"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              style={{ width: 18, height: 18, transform: "rotate(45deg)", marginLeft: -2 }}
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
            </svg>
          </button>
        </div>
      </form>
    </div>
  );
}
