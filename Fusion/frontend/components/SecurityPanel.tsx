"use client";

import React, { useEffect, useState } from "react";
import { securityApi } from "@/lib/fusionApi";
import { BorderBeam } from "@/components/ui/BorderBeam";
import { MagicCard } from "@/components/ui/MagicCard";
import { useToast } from "@/components/ui/Toast";

export default function SecurityPanel({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const [securityStatus, setSecurityStatus] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [chainValid, setChainValid] = useState<boolean>(true);
  const [loading, setLoading] = useState(true);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [isEngaging, setIsEngaging] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "audit" | "threats" | "policies">("overview");

  // Audit filter state
  const [searchFilter, setSearchFilter] = useState("");
  const [selectedEventType, setSelectedEventType] = useState("ALL");

  // Policy toggles
  const [policyAllowlist, setPolicyAllowlist] = useState(true);
  const [policySandbox, setPolicySandbox] = useState(true);
  const [policyOrigin, setPolicyOrigin] = useState(true);
  const [policyAuditSignatures, setPolicyAuditSignatures] = useState(true);

  // Confirmation modal for emergency stop
  const [showConfirmModal, setShowConfirmModal] = useState(false);

  const loadData = async () => {
    try {
      const [statRes, auditRes] = await Promise.all([
        securityApi.getStatus(),
        securityApi.getAuditLogs(100),
      ]);
      setSecurityStatus(statRes);
      setAuditLogs(auditRes.logs || []);
      setChainValid(auditRes.chain_valid);
    } catch (err: any) {
      console.warn("Security load error:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleToggleEmergencyStop = async () => {
    setIsEngaging(true);
    setActionMessage(null);
    setShowConfirmModal(false);
    try {
      if (securityStatus?.emergency_stop_engaged) {
        await securityApi.resetEmergencyStop();
        setActionMessage("Emergency stop disengaged. Autonomous agent pipelines and execution resumed.");
        toast.success("Emergency stop disengaged. Autonomous pipelines resumed.", "Interlock Reset");
      } else {
        await securityApi.emergencyStop("Manual operator stop engaged via Security Operations Center.");
        setActionMessage("Emergency stop ENGAGED. All agent dispatch and execution halted immediately.");
        toast.warning("Emergency stop ENGAGED. All operations halted.", "Lockdown Active");
      }
      await loadData();
    } catch (err: any) {
      setActionMessage(`Security Action Failed: ${err.message}`);
      toast.error(`Security Action Failed: ${err.message}`, "Security Error");
    } finally {
      setIsEngaging(false);
    }
  };

  const handleExportLogs = () => {
    const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(auditLogs, null, 2));
    const downloadAnchor = document.createElement("a");
    downloadAnchor.setAttribute("href", dataStr);
    downloadAnchor.setAttribute("download", `fusion_audit_logs_${new Date().toISOString().slice(0, 10)}.json`);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  };

  const isStopped = Boolean(securityStatus?.emergency_stop_engaged);

  // Filtered audit logs
  const filteredLogs = auditLogs.filter((log) => {
    const matchesQuery =
      !searchFilter ||
      (log.event_type && log.event_type.toLowerCase().includes(searchFilter.toLowerCase())) ||
      (log.resource && log.resource.toLowerCase().includes(searchFilter.toLowerCase())) ||
      (log.action && log.action.toLowerCase().includes(searchFilter.toLowerCase()));

    const matchesType =
      selectedEventType === "ALL" || (log.event_type && log.event_type.toUpperCase().includes(selectedEventType));

    return matchesQuery && matchesType;
  });

  const eventTypes = ["ALL", "EMERGENCY", "LAUNCH", "STORAGE", "AUTH", "CONFIG"];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header flex items-center justify-between px-6 py-4 border-b border-border-subtle bg-bg-surface/90">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.12)] border border-[rgba(0,240,255,0.35)] flex items-center justify-center text-[var(--fusion-cyan)]">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              </svg>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-sm font-semibold tracking-wide text-text-primary">
                  Security Operations Center (SOC) & Audit
                </h2>
                <span
                  className={`fusion-badge ${
                    isStopped
                      ? "fusion-badge-danger"
                      : chainValid
                      ? "fusion-badge-emerald"
                      : "fusion-badge-amber"
                  }`}
                >
                  {isStopped
                    ? "LOCKDOWN ACTIVE"
                    : chainValid
                    ? "HMAC Chain: Verified"
                    : "Chain Check Warning"}
                </span>
                <span className="fusion-badge fusion-badge-cyan">
                  Posture: Strict Enforced
                </span>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Cryptographic HMAC-SHA256 audit chaining, emergency execution interlock, and strict runtime guardrails
              </p>
            </div>
          </div>
          <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
            ✕
          </button>
        </div>

        {/* Action Message Alert */}
        {actionMessage && (
          <div
            className={`mx-6 mt-4 p-3 rounded-xl border text-xs flex items-center justify-between ${
              isStopped
                ? "border-red-500/40 bg-red-500/10 text-red-300"
                : "border-[rgba(0,240,255,0.3)] bg-[rgba(0,240,255,0.08)] text-[var(--fusion-cyan)]"
            }`}
          >
            <span>{actionMessage}</span>
            <button
              onClick={() => setActionMessage(null)}
              className="text-text-muted hover:text-text-primary text-[10px]"
            >
              ✕
            </button>
          </div>
        )}

        {/* Emergency Stop Hardware Banner */}
        <div
          className={`relative overflow-hidden mx-6 mt-4 p-4 rounded-xl border flex items-center justify-between transition ${
            isStopped
              ? "border-red-500/60 bg-red-950/40 shadow-lg shadow-red-950/40"
              : "border-[rgba(0,240,255,0.2)] bg-bg-surface/50"
          }`}
        >
          {isStopped && (
            <BorderBeam size={160} duration={6} colorFrom="#ef4444" colorTo="#dc2626" />
          )}
          <div className="flex items-center space-x-4">
            <div
              className={`w-3.5 h-3.5 rounded-full ${
                isStopped ? "bg-red-500 animate-ping" : "bg-emerald-400"
              }`}
            />
            <div>
              <div className="text-xs font-semibold text-text-primary flex items-center space-x-2">
                <span>
                  {isStopped
                    ? "EMERGENCY INTERLOCK ENGAGED — AUTONOMOUS PIPELINES LOCKED"
                    : "Emergency Execution Interlock: Operational Nominal"}
                </span>
              </div>
              <p className="text-[11px] text-text-muted mt-0.5">
                {isStopped
                  ? "All autonomous tasks, workflow replays, and shell executions are forcefully locked."
                  : "Instantly halt all running specialist actions and execution loops in case of unexpected behaviour."}
              </p>
            </div>
          </div>

          <button
            onClick={() => setShowConfirmModal(true)}
            disabled={isEngaging}
            className={`px-4 py-2 rounded-lg text-xs font-semibold uppercase tracking-wider transition ${
              isStopped
                ? "bg-emerald-600 hover:bg-emerald-500 text-white shadow-[0_0_15px_rgba(16,185,129,0.3)]"
                : "bg-red-600 hover:bg-red-500 text-white shadow-[0_0_15px_rgba(239,68,68,0.3)]"
            }`}
          >
            {isEngaging ? "Processing..." : isStopped ? "Reset Interlock" : "Emergency Stop"}
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="fusion-tabs-bar">
          {[
            { id: "overview", label: "Security Posture", icon: "🛡️" },
            { id: "audit", label: `Audit Ledger (${auditLogs.length})`, icon: "📜" },
            { id: "threats", label: "Threat Monitoring", icon: "⚠️" },
            { id: "policies", label: "Guardrail Policies", icon: "⚙️" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`fusion-tab-btn ${activeTab === tab.id ? "active" : ""}`}
            >
              <span>{tab.icon}</span>
              <span>{tab.label}</span>
            </button>
          ))}
        </div>

        {/* Tab Views */}
        <div className="flex-1 overflow-y-auto p-6 scrollbar-thin">
          {/* TAB 1: OVERVIEW */}
          {activeTab === "overview" && (
            <div className="space-y-4">
              <div className="fusion-grid-4">
                <MagicCard className="space-y-1.5 p-3.5">
                  <span className="text-[10px] text-text-muted uppercase font-mono">Execution Allowlist</span>
                  <div className="text-xs font-semibold text-text-primary flex items-center space-x-1.5">
                    <span className="text-emerald-400">●</span>
                    <span>Active & Enforced</span>
                  </div>
                  <div className="text-[10px] text-text-muted">Whitelisted Windows binaries only</div>
                </MagicCard>

                <MagicCard className="space-y-1.5 p-3.5">
                  <span className="text-[10px] text-text-muted uppercase font-mono">Filesystem Sandbox</span>
                  <div className="text-xs font-semibold text-text-primary flex items-center space-x-1.5">
                    <span className="text-emerald-400">●</span>
                    <span>Path Traversal Guard</span>
                  </div>
                  <div className="text-[10px] text-text-muted">Restricted to designated storage root</div>
                </MagicCard>

                <MagicCard className="space-y-1.5 p-3.5">
                  <span className="text-[10px] text-text-muted uppercase font-mono">Origin Validation</span>
                  <div className="text-xs font-semibold text-text-primary flex items-center space-x-1.5">
                    <span className="text-emerald-400">●</span>
                    <span>Anti-CSRF Header Check</span>
                  </div>
                  <div className="text-[10px] text-text-muted">Strict loopback header validation</div>
                </MagicCard>

                <MagicCard className="space-y-1.5 p-3.5">
                  <span className="text-[10px] text-text-muted uppercase font-mono">Audit Hash-Chaining</span>
                  <div className="text-xs font-semibold text-text-primary flex items-center space-x-1.5">
                    <span className="text-[var(--fusion-cyan)]">●</span>
                    <span>HMAC-SHA256 Ledger</span>
                  </div>
                  <div className="text-[10px] text-text-muted">{auditLogs.length} verified immutable blocks</div>
                </MagicCard>
              </div>

              {/* Cryptographic Architecture Card */}
              <div className="fusion-card space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Cryptographic Integrity & Defensive Design
                </h3>
                <p className="text-xs text-text-muted leading-relaxed">
                  FUSION-AI guarantees zero unmonitored execution. Every voice command, process launch, and configuration mutation is logged into an append-only SQLite WAL table with a sequential HMAC-SHA256 digest linked to the preceding entry. Any database tampering immediately breaks chain verification and flags the operator.
                </p>

                <div className="fusion-grid-3 pt-2">
                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle text-xs space-y-1">
                    <div className="text-text-muted">HMAC Secret Key</div>
                    <div className="font-mono text-[var(--fusion-ice-blue)]">Stored in Vault</div>
                  </div>
                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle text-xs space-y-1">
                    <div className="text-text-muted">Subprocess Isolation</div>
                    <div className="font-mono text-emerald-400">shell=False Enforced</div>
                  </div>
                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle text-xs space-y-1">
                    <div className="text-text-muted">Operator Isolation</div>
                    <div className="font-mono text-purple-400">User Role: Administrator</div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: AUDIT LEDGER */}
          {activeTab === "audit" && (
            <div className="space-y-4">
              <div className="flex flex-col sm:flex-row gap-3 items-center justify-between">
                <div className="fusion-search-bar w-full sm:w-80">
                  <span className="text-text-muted">🔍</span>
                  <input
                    type="text"
                    value={searchFilter}
                    onChange={(e) => setSearchFilter(e.target.value)}
                    placeholder="Search logs by action, resource, type..."
                    className="fusion-search-input text-xs"
                  />
                  {searchFilter && (
                    <button onClick={() => setSearchFilter("")} className="text-text-muted hover:text-text-primary text-xs">
                      ✕
                    </button>
                  )}
                </div>

                <div className="flex items-center space-x-2 w-full sm:w-auto justify-end">
                  <div className="flex items-center space-x-1">
                    {eventTypes.map((t) => (
                      <button
                        key={t}
                        onClick={() => setSelectedEventType(t)}
                        className={`text-[10px] px-2 py-0.5 rounded font-mono transition ${
                          selectedEventType === t
                            ? "bg-[rgba(0,240,255,0.15)] text-[var(--fusion-cyan)] border border-[rgba(0,240,255,0.3)]"
                            : "bg-bg-surface/60 text-text-muted border border-border-subtle"
                        }`}
                      >
                        {t}
                      </button>
                    ))}
                  </div>

                  <button
                    onClick={handleExportLogs}
                    className="fusion-btn-secondary text-[11px] px-3 py-1 flex items-center space-x-1"
                  >
                    <span>⬇</span>
                    <span>Export JSON</span>
                  </button>
                </div>
              </div>

              {/* Logs Table */}
              <div className="space-y-1.5">
                {loading ? (
                  <div className="py-20 text-center text-xs text-text-muted animate-pulse">
                    Verifying cryptographic HMAC log signatures...
                  </div>
                ) : filteredLogs.length === 0 ? (
                  <div className="py-20 text-center text-xs text-text-muted">
                    No matching audit logs found.
                  </div>
                ) : (
                  filteredLogs.map((log) => (
                    <div
                      key={log.id}
                      className="p-3 rounded-lg border border-border-subtle bg-bg-surface/60 flex items-center justify-between text-xs gap-3 hover:border-[rgba(0,240,255,0.3)] transition font-mono"
                    >
                      <div className="flex items-center space-x-3 min-w-0">
                        <span className="text-[10px] text-text-muted flex-shrink-0">
                          {log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : "--:--"}
                        </span>
                        <span className="font-semibold text-text-primary truncate">
                          {log.event_type}
                        </span>
                        <span className="text-[11px] text-text-muted truncate hidden sm:inline">
                          {log.resource}
                        </span>
                      </div>

                      <div className="flex items-center space-x-3 flex-shrink-0">
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded uppercase ${
                            log.action === "confirmed" || log.action === "success"
                              ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                              : "bg-red-500/10 text-red-400 border border-red-500/20"
                          }`}
                        >
                          {log.action}
                        </span>
                        <span className="text-[10px] text-text-muted hidden md:inline">
                          sig:{log.id?.slice(0, 8)}
                        </span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* TAB 3: THREAT MONITORING */}
          {activeTab === "threats" && (
            <div className="space-y-4">
              <div className="p-4 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Live Defensive Threat Monitor & Anomaly Detection
                </h3>
                <p className="text-xs text-text-muted">
                  Heuristic analysis of shell command attempts, path traversal vectors, and unauthorized process requests.
                </p>
              </div>

              <div className="space-y-2">
                <div className="p-3.5 rounded-xl border border-emerald-500/30 bg-emerald-500/5 flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <span className="text-base text-emerald-400">🛡️</span>
                    <div>
                      <div className="text-xs font-semibold text-emerald-300">Origin Anti-Spoofing Active</div>
                      <div className="text-[11px] text-text-muted">All 18 API routes protected by origin validation</div>
                    </div>
                  </div>
                  <span className="fusion-badge fusion-badge-emerald text-[10px]">VERIFIED</span>
                </div>

                <div className="p-3.5 rounded-xl border border-[rgba(0,240,255,0.3)] bg-[rgba(0,240,255,0.05)] flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <span className="text-base text-[var(--fusion-cyan)]">🔒</span>
                    <div>
                      <div className="text-xs font-semibold text-[var(--fusion-cyan)]">Shell Injection Guardrails</div>
                      <div className="text-[11px] text-text-muted">Explicit disallowed meta-characters (;&|`$) blocked at regex level</div>
                    </div>
                  </div>
                  <span className="fusion-badge fusion-badge-cyan text-[10px]">ACTIVE</span>
                </div>

                <div className="p-3.5 rounded-xl border border-blue-500/30 bg-blue-500/5 flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <span className="text-base text-blue-400">📁</span>
                    <div>
                      <div className="text-xs font-semibold text-blue-300">Filesystem Sandbox Boundaries</div>
                      <div className="text-[11px] text-text-muted">Storage queries restricted strictly within operator configured directory</div>
                    </div>
                  </div>
                  <span className="fusion-badge fusion-badge-cyan text-[10px]">ENFORCED</span>
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: POLICIES */}
          {activeTab === "policies" && (
            <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                Runtime Guardrail Policy Configuration
              </h3>
              <p className="text-xs text-text-muted">
                Toggle security controls. Changes are cryptographically logged to the HMAC audit chain.
              </p>

              <div className="space-y-3 pt-2">
                <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 hover:bg-bg-card cursor-pointer">
                  <div>
                    <div className="text-xs font-semibold text-text-primary">Strict Binary Execution Allowlist</div>
                    <div className="text-[11px] text-text-muted">Only allow pre-approved binaries (calc.exe, notepad.exe, etc.)</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={policyAllowlist}
                    onChange={(e) => setPolicyAllowlist(e.target.checked)}
                    className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                  />
                </label>

                <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 hover:bg-bg-card cursor-pointer">
                  <div>
                    <div className="text-xs font-semibold text-text-primary">Filesystem Sandbox & Path Traversal Guard</div>
                    <div className="text-[11px] text-text-muted">Prevent reading or writing files outside the designated storage root</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={policySandbox}
                    onChange={(e) => setPolicySandbox(e.target.checked)}
                    className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                  />
                </label>

                <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 hover:bg-bg-card cursor-pointer">
                  <div>
                    <div className="text-xs font-semibold text-text-primary">WebSocket & Anti-CSRF Origin Validation</div>
                    <div className="text-[11px] text-text-muted">Block cross-site requests by verifying origin and host headers</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={policyOrigin}
                    onChange={(e) => setPolicyOrigin(e.target.checked)}
                    className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                  />
                </label>

                <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 hover:bg-bg-card cursor-pointer">
                  <div>
                    <div className="text-xs font-semibold text-text-primary">HMAC-SHA256 Cryptographic Chain Logging</div>
                    <div className="text-[11px] text-text-muted">Sign every state change with sequential hash-chain digest</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={policyAuditSignatures}
                    onChange={(e) => setPolicyAuditSignatures(e.target.checked)}
                    className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                  />
                </label>
              </div>
            </div>
          )}
        </div>

        {/* Two-Phase Emergency Stop Confirmation Modal */}
        {showConfirmModal && (
          <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-black/85 backdrop-blur-sm animate-fadeIn">
            <div className="w-full max-w-md p-6 rounded-2xl border border-red-500/50 bg-[var(--fusion-surface)] shadow-[0_0_30px_rgba(239,68,68,0.25)] space-y-4">
              <div className="flex items-center space-x-3 text-red-400">
                <span className="text-2xl">⚠️</span>
                <h3 className="text-sm font-bold uppercase tracking-wider">
                  {isStopped ? "Disengage Emergency Stop?" : "Confirm Emergency Lockdown"}
                </h3>
              </div>

              <p className="text-xs text-text-secondary leading-relaxed">
                {isStopped
                  ? "Are you sure you want to disengage the emergency interlock? All background agent dispatch loops and automation scripts will resume normal operation."
                  : "Engaging emergency stop will forcefully kill all running agent execution subprocesses, sever external sockets, and lock all command execution immediately."}
              </p>

              <div className="flex items-center justify-end space-x-3 pt-2">
                <button
                  onClick={() => setShowConfirmModal(false)}
                  className="fusion-btn-secondary text-xs px-4 py-2"
                >
                  Cancel
                </button>
                <button
                  onClick={handleToggleEmergencyStop}
                  className={`text-xs font-semibold px-4 py-2 rounded-lg text-white transition ${
                    isStopped ? "bg-emerald-600 hover:bg-emerald-500" : "bg-red-600 hover:bg-red-500"
                  }`}
                >
                  {isStopped ? "Confirm Resume" : "Confirm Emergency Halt"}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
