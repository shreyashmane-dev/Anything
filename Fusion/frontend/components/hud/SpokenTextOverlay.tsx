"use client";

import React, { useEffect, useState, useRef } from "react";

interface SpokenTextOverlayProps {
  interimText: string;
  finalText: string;
  isListening: boolean;
  language: "en" | "mr" | "hi";
  onFadeComplete?: () => void;
}

export default function SpokenTextOverlay({
  interimText,
  finalText,
  isListening,
  language,
  onFadeComplete,
}: SpokenTextOverlayProps) {
  const [visible, setVisible] = useState(false);
  const [displayText, setDisplayText] = useState("");
  const [isFinal, setIsFinal] = useState(false);
  const fadeTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Handle active speech updates
  useEffect(() => {
    if (interimText) {
      if (fadeTimeoutRef.current) {
        clearTimeout(fadeTimeoutRef.current);
        fadeTimeoutRef.current = null;
      }
      setDisplayText(interimText);
      setIsFinal(false);
      setVisible(true);
    } else if (finalText) {
      setDisplayText(finalText);
      setIsFinal(true);
      setVisible(true);

      // Auto-fadeout after exactly 4 seconds of silence
      if (fadeTimeoutRef.current) {
        clearTimeout(fadeTimeoutRef.current);
      }
      fadeTimeoutRef.current = setTimeout(() => {
        setVisible(false);
        onFadeComplete?.();
      }, 4000);
    }
  }, [interimText, finalText, onFadeComplete]);

  // Clean up timer on unmount
  useEffect(() => {
    return () => {
      if (fadeTimeoutRef.current) {
        clearTimeout(fadeTimeoutRef.current);
      }
    };
  }, []);

  if (!visible && !isListening) {
    return null;
  }

  const getStatusLabel = () => {
    if (!isFinal) {
      return language === "mr" ? "ऐकत आहे..." : language === "hi" ? "सुन रहे हैं..." : "Listening...";
    }
    return language === "mr" ? "आवाज ओळखला" : language === "hi" ? "पहचाना गया" : "Recognized";
  };

  return (
    <div
      style={{
        position: "absolute",
        bottom: "calc(100% + 14px)",
        left: "50%",
        transform: visible ? "translateX(-50%) translateY(0)" : "translateX(-50%) translateY(10px)",
        width: "92%",
        maxWidth: "680px",
        pointerEvents: "none",
        zIndex: 45,
        opacity: visible ? 1 : 0,
        transition: "opacity 0.35s ease, transform 0.35s ease",
      }}
    >
      <div
        style={{
          background: "rgba(7, 18, 36, 0.78)",
          backdropFilter: "blur(20px)",
          WebkitBackdropFilter: "blur(20px)",
          border: isFinal
            ? "1px solid rgba(0, 240, 255, 0.45)"
            : "1px solid rgba(0, 240, 255, 0.25)",
          borderRadius: "16px",
          padding: "12px 18px",
          boxShadow: isFinal
            ? "0 8px 32px rgba(0, 240, 255, 0.18), 0 2px 8px rgba(0, 0, 0, 0.4)"
            : "0 8px 32px rgba(3, 7, 18, 0.6)",
          display: "flex",
          flexDirection: "column",
          gap: "6px",
        }}
      >
        {/* Header Indicator */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            fontSize: "11px",
            fontFamily: "monospace",
            color: isFinal ? "var(--fusion-cyan)" : "#38bdf8",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <span
              style={{
                width: 7,
                height: 7,
                borderRadius: "50%",
                background: isFinal ? "#10b981" : "var(--fusion-cyan)",
                boxShadow: isFinal ? "0 0 8px #10b981" : "0 0 8px var(--fusion-cyan)",
              }}
              className={!isFinal ? "animate-pulse" : ""}
            />
            <span style={{ letterSpacing: "0.05em", fontWeight: 600 }}>
              {getStatusLabel().toUpperCase()}
            </span>
          </div>

          <span style={{ fontSize: "10px", color: "rgba(148, 163, 184, 0.7)" }}>
            {isFinal ? "Fades in 4s" : "Live Voice Stream"}
          </span>
        </div>

        {/* Spoken Text Display */}
        <div
          style={{
            fontSize: "14px",
            lineHeight: "1.5",
            color: isFinal ? "#f8fafc" : "var(--fusion-ice-blue)",
            fontStyle: isFinal ? "normal" : "italic",
            textShadow: isFinal ? "0 0 12px rgba(0, 240, 255, 0.3)" : "none",
            maxHeight: "120px",
            overflowY: "auto",
            wordBreak: "break-word",
          }}
        >
          {displayText || (
            <span style={{ color: "rgba(148, 163, 184, 0.5)" }}>
              {language === "mr"
                ? "बोला, फ्युजन ऐकत आहे..."
                : language === "hi"
                ? "बोलिए, फ्यूजन सुन रहा है..."
                : "Speak now, FUSION is listening..."}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
