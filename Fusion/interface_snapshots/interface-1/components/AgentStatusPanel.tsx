"use client";

import React, { useEffect, useState } from "react";
import { agentsApi } from "@/lib/fusionApi";

interface SpecialistInfo {
  name: string;
  description: string;
  capabilities: string[];
  status: string;
}

export default function AgentStatusPanel({ onClose }: { onClose: () => void }) {
  const [specialists, setSpecialists] = useState<SpecialistInfo[]>([]);
  const [systemStatus, setSystemStatus] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const specData = await agentsApi.getSpecialists();
        const statData = await agentsApi.getStatus();
        setSpecialists(specData.specialists);
        setSystemStatus(statData);
      } catch (err) {
        console.error("Failed to load agent hierarchy:", err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card">
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingBottom: 16, borderBottom: "1px solid rgba(148, 163, 184, 0.15)" }}>
          <div>
            <h2 style={{ fontSize: 16, fontWeight: 600, color: "#f8fafc" }}>
              Specialist Workforce
            </h2>
            <p style={{ fontSize: 12, color: "#94a3b8", marginTop: 2 }}>
              Multi-Agent DAG Coordinator · 6 active local specialists
            </p>
          </div>
          <button
            onClick={onClose}
            style={{ width: 32, height: 32, borderRadius: "50%", color: "#94a3b8", display: "flex", alignItems: "center", justifyContent: "center" }}
          >
            ✕
          </button>
        </div>

        {/* Status Metrics */}
        {systemStatus && (
          <div className="grid grid-cols-3 gap-3 my-4">
            <div className="p-3.5 rounded-xl border border-slate-800/80 bg-slate-900/50">
              <div className="text-xs text-slate-400">Commander Status</div>
              <div className="text-sm font-semibold text-slate-200 mt-0.5">
                {systemStatus.emergency_stopped ? "Interlock Engaged" : "Active & Ready"}
              </div>
            </div>
            <div className="p-3.5 rounded-xl border border-slate-800/80 bg-slate-900/50">
              <div className="text-xs text-slate-400">Active Tasks</div>
              <div className="text-sm font-semibold text-emerald-400 mt-0.5">
                {systemStatus.active_tasks || 0}
              </div>
            </div>
            <div className="p-3.5 rounded-xl border border-slate-800/80 bg-slate-900/50">
              <div className="text-xs text-slate-400">Total Executions</div>
              <div className="text-sm font-semibold text-blue-400 mt-0.5">
                {systemStatus.total_executions || 0}
              </div>
            </div>
          </div>
        )}

        {/* Specialists List */}
        <div className="flex-1 overflow-y-auto space-y-3 pr-1 scrollbar-thin">
          {loading ? (
            <div className="text-center py-12 text-sm text-slate-400">Loading specialist network...</div>
          ) : (
            specialists.map((spec) => (
              <div
                key={spec.name}
                className="p-4 rounded-xl border border-slate-800/70 bg-slate-900/40 hover:bg-slate-900/60 transition"
              >
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center space-x-2">
                    <span className="w-2 h-2 rounded-full bg-blue-500" />
                    <span className="font-semibold text-sm text-slate-200">{spec.name}</span>
                  </div>
                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    {spec.status}
                  </span>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed mb-3">
                  {spec.description}
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {spec.capabilities.map((cap) => (
                    <span
                      key={cap}
                      className="px-2 py-0.5 rounded-md bg-slate-800/60 text-slate-300 text-[11px]"
                    >
                      {cap}
                    </span>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
