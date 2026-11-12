"use client";

import React, { useEffect, useState } from "react";
import { securityApi } from "@/lib/fusionApi";

export default function SecurityPanel({ onClose }: { onClose: () => void }) {
  const [securityStatus, setSecurityStatus] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [chainValid, setChainValid] = useState<boolean>(true);
  const [loading, setLoading] = useState(true);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const statRes = await securityApi.getStatus();
      const auditRes = await securityApi.getAuditLogs(30);
      setSecurityStatus(statRes);
      setAuditLogs(auditRes.logs || []);
      setChainValid(auditRes.chain_valid);
    } catch (err: any) {
      console.error("Failed to load security status:", err);
      setActionMessage(`Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleToggleEmergencyStop = async () => {
    try {
      if (securityStatus?.emergency_stop_engaged) {
        await securityApi.resetEmergencyStop();
        setActionMessage("Emergency stop reset. System restored to normal state.");
      } else {
        await securityApi.emergencyStop("User triggered emergency stop from Security Panel");
        setActionMessage("Emergency stop engaged. All operations and execution pipelines paused.");
      }
      loadData();
    } catch (err: any) {
      setActionMessage(`Action failed: ${err.message}`);
    }
  };

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card">
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingBottom: 16, borderBottom: "1px solid rgba(148, 163, 184, 0.15)" }}>
          <div>
            <h2 style={{ fontSize: 16, fontWeight: 600, color: "#f8fafc" }}>
              Security & Audit Log
            </h2>
            <p style={{ fontSize: 12, color: "#94a3b8", marginTop: 2 }}>
              HMAC-SHA256 tamper-evident log · Execution guardrails · Emergency interlock
            </p>
          </div>
          <button
            onClick={onClose}
            style={{ width: 32, height: 32, borderRadius: "50%", color: "#94a3b8", display: "flex", alignItems: "center", justifyContent: "center" }}
          >
            ✕
          </button>
        </div>

        {/* Emergency Stop Switch */}
        <div className="my-4 p-4 rounded-xl border border-slate-800 bg-slate-900/50 flex items-center justify-between">
          <div>
            <div className="text-sm font-medium text-slate-200">
              Emergency Stop Interlock
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Instantly halts all active specialist commands and blocks incoming execution.
            </p>
          </div>
          <button
            onClick={handleToggleEmergencyStop}
            className={`px-4 py-2 rounded-xl text-xs font-semibold transition ${
              securityStatus?.emergency_stop_engaged
                ? "bg-slate-800 text-slate-200 hover:bg-slate-700"
                : "bg-red-600 hover:bg-red-500 text-white shadow-lg"
            }`}
          >
            {securityStatus?.emergency_stop_engaged ? "Reset Emergency Stop" : "Activate Emergency Stop"}
          </button>
        </div>

        {/* Metrics Grid */}
        <div className="grid grid-cols-3 gap-3 mb-4">
          <div className="p-3.5 rounded-xl border border-slate-800/80 bg-slate-900/40">
            <div className="text-xs text-slate-400">Cryptographic Chain</div>
            <div className={`text-sm font-semibold mt-0.5 ${chainValid ? "text-emerald-400" : "text-red-400"}`}>
              {chainValid ? "Verified Intact" : "Integrity Compromised"}
            </div>
          </div>
          <div className="p-3.5 rounded-xl border border-slate-800/80 bg-slate-900/40">
            <div className="text-xs text-slate-400">Guardrail Mode</div>
            <div className="text-sm font-semibold text-slate-200 mt-0.5">
              {securityStatus?.sandbox_enforced ? "Strict Sandbox" : "Active"}
            </div>
          </div>
          <div className="p-3.5 rounded-xl border border-slate-800/80 bg-slate-900/40">
            <div className="text-xs text-slate-400">Logged Events</div>
            <div className="text-sm font-semibold text-blue-400 mt-0.5">
              {auditLogs.length} Records
            </div>
          </div>
        </div>

        {actionMessage && (
          <div className="p-3 mb-3 rounded-xl bg-blue-950/40 border border-blue-500/30 text-xs text-blue-200">
            {actionMessage}
          </div>
        )}

        {/* Audit Log Table */}
        <div className="flex-1 overflow-y-auto space-y-2 pr-1 scrollbar-thin">
          {loading ? (
            <div className="text-center py-8 text-sm text-slate-400">Verifying cryptographic hash chain...</div>
          ) : auditLogs.length === 0 ? (
            <div className="text-center py-8 text-sm text-slate-500">No audit events recorded yet.</div>
          ) : (
            auditLogs.map((log, idx) => (
              <div
                key={idx}
                className="p-3 rounded-xl border border-slate-800/60 bg-slate-900/30 flex items-center justify-between text-xs"
              >
                <div>
                  <div className="font-medium text-slate-200">{log.action || log.event_type}</div>
                  <div className="text-slate-500 text-[11px] font-mono mt-0.5">
                    Hash: {log.signature?.substring(0, 16)}...
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-slate-400">{log.timestamp}</div>
                  <span className={`text-[10px] px-2 py-0.5 rounded-full ${
                    log.severity === "high" || log.severity === "critical"
                      ? "bg-red-500/10 text-red-400"
                      : "bg-slate-800 text-slate-400"
                  }`}>
                    {log.severity || "info"}
                  </span>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
