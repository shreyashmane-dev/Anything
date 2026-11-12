"use client";

import React, { useState, useEffect } from "react";
import { authApi } from "@/lib/fusionApi";

export default function ProfilePanel({ onClose }: { onClose: () => void }) {
  const [displayName, setDisplayName] = useState("Commander");
  const [email, setEmail] = useState("operator@fusion.local");
  const [role, setRole] = useState("Root Commander");
  const [sessionKey, setSessionKey] = useState("FUS-SEC-ROOT-882194");
  const [savedStatus, setSavedStatus] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"general" | "security" | "devices">("general");

  useEffect(() => {
    const stored = localStorage.getItem("fusion_user_profile");
    if (stored) {
      try {
        const parsed = JSON.parse(stored);
        if (parsed.displayName) setDisplayName(parsed.displayName);
        if (parsed.email) setEmail(parsed.email);
        if (parsed.role) setRole(parsed.role);
      } catch {}
    }
  }, []);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    localStorage.setItem(
      "fusion_user_profile",
      JSON.stringify({ displayName, email, role })
    );
    setSavedStatus("Operator profile changes synchronized successfully.");
    setTimeout(() => setSavedStatus(null), 3000);
  };

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 780 }}>
        {/* Workspace Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#F5A623" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
              </svg>
              <span>Operator Profile & Identity</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Verified local credentials, session authorizations, and identity workspace
            </p>
          </div>
          <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
            ✕
          </button>
        </div>

        {/* Tab Navigation */}
        <div style={{ display: "flex", gap: 8, borderBottom: "1px solid var(--border-subtle)", paddingBottom: 10, marginBottom: 16 }}>
          <button
            onClick={() => setActiveTab("general")}
            className={`fusion-btn-secondary ${activeTab === "general" ? "active" : ""}`}
            style={{ borderColor: activeTab === "general" ? "var(--accent-amber)" : undefined }}
          >
            Identity & General
          </button>
          <button
            onClick={() => setActiveTab("security")}
            className={`fusion-btn-secondary ${activeTab === "security" ? "active" : ""}`}
            style={{ borderColor: activeTab === "security" ? "var(--accent-amber)" : undefined }}
          >
            Session & Security
          </button>
          <button
            onClick={() => setActiveTab("devices")}
            className={`fusion-btn-secondary ${activeTab === "devices" ? "active" : ""}`}
            style={{ borderColor: activeTab === "devices" ? "var(--accent-amber)" : undefined }}
          >
            Linked Devices
          </button>
        </div>

        {savedStatus && (
          <div style={{ marginBottom: 14, padding: "8px 14px", borderRadius: 8, background: "rgba(16, 185, 129, 0.12)", border: "1px solid rgba(16, 185, 129, 0.3)", color: "#10b981", fontSize: 12 }}>
            {savedStatus}
          </div>
        )}

        {/* Workspace Body */}
        {activeTab === "general" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 18, overflowY: "auto" }}>
            {/* Identity Card */}
            <div style={{ display: "flex", alignItems: "center", gap: 16, padding: 16, borderRadius: 12, background: "rgba(255, 255, 255, 0.03)", border: "1px solid var(--border-subtle)" }}>
              <div style={{ width: 56, height: 56, borderRadius: "50%", background: "linear-gradient(135deg, #F5A623 0%, #FF8C42 100%)", display: "flex", alignItems: "center", justifyContent: "center", color: "#030508", fontWeight: 700, fontSize: 22, boxShadow: "0 0 20px rgba(245, 166, 35, 0.3)" }}>
                {displayName.charAt(0).toUpperCase()}
              </div>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 16, fontWeight: 700, color: "#F4F7FC" }}>{displayName}</div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
                  <span className="fusion-badge success">● ACTIVE COMMANDER</span>
                  <span className="fusion-badge neutral">{role}</span>
                </div>
              </div>
            </div>

            {/* Form Fields */}
            <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", display: "block", marginBottom: 6 }}>
                  Operator Call-Sign / Display Name
                </label>
                <input
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="fusion-search-bar fusion-search-input"
                  style={{ width: "100%", padding: "8px 12px", borderRadius: 8 }}
                  required
                />
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", display: "block", marginBottom: 6 }}>
                  Contact Endpoint / Operational Email
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="fusion-search-bar fusion-search-input"
                  style={{ width: "100%", padding: "8px 12px", borderRadius: 8 }}
                  required
                />
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", display: "block", marginBottom: 6 }}>
                  System Role & Authority Level
                </label>
                <input
                  type="text"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="fusion-search-bar fusion-search-input"
                  style={{ width: "100%", padding: "8px 12px", borderRadius: 8 }}
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 8 }}>
                <button type="button" onClick={onClose} className="fusion-btn-secondary">
                  Dismiss
                </button>
                <button type="submit" className="fusion-btn-primary">
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        )}

        {activeTab === "security" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div style={{ padding: 14, borderRadius: 10, background: "rgba(255, 255, 255, 0.03)", border: "1px solid var(--border-subtle)" }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)" }}>ACTIVE SESSION TOKEN</div>
              <div style={{ fontFamily: "monospace", fontSize: 13, color: "var(--accent-cyan)", marginTop: 4 }}>
                {sessionKey}
              </div>
              <p style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 6 }}>
                Valid for loopback IPC communication between Next.js cockpit and FastAPI daemon.
              </p>
            </div>

            <div style={{ padding: 14, borderRadius: 10, background: "rgba(255, 255, 255, 0.03)", border: "1px solid var(--border-subtle)" }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>Local Authentication Mode</div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                Loopback Guest Mode is enabled with secure SQLite credentials hashing (`passlib[bcrypt]`).
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button
                type="button"
                onClick={() => {
                  setSessionKey(`FUS-SEC-${Math.random().toString(36).substring(2, 10).toUpperCase()}`);
                  setSavedStatus("Session key rotated.");
                  setTimeout(() => setSavedStatus(null), 3000);
                }}
                className="fusion-btn-secondary"
              >
                Rotate Session Key
              </button>
            </div>
          </div>
        )}

        {activeTab === "devices" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: 12, borderRadius: 10, background: "rgba(255, 255, 255, 0.03)", border: "1px solid var(--border-subtle)" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600, color: "#F4F7FC" }}>Host Desktop Console (Windows 11)</div>
                <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>Local Loopback IP 127.0.0.1 • Authorized</div>
              </div>
              <span className="fusion-badge success">PRIMARY HOST</span>
            </div>

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: 12, borderRadius: 10, background: "rgba(255, 255, 255, 0.03)", border: "1px solid var(--border-subtle)" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600, color: "#F4F7FC" }}>Android ADB Bridge</div>
                <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>Companion telemetry available on port 5555</div>
              </div>
              <span className="fusion-badge cyan">STANDBY</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
