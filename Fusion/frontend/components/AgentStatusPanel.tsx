"use client";

import React, { useEffect, useState } from "react";
import { agentsApi } from "@/lib/fusionApi";
import { useToast } from "@/components/ui/Toast";
import { BorderBeam } from "@/components/ui/BorderBeam";

interface SpecialistInfo {
  name: string;
  description: string;
  capabilities: string[];
  status: string;
  assignedTasks?: number;
}

export default function AgentStatusPanel({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const [specialists, setSpecialists] = useState<SpecialistInfo[]>([]);
  const [systemStatus, setSystemStatus] = useState<any>(null);
  const [selectedAgent, setSelectedAgent] = useState<SpecialistInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [dispatchTask, setDispatchTask] = useState("");
  const [dispatchResult, setDispatchResult] = useState<string | null>(null);
  const [isDispatching, setIsDispatching] = useState(false);

  useEffect(() => {
    async function loadData() {
      try {
        const specData = await agentsApi.getSpecialists();
        const statData = await agentsApi.getStatus();
        setSpecialists(specData.specialists);
        setSystemStatus(statData);
        if (specData.specialists?.length > 0) {
          setSelectedAgent(specData.specialists[0]);
        }
      } catch (err) {
        console.error("Failed to load agent hierarchy:", err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  const handleDispatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dispatchTask.trim() || isDispatching || !selectedAgent) return;

    setIsDispatching(true);
    setDispatchResult(null);
    try {
      const res = await agentsApi.sendCommand({
        instruction: `[Target: ${selectedAgent.name}] ${dispatchTask.trim()}`,
      });
      setDispatchResult(`Directive executed: ${res.response_text}`);
      toast.success(`Dispatched task to ${selectedAgent.name}`, "Specialist Processing");
      setDispatchTask("");
    } catch (err: any) {
      setDispatchResult(`Execution failed: ${err.message}`);
      toast.error(`Execution failed: ${err.message}`, "Agent Execution Error");
    } finally {
      setIsDispatching(false);
    }
  };

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 960, height: "86vh" }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#1677FF" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
              </svg>
              <span>Specialist Workforce & Multi-Agent Network</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Orchestrated autonomous agents, capability matrix, real-time workload balancing, and task assignment
            </p>
          </div>
          <div className="fusion-workspace-actions">
            <span className="fusion-badge success">
              {specialists.length} Specialists Online
            </span>
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {/* Telemetry Strip */}
        {systemStatus && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12, marginBottom: 16 }}>
            <div style={{ padding: "10px 14px", borderRadius: 10, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)" }}>
              <div style={{ fontSize: 10, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.05em" }}>COORDINATOR STATE</div>
              <div style={{ fontSize: 13, fontWeight: 700, color: "#10b981", marginTop: 2 }}>
                {systemStatus.emergency_stopped ? "Interlock Engaged" : "Autonomous Ready"}
              </div>
            </div>
            <div style={{ padding: "10px 14px", borderRadius: 10, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)" }}>
              <div style={{ fontSize: 10, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.05em" }}>ACTIVE PIPELINES</div>
              <div style={{ fontSize: 13, fontWeight: 700, color: "var(--accent-cyan)", marginTop: 2 }}>
                {systemStatus.active_tasks || 0} active
              </div>
            </div>
            <div style={{ padding: "10px 14px", borderRadius: 10, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)" }}>
              <div style={{ fontSize: 10, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.05em" }}>TOTAL EXECUTIONS</div>
              <div style={{ fontSize: 13, fontWeight: 700, color: "#F4F7FC", marginTop: 2 }}>
                {systemStatus.total_executions || 0} logged
              </div>
            </div>
          </div>
        )}

        {/* Split View: Agent Directory on Left, Agent Profile & Task Dispatcher on Right */}
        <div className="fusion-split-view">
          {/* Agent Directory */}
          <div className="fusion-split-master">
            {loading ? (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">Loading Workforce...</div>
              </div>
            ) : (
              specialists.map((spec) => {
                const isSelected = selectedAgent?.name === spec.name;
                return (
                  <div
                    key={spec.name}
                    onClick={() => setSelectedAgent(spec)}
                    style={{
                      padding: "10px 12px",
                      borderRadius: 10,
                      background: isSelected ? "rgba(22, 119, 255, 0.15)" : "rgba(255, 255, 255, 0.02)",
                      border: `1px solid ${isSelected ? "rgba(22, 119, 255, 0.45)" : "transparent"}`,
                      cursor: "pointer",
                      display: "flex",
                      flexDirection: "column",
                      gap: 4,
                      transition: "all 0.15s ease",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: 13, fontWeight: 600, color: isSelected ? "#F4F7FC" : "var(--text-secondary)" }}>
                        {spec.name}
                      </span>
                      <span className="fusion-badge success" style={{ fontSize: 9.5 }}>
                        ONLINE
                      </span>
                    </div>
                    <div style={{ fontSize: 11, color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {spec.description}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Agent Details & Task Dispatcher */}
          <div className="fusion-split-detail">
            {selectedAgent ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <div style={{ borderBottom: "1px solid var(--border-subtle)", paddingBottom: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <h3 style={{ fontSize: 16, fontWeight: 700, color: "#F4F7FC" }}>{selectedAgent.name}</h3>
                    <span className="fusion-badge cyan">Specialist Level 4</span>
                  </div>
                  <p style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 6, lineHeight: 1.5 }}>
                    {selectedAgent.description}
                  </p>
                </div>

                {/* Capabilities Badges */}
                <div>
                  <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 8, textTransform: "uppercase" }}>
                    Verified Execution Capabilities
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                    {(selectedAgent.capabilities || ["Code Synthesis", "Reasoning", "File IO"]).map((cap) => (
                      <span key={cap} className="fusion-badge neutral">
                        ✓ {cap}
                      </span>
                    ))}
                  </div>
                </div>

                {/* Task Assignment Form */}
                <form onSubmit={handleDispatch} style={{ marginTop: 8, padding: 14, borderRadius: 10, background: "rgba(0, 0, 0, 0.4)", border: "1px solid var(--border-subtle)", display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "var(--accent-amber)" }}>
                    Direct Task Assignment: {selectedAgent.name}
                  </div>
                  <textarea
                    rows={2}
                    value={dispatchTask}
                    onChange={(e) => setDispatchTask(e.target.value)}
                    placeholder={`Assign work specifically to ${selectedAgent.name}...`}
                    className="fusion-search-bar fusion-search-input"
                    style={{ padding: "8px 10px", borderRadius: 8, resize: "none" }}
                    required
                  />
                  <div style={{ display: "flex", justifyContent: "flex-end" }}>
                    <button
                      type="submit"
                      disabled={isDispatching || !dispatchTask.trim()}
                      className="fusion-btn-primary"
                    >
                      {isDispatching ? "Executing Pipeline..." : "Dispatch to Specialist"}
                    </button>
                  </div>
                </form>

                {dispatchResult && (
                  <div style={{ padding: "10px 14px", borderRadius: 8, background: "rgba(0, 217, 255, 0.08)", border: "1px solid rgba(0, 217, 255, 0.25)", fontSize: 12, color: "#F4F7FC", lineHeight: 1.5 }}>
                    {dispatchResult}
                  </div>
                )}
              </div>
            ) : (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">Select a Specialist</div>
                <div className="fusion-empty-desc">Inspect specialist capabilities and assign tasks.</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
