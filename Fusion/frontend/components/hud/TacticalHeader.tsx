"use client";

import React, { useEffect, useState } from "react";
import type { CoreActivity } from "@/lib/three/FusionCoreEngine";
import { DynamicStatusBadge, type AIActivityState } from "@/components/ui/DynamicStatusBadge";

interface TacticalHeaderProps {
  activity: CoreActivity;
  language: "en" | "mr" | "hi";
  onLanguageChange: (lang: "en" | "mr" | "hi") => void;
  backendOnline: boolean;
  onOpenSettings: () => void;
  onOpenAutomation?: () => void;
}

export default function TacticalHeader({
  activity,
  language,
  onLanguageChange,
  backendOnline,
  onOpenSettings,
  onOpenAutomation,
}: TacticalHeaderProps) {
  const [timeStr, setTimeStr] = useState<string>("");

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setTimeStr(
        now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
      );
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  const mapToBadgeStatus = (act: CoreActivity): AIActivityState => {
    if (act === "listening") return "listening";
    if (act === "thinking" || act === "processing" || act === "planning" || act === "executing") return "thinking";
    if (act === "speaking" || act === "responding") return "speaking";
    if (act === "error" || act === "emergency_stop") return "error";
    return "idle";
  };

  return (
    <header className="minimal-header select-none">
      {/* Top Left: Logo & Subtitle with glowing dot */}
      <div className="header-brand-container">
        <div className="header-brand-row">
          <span className="header-brand-accent-dot" />
          <h1 className="header-brand-title">FUSION-AI</h1>
          <span
            className="text-[9px] font-mono font-bold uppercase tracking-wider px-2 py-0.5 rounded ml-2 hidden sm:inline-flex"
            style={{
              background: "linear-gradient(135deg, rgba(255,30,66,0.22), rgba(0,212,255,0.22))",
              border: "1px solid rgba(255,30,66,0.45)",
              color: "#f4f7ff",
              boxShadow: "0 0 12px rgba(255,30,66,0.25)",
            }}
          >
            3D ANIME CORE
          </span>
        </div>
        <p className="header-brand-subtitle">Crimson &amp; Electric-Blue Autonomous Operating Environment</p>
      </div>

      {/* Top Right: System Status, Live Clock & Controls */}
      <div className="header-right-container flex items-center space-x-2.5">
        {/* Live Clock Display */}
        {timeStr && (
          <div className="hidden md:flex items-center space-x-1.5 px-2.5 py-1 rounded-lg bg-[rgba(11,16,32,0.72)] border border-[rgba(0,212,255,0.22)] font-mono text-[11px] text-text-muted">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-[#ff1e42]">
              <circle cx="12" cy="12" r="10" />
              <polyline points="12 6 12 12 16 14" />
            </svg>
            <span>{timeStr}</span>
          </div>
        )}

        {/* Quick Automation Center Access */}
        {onOpenAutomation && (
          <button
            onClick={onOpenAutomation}
            className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10px] font-bold uppercase tracking-wider text-white transition-all active:scale-95"
            style={{
              background: "linear-gradient(135deg, rgba(255,30,66,0.85), rgba(37,99,235,0.85))",
              border: "1px solid rgba(255,30,66,0.5)",
              boxShadow: "0 0 14px rgba(255,30,66,0.3)",
            }}
            title="Open Automation & Functions Hub"
          >
            <span>⚡ Automation</span>
          </button>
        )}

        {/* Dynamic Status Badge */}
        {!backendOnline ? (
          <DynamicStatusBadge status="offline" label="Core Offline" size="sm" />
        ) : (
          <DynamicStatusBadge status={mapToBadgeStatus(activity)} size="sm" />
        )}

        {/* Trilingual Language Toggle (EN -> MR -> HI) */}
        <button
          onClick={() => {
            const nextLang = language === "en" ? "mr" : language === "mr" ? "hi" : "en";
            onLanguageChange(nextLang);
          }}
          className="header-pill-btn active:scale-95 transition-transform"
          title={`Active Language: ${language.toUpperCase()}. Click to cycle.`}
        >
          {language === "en" ? "EN" : language === "mr" ? "मराठी" : "हिंदी"}
        </button>

        {/* Minimal Settings Control */}
        <button
          onClick={onOpenSettings}
          className="header-icon-btn active:scale-95 transition-transform"
          title="System Settings"
          aria-label="Open System Settings"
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
