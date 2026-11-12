"use client";

import React from "react";

interface TacticalHeaderProps {
  language: "en" | "mr";
  onLanguageChange: (lang: "en" | "mr") => void;
  backendOnline: boolean;
  wsConnected: boolean;
}

export default function TacticalHeader({
  language,
  onLanguageChange,
  backendOnline,
}: TacticalHeaderProps) {
  return (
    <header className="fusion-header">
      {/* Brand Identity */}
      <div className="fusion-brand">
        <div className="fusion-brand-dot" />
        <span className="fusion-brand-title">FUSION</span>
        <span className="fusion-brand-badge">AI</span>
      </div>

      {/* Right Controls */}
      <div className="fusion-header-right">
        {!backendOnline && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 6,
              padding: "4px 12px",
              borderRadius: 9999,
              background: "rgba(127, 29, 29, 0.4)",
              border: "1px solid rgba(239, 68, 68, 0.3)",
              fontSize: 11,
              color: "#fca5a5",
            }}
          >
            <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#ef4444" }} />
            <span>Disconnected</span>
          </div>
        )}

        <button
          onClick={() => onLanguageChange(language === "en" ? "mr" : "en")}
          className="fusion-pill-btn"
          title={language === "en" ? "Switch to Marathi" : "Switch to English"}
        >
          {language === "en" ? "English" : "मराठी"}
        </button>
      </div>
    </header>
  );
}
