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
  standby: { label: "Idle", dotColor: "#64748b" },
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
    <header className="minimal-header">
      {/* Top Left: Logo & Subtitle */}
      <div className="header-brand-container">
        <div className="header-brand-row">
          <span className="header-brand-accent-dot" />
          <h1 className="header-brand-title">FUSION-AI</h1>
        </div>
        <p className="header-brand-subtitle">Your Personal AI Commander</p>
      </div>

      {/* Top Right: System Status & Controls */}
      <div className="header-right-container">
        {/* Actual System State Indicator */}
        <div className="header-state-pill">
          <span
            className="header-state-dot"
            style={{ backgroundColor: !backendOnline ? "#ef4444" : currentState.dotColor }}
          />
          <span className="header-state-label">
            {!backendOnline ? "Offline" : currentState.label}
          </span>
        </div>

        {/* Language Toggle */}
        <button
          onClick={() => onLanguageChange(language === "en" ? "mr" : "en")}
          className="header-pill-btn"
          title={language === "en" ? "Switch to Marathi" : "Switch to English"}
        >
          {language === "en" ? "EN" : "मराठी"}
        </button>

        {/* Minimal Window / Settings Control */}
        <button
          onClick={onOpenSettings}
          className="header-icon-btn"
          title="System Settings"
        >
          <svg style={{ width: 15, height: 15 }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
          </svg>
        </button>
      </div>
    </header>
  );
}
