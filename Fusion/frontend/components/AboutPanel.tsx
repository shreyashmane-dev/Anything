"use client";

import React, { useEffect, useState } from "react";
import { windowsApi } from "@/lib/fusionApi";
import { BorderBeam } from "@/components/ui/BorderBeam";
import { MagicCard } from "@/components/ui/MagicCard";

export default function AboutPanel({ onClose }: { onClose: () => void }) {
  const [telemetry, setTelemetry] = useState<any>(null);

  useEffect(() => {
    let isMounted = true;
    windowsApi
      .getStatus()
      .then((data) => {
        if (isMounted) setTelemetry(data);
      })
      .catch(() => null);
    return () => {
      isMounted = false;
    };
  }, []);

  const subsystems = [
    {
      title: "Holographic Fluid Energy Core",
      color: "#00f0ff",
      desc: "Organic Three.js WebGL entity with 3D Simplex noise deformation, multi-harmonic audio ribbons, fluid caustics, and live mic/TTS coupling.",
      tag: "WebGL2 / Three.js",
    },
    {
      title: "Asynchronous Python Core",
      color: "#38bdf8",
      desc: "FastAPI backend daemon exposing 18 distinct API routers, WebSocket bidirectional pipelines, and background agent supervisors.",
      tag: "FastAPI / Python",
    },
    {
      title: "Local SQLite WAL Vault",
      color: "#10b981",
      desc: "User-directed storage root with transactional migration, HMAC-SHA256 audit chaining, and zero unauthorized telemetry.",
      tag: "SQLite WAL",
    },
    {
      title: "Trilingual Voice Intelligence",
      color: "#f59e0b",
      desc: "Seamless code-switching across speech recognition (STT), synthesis (TTS), agent prompts, and executive briefings in English, Marathi & Hindi.",
      tag: "Web Speech / TTS",
    },
    {
      title: "Windows Host Intelligence",
      color: "#0284c7",
      desc: "Deep 218-application catalog discovery, winget software package installer, and safe allowlisted execution.",
      tag: "Win32 / Winget",
    },
    {
      title: "Android Companion Bridge",
      color: "#a855f7",
      desc: "Local Wi-Fi QR pairing, ADB device hardware telemetry, phone locator chime, and notification synchronization.",
      tag: "ADB / WebSocket",
    },
  ];

  const specialistAgents = [
    { role: "Executive Commander", tag: "Intent & Routing", icon: "👑" },
    { role: "Productivity Specialist", tag: "Agenda & Tasks", icon: "📅" },
    { role: "Code Developer", tag: "Syntax & Scripting", icon: "💻" },
    { role: "Deep Research", tag: "Knowledge & Web", icon: "🔬" },
    { role: "Windows System", tag: "Host Automation", icon: "🖥️" },
    { role: "Android Device", tag: "Companion Bridge", icon: "📱" },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-4xl h-[86vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.12)] border border-[rgba(0,240,255,0.35)] flex items-center justify-center text-[var(--fusion-cyan)]">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="16" x2="12" y2="12" />
                <line x1="12" y1="8" x2="12.01" y2="8" />
              </svg>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-sm font-semibold tracking-wide text-text-primary">
                  About FUSION-AI
                </h2>
                <span className="fusion-badge fusion-badge-cyan">
                  v4.0.0 Commercial Release
                </span>
                <span className="fusion-badge fusion-badge-emerald">
                  FUSION-AI Sovereign Edition
                </span>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Personal Autonomous AI Operating Environment · High-Fidelity Holographic Intelligence
              </p>
            </div>
          </div>
          <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
            ✕
          </button>
        </div>

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6 scrollbar-thin">
          {/* Hero Branding Banner */}
          <div className="fusion-card p-6 relative overflow-hidden flex flex-col sm:flex-row items-center gap-6 bg-gradient-to-r from-[rgba(0,240,255,0.12)] via-[rgba(7,18,36,0.8)] to-[rgba(7,18,36,0.95)] border border-[rgba(0,240,255,0.35)] shadow-[0_0_30px_rgba(0,240,255,0.08)]">
            <div className="relative w-20 h-20 rounded-2xl bg-[var(--fusion-surface)] border-2 border-[var(--fusion-cyan)] flex items-center justify-center shadow-[0_0_25px_rgba(0,240,255,0.35)] flex-shrink-0 overflow-hidden">
              <BorderBeam size={100} duration={8} colorFrom="#00f0ff" colorTo="#38bdf8" />
              <span className="text-4xl text-[var(--fusion-cyan)] font-mono font-bold">F</span>
            </div>

            <div className="space-y-1.5 text-center sm:text-left">
              <div className="flex items-center justify-center sm:justify-start space-x-2">
                <h1 className="text-lg font-bold text-text-primary tracking-wide">
                  FUSION-AI OPERATING ENVIRONMENT
                </h1>
                <span className="fusion-badge fusion-badge-cyan">
                  BUILD 2026.11
                </span>
              </div>
              <p className="text-xs text-text-secondary leading-relaxed max-w-2xl">
                An autonomous, local-first personal AI operating system engineered with a fluid energy holographic core, deep multi-agent delegation, real-time voice FFT decomposition, and tamper-evident cryptographic security.
              </p>
            </div>
          </div>

          {/* Subsystem Architecture Grid */}
          <div>
            <h3 className="text-xs font-semibold text-text-secondary uppercase tracking-wider mb-3">
              Core Subsystems & Capabilities
            </h3>
            <div className="fusion-grid-3">
              {subsystems.map((sub, i) => (
                <MagicCard key={i} className="flex flex-col justify-between p-4">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-text-primary flex items-center gap-2">
                        <span className="w-2 h-2 rounded-full" style={{ backgroundColor: sub.color, boxShadow: `0 0 8px ${sub.color}` }} />
                        {sub.title}
                      </span>
                    </div>
                    <p className="text-[11px] text-text-muted leading-relaxed">
                      {sub.desc}
                    </p>
                  </div>
                  <div className="mt-3 pt-2 border-t border-[rgba(0,240,255,0.1)]">
                    <span className="text-[10px] font-mono text-[var(--fusion-cyan)]">
                      {sub.tag}
                    </span>
                  </div>
                </MagicCard>
              ))}
            </div>
          </div>

          {/* Autonomous Specialist Workforce */}
          <div>
            <h3 className="text-xs font-semibold text-text-secondary uppercase tracking-wider mb-3">
              Autonomous Specialist Agent Workforce
            </h3>
            <div className="fusion-grid-3">
              {specialistAgents.map((ag, i) => (
                <div key={i} className="fusion-card flex items-center space-x-3 p-3">
                  <span className="text-2xl p-2 rounded-lg bg-[rgba(0,240,255,0.06)] border border-[rgba(0,240,255,0.15)]">{ag.icon}</span>
                  <div>
                    <div className="text-xs font-semibold text-text-primary">{ag.role}</div>
                    <div className="text-[10px] font-mono text-text-muted">{ag.tag}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Telemetry & Host Node Footer */}
          <div className="p-4 rounded-xl border border-[rgba(0,240,255,0.18)] bg-[rgba(7,18,36,0.7)] flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex items-center space-x-4">
              <div>
                <span className="text-text-muted">Host Node: </span>
                <span className="font-mono text-[var(--fusion-cyan)] font-medium">
                  {telemetry?.hostname || "LocalNode"}
                </span>
              </div>
              <div>
                <span className="text-text-muted">System Uptime: </span>
                <span className="font-mono text-text-primary">
                  {telemetry?.uptime || "Active"}
                </span>
              </div>
            </div>
            <div className="text-[11px] text-text-muted">
              FUSION-AI © 2026 · Personal Autonomous Intelligence System
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
