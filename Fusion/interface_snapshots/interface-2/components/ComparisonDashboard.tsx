"use client";

import React, { useEffect, useState } from "react";
import { voiceApi, agentsApi, securityApi } from "@/lib/fusionApi";

export default function ComparisonDashboard({ onClose }: { onClose: () => void }) {
  const [voiceStatus, setVoiceStatus] = useState<any>(null);
  const [agentsStatus, setAgentsStatus] = useState<any>(null);
  const [securityStatus, setSecurityStatus] = useState<any>(null);

  useEffect(() => {
    async function load() {
      try {
        const v = await voiceApi.getStatus();
        const a = await agentsApi.getStatus();
        const s = await securityApi.getStatus();
        setVoiceStatus(v);
        setAgentsStatus(a);
        setSecurityStatus(s);
      } catch (err) {
        console.error("Comparison load error:", err);
      }
    }
    load();
  }, []);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xl animate-fadeInScale">
      <div className="w-full max-w-4xl max-h-[85vh] bg-slate-950/90 backdrop-blur-2xl border border-slate-700/40 rounded-2xl p-6 flex flex-col shadow-2xl overflow-hidden font-sans">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-cyan-400" />
              <span>Subsystem Benchmark & Comparison Dashboard</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Local LLM Gateway · Speech Neural Inference · Specialist Latency · Security Health
            </p>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full border border-slate-700/50 text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 flex items-center justify-center transition"
          >
            ✕
          </button>
        </div>

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto space-y-4 my-3 pr-1 scrollbar-thin">
          {/* Section 1: LLM Architecture */}
          <div className="p-4 rounded-xl border border-slate-800 bg-slate-900/50 space-y-2">
            <div className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
              1. AI Model Gateway (Local First)
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                <span className="text-slate-400 block mb-1">Primary Engine</span>
                <span className="text-emerald-400 font-semibold">Ollama (qwen2.5:latest)</span>
                <span className="text-[11px] text-slate-500 block mt-0.5">100% Local Inference · No Cloud API</span>
              </div>
              <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                <span className="text-slate-400 block mb-1">Deterministic Fallback</span>
                <span className="text-blue-400 font-semibold">BuiltinHeuristicEngine</span>
                <span className="text-[11px] text-slate-500 block mt-0.5">Dual English & Marathi Regex Router</span>
              </div>
            </div>
          </div>

          {/* Section 2: Speech Subsystem */}
          <div className="p-4 rounded-xl border border-slate-800 bg-slate-900/50 space-y-2">
            <div className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
              2. Voice Subsystem Capability Matrix
            </div>
            {voiceStatus ? (
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1">
                  <span className="text-slate-400 block">Speech-to-Text (STT)</span>
                  <div className="text-emerald-400 font-semibold">
                    Whisper Neural Engine: {voiceStatus.stt?.whisper_available ? "Online (Local)" : "Standby"}
                  </div>
                  <div className="text-[11px] text-slate-400">Fallback: {voiceStatus.stt?.fallback}</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1">
                  <span className="text-slate-400 block">Text-to-Speech (TTS)</span>
                  <div className="text-blue-300 font-semibold">
                    English SAPI5: {voiceStatus.tts?.sapi5_available ? "Online (Local)" : "Standby"}
                  </div>
                  <div className="text-[11px] text-slate-400">Marathi TTS: gTTS / EdgeTTS Neural Fallback</div>
                </div>
              </div>
            ) : (
              <div className="text-xs text-slate-500">Querying voice subsystem...</div>
            )}
          </div>

          {/* Section 3: Performance & System Stats */}
          <div className="p-4 rounded-xl border border-slate-800 bg-slate-900/50 space-y-2">
            <div className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
              3. System Interlock & Safety Stats
            </div>
            <div className="grid grid-cols-3 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                <span className="text-slate-400 block mb-1">Audit Chain</span>
                <span className="text-emerald-400 font-semibold">
                  {securityStatus?.audit_chain_valid ? "Valid" : "Check Failed"}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                <span className="text-slate-400 block mb-1">Emergency Interlock</span>
                <span className="text-blue-400 font-semibold">
                  {securityStatus?.emergency_stop_engaged ? "Engaged" : "Nominal"}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                <span className="text-slate-400 block mb-1">Active Tasks</span>
                <span className="text-cyan-400 font-semibold">{agentsStatus?.active_tasks || 0}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
