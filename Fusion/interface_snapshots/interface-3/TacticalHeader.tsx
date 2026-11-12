"use client";

import React from "react";
import type { CoreActivity } from "@/lib/three/FusionCoreEngine";

interface TacticalHeaderProps {
  activity: CoreActivity;
  language: "en" | "mr";
  onLanguageChange: (lang: "en" | "mr") => void;
  backendOnline: boolean;
  onOpenSettings: () => void;
}

const STATE_MAPPINGS: Record<CoreActivity, { label: string; dotColor: string }> = {
  standby: { label: "Idle", dotColor: "#10b981" },
  wake: { label: "Initializing", dotColor: "#60a5fa" },
  listening: { label: "Listening", dotColor: "#10b981" },
  thinking: { label: "Processing", dotColor: "#3b82f6" },
  planning: { label: "Processing", dotColor: "#8b5cf6" },
  executing: { label: "Processing", dotColor: "#38bdf8" },
  speaking: { label: "Speaking", dotColor: "#06b6d4" },
  verifying: { label: "Processing", dotColor: "#8b5cf6" },
  success: { label: "Idle", dotColor: "#10b981" },
  error: { label: "Error", dotColor: "#f43f5e" },
  emergency_stop: { label: "Error", dotColor: "#ef4444" },
};

export default function TacticalHeader({
  activity,
  language,
  onLanguageChange,
  backendOnline,
  onOpenSettings,
}: TacticalHeaderProps) {
  const currentState = STATE_MAPPINGS[activity] || STATE_MAPPINGS.standby;

  return (
    <header className="reference-header">
      {/* Top Left: Iconic Diamond Star & Branding */}
      <div className="reference-brand-box">
        <div className="reference-brand-logo">
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="#FF9B35"
            strokeWidth="1.8"
            style={{ width: 28, height: 28, filter: "drop-shadow(0 0 8px rgba(255, 155, 53, 0.6))" }}
          >
            <path d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z" />
            <path d="M12 6.5L13.8 10.2L17.5 12L13.8 13.8L12 17.5L10.2 13.8L6.5 12L10.2 10.2L12 6.5Z" strokeWidth="1.2" />
          </svg>
        </div>
        <div className="reference-brand-text">
          <h1 className="reference-brand-title">FUSION-AI</h1>
          <p className="reference-brand-subtitle">Your Personal AI Commander</p>
        </div>
      </div>

      {/* Top Right: Status Pill & Window Controls */}
      <div className="reference-header-right">
        {/* State Pill */}
        <div className="reference-state-pill">
          <span
            className="reference-state-dot"
            style={{ backgroundColor: !backendOnline ? "#ef4444" : currentState.dotColor }}
          />
          <span className="reference-state-text">
            {!backendOnline ? "Offline" : currentState.label}
          </span>
        </div>

        {/* Language Switcher */}
        <button
          onClick={() => onLanguageChange(language === "en" ? "mr" : "en")}
          className="reference-lang-btn"
          title={language === "en" ? "Switch to Marathi" : "Switch to English"}
        >
          {language === "en" ? "EN" : "मराठी"}
        </button>

        {/* Minimal Window Controls */}
        <div className="reference-window-controls">
          <button
            onClick={() => {}}
            className="window-control-btn"
            title="Minimize"
          >
            <svg style={{ width: 11, height: 11 }} fill="currentColor" viewBox="0 0 24 24">
              <path d="M5 12h14v2H5z" />
            </svg>
          </button>
          <button
            onClick={() => {
              if (!document.fullscreenElement) {
                document.documentElement.requestFullscreen().catch(() => {});
              } else {
                document.exitFullscreen().catch(() => {});
              }
            }}
            className="window-control-btn"
            title="Maximize / Fullscreen"
          >
            <svg style={{ width: 10, height: 10 }} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
              <rect x="4" y="4" width="16" height="16" rx="2" />
            </svg>
          </button>
          <button
            onClick={onOpenSettings}
            className="window-control-btn close"
            title="Settings / Close"
          >
            <svg style={{ width: 11, height: 11 }} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      </div>
    </header>
  );
}
