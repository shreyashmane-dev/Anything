"use client";

import React, { useState, useEffect, useCallback } from "react";
import { tasksApi } from "@/lib/fusionApi";

interface TaskStep {
  id: string;
  step_number?: number;
  specialist_name?: string;
  action: string;
  parameters?: any;
  status: string;
  output?: any;
  verified?: boolean | number;
  verification_status?: "VERIFIED" | "UNVERIFIABLE" | "FAILED" | "PENDING";
  error_message?: string;
}

interface TaskExecution {
  id: string;
  prompt?: string;
  command?: string;
  status: string;
  current_step?: number;
  total_steps?: number;
  result_summary?: string;
  error_message?: string;
  steps: TaskStep[];
  created_at: string;
  completed_at?: string;
  intent?: any;
  plan?: any;
  missing_slots?: string[];
}

export default function TasksPanel({ onClose }: { onClose: () => void }) {
  const [tasks, setTasks] = useState<TaskExecution[]>([]);
  const [selectedTask, setSelectedTask] = useState<TaskExecution | null>(null);
  const [loading, setLoading] = useState(true);
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [newTaskInput, setNewTaskInput] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Interactive input & confirmation states
  const [missingInputValue, setMissingInputValue] = useState("");
  const [actionInProgress, setActionInProgress] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const fetchTasks = useCallback(async () => {
    try {
      const data = await tasksApi.list();
      const list = (data.tasks || []).map((t: any) => ({
        ...t,
        command: t.prompt || t.command || "Untitled Task Directive",
      }));
      setTasks(list);
      if (selectedTask) {
        const updated = list.find((t: any) => t.id === selectedTask.id);
        if (updated) setSelectedTask(updated);
      } else if (list.length > 0) {
        setSelectedTask(list[0]);
      }
    } catch (err: any) {
      console.warn("Error fetching tasks:", err);
    } finally {
      setLoading(false);
    }
  }, [selectedTask]);

  useEffect(() => {
    fetchTasks();
    const interval = setInterval(fetchTasks, 3500);
    return () => clearInterval(interval);
  }, [fetchTasks]);

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTaskInput.trim() || isSubmitting) return;

    setIsSubmitting(true);
    setActionMessage(null);
    try {
      await tasksApi.create(newTaskInput.trim());
      setNewTaskInput("");
      await fetchTasks();
    } catch (err: any) {
      setActionMessage(`Error creating task: ${err.message}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancel = async (taskId: string) => {
    setActionInProgress(true);
    try {
      await tasksApi.cancel(taskId);
      await fetchTasks();
    } catch (err: any) {
      setActionMessage(`Cancel failed: ${err.message}`);
    } finally {
      setActionInProgress(false);
    }
  };

  const handleRetry = async (taskId: string) => {
    setActionInProgress(true);
    try {
      await tasksApi.retry(taskId);
      await fetchTasks();
    } catch (err: any) {
      setActionMessage(`Retry failed: ${err.message}`);
    } finally {
      setActionInProgress(false);
    }
  };

  const handleConfirmStep = async (taskId: string, confirmed: boolean) => {
    setActionInProgress(true);
    setActionMessage(null);
    try {
      const res = await tasksApi.confirmStep(taskId, 1, confirmed);
      setActionMessage(confirmed ? "Step authorized. Execution resumed." : "Step rejected. Execution halted.");
      await fetchTasks();
    } catch (err: any) {
      setActionMessage(`Confirmation failed: ${err.message}`);
    } finally {
      setActionInProgress(false);
    }
  };

  const handleProvideInput = async (taskId: string) => {
    if (!missingInputValue.trim()) return;
    setActionInProgress(true);
    setActionMessage(null);
    try {
      await tasksApi.provideInput(taskId, undefined, missingInputValue.trim());
      setMissingInputValue("");
      setActionMessage("Input supplied. Task continuation started.");
      await fetchTasks();
    } catch (err: any) {
      setActionMessage(`Input submission failed: ${err.message}`);
    } finally {
      setActionInProgress(false);
    }
  };

  const getStatusBadgeClass = (status: string) => {
    const s = (status || "").toLowerCase();
    if (s === "completed") return "success";
    if (["running", "planning", "ready"].includes(s)) return "cyan";
    if (["awaiting_confirmation", "needs_input"].includes(s)) return "warning";
    if (["failed", "cancelled"].includes(s)) return "danger";
    return "neutral";
  };

  const filteredTasks = tasks.filter((t) => {
    const s = (t.status || "").toLowerCase();
    const matchesStatus = filterStatus === "all" || s === filterStatus.toLowerCase();
    const matchesSearch =
      searchQuery === "" ||
      (t.command || "").toLowerCase().includes(searchQuery.toLowerCase()) ||
      t.id.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesStatus && matchesSearch;
  });

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 1040, height: "88vh" }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#10b981" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
              </svg>
              <span>Task Lifecycle & Execution Pipeline</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Phase 5 Multi-Stage DAG Orchestrator, Phase 6 Independent Verification & Error Recovery
            </p>
          </div>
          <div className="fusion-workspace-actions">
            <span className="fusion-badge success">
              {tasks.filter((t) => t.status?.toLowerCase() === "completed").length} Completed
            </span>
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {/* Task Creation Bar */}
        <form onSubmit={handleCreateTask} style={{ display: "flex", gap: 10, marginBottom: 14 }}>
          <input
            type="text"
            placeholder="Assign directive to orchestrator... (e.g., Audit storage, launch calculator, or clean logs)"
            value={newTaskInput}
            onChange={(e) => setNewTaskInput(e.target.value)}
            className="fusion-search-bar fusion-search-input"
            style={{ flex: 1, padding: "8px 12px", borderRadius: 8 }}
            required
          />
          <button type="submit" disabled={isSubmitting || !newTaskInput.trim()} className="fusion-btn-primary">
            {isSubmitting ? "Queueing..." : "+ Create Task"}
          </button>
        </form>

        {actionMessage && (
          <div style={{ padding: "8px 12px", marginBottom: 12, borderRadius: 8, background: "rgba(16, 185, 129, 0.1)", border: "1px solid rgba(16, 185, 129, 0.3)", fontSize: 12, color: "#10b981" }}>
            {actionMessage}
          </div>
        )}

        {/* Filter Toolbar */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14, flexWrap: "wrap", gap: 8 }}>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {["all", "running", "awaiting_confirmation", "needs_input", "completed", "failed", "cancelled"].map((st) => (
              <button
                key={st}
                onClick={() => setFilterStatus(st)}
                className={`fusion-btn-secondary ${filterStatus === st ? "active" : ""}`}
                style={{
                  textTransform: "capitalize",
                  fontSize: 11,
                  padding: "4px 10px",
                  borderColor: filterStatus === st ? "var(--accent-amber)" : undefined,
                  color: filterStatus === st ? "var(--accent-amber)" : undefined,
                }}
              >
                {st.replace("_", " ")}
              </button>
            ))}
          </div>

          <div className="fusion-search-bar" style={{ width: 220, padding: "4px 8px" }}>
            <input
              type="text"
              placeholder="Search tasks..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="fusion-search-input"
            />
          </div>
        </div>

        {/* Split View: Task Master List + Task Detail & Step Inspector */}
        <div className="fusion-split-view" style={{ flex: 1, minHeight: 0 }}>
          {/* Master List */}
          <div className="fusion-split-master" style={{ overflowY: "auto" }}>
            {filteredTasks.length === 0 ? (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">No Tasks Found</div>
                <div className="fusion-empty-desc">Create a new task above or adjust status filters.</div>
              </div>
            ) : (
              filteredTasks.map((t) => {
                const isSelected = selectedTask?.id === t.id;
                const statusBadge = getStatusBadgeClass(t.status);

                return (
                  <div
                    key={t.id}
                    onClick={() => setSelectedTask(t)}
                    style={{
                      padding: "10px 12px",
                      borderRadius: 10,
                      background: isSelected ? "rgba(16, 185, 129, 0.12)" : "rgba(255, 255, 255, 0.02)",
                      border: `1px solid ${isSelected ? "rgba(16, 185, 129, 0.4)" : "transparent"}`,
                      cursor: "pointer",
                      display: "flex",
                      flexDirection: "column",
                      gap: 4,
                      transition: "all 0.15s ease",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: 13, fontWeight: 600, color: isSelected ? "#F4F7FC" : "var(--text-secondary)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {t.command}
                      </span>
                      <span className={`fusion-badge ${statusBadge}`} style={{ fontSize: 9.5 }}>
                        {(t.status || "PENDING").toUpperCase()}
                      </span>
                    </div>
                    <div style={{ fontSize: 10.5, color: "var(--text-muted)", display: "flex", justifyContent: "space-between" }}>
                      <span>{new Date(t.created_at || Date.now()).toLocaleTimeString()}</span>
                      <span>{t.steps?.length || 0} steps</span>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Task Step Inspector */}
          <div className="fusion-split-detail" style={{ overflowY: "auto" }}>
            {selectedTask ? (
              <div style={{ display: "flex", flexDirection: "column", height: "100%", gap: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--border-subtle)", paddingBottom: 12 }}>
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 700, color: "#F4F7FC" }}>{selectedTask.command}</h3>
                    <div style={{ display: "flex", gap: 8, marginTop: 4, flexWrap: "wrap", alignItems: "center" }}>
                      <span className={`fusion-badge ${getStatusBadgeClass(selectedTask.status)}`}>
                        {selectedTask.status.toUpperCase()}
                      </span>
                      <span className="fusion-badge neutral" style={{ fontFamily: "monospace" }}>
                        ID: {selectedTask.id}
                      </span>
                      {selectedTask.created_at && (
                        <span style={{ fontSize: 11, color: "var(--text-muted)" }}>
                          Started: {new Date(selectedTask.created_at).toLocaleString()}
                        </span>
                      )}
                    </div>
                  </div>

                  <div style={{ display: "flex", gap: 6 }}>
                    {["running", "planning", "needs_input", "awaiting_confirmation", "ready", "received"].includes((selectedTask.status || "").toLowerCase()) && (
                      <button
                        onClick={() => handleCancel(selectedTask.id)}
                        disabled={actionInProgress}
                        className="fusion-btn-danger"
                        style={{ fontSize: 11 }}
                      >
                        Cancel Task
                      </button>
                    )}
                    {["failed", "cancelled", "interrupted"].includes((selectedTask.status || "").toLowerCase()) && (
                      <button
                        onClick={() => handleRetry(selectedTask.id)}
                        disabled={actionInProgress}
                        className="fusion-btn-primary"
                        style={{ fontSize: 11 }}
                      >
                        Retry Task
                      </button>
                    )}
                  </div>
                </div>

                {/* 1. Interactive Authorization Card (AWAITING_CONFIRMATION) */}
                {selectedTask.status?.toLowerCase() === "awaiting_confirmation" && (
                  <div style={{ padding: 14, borderRadius: 10, background: "rgba(245, 158, 11, 0.1)", border: "1px solid rgba(245, 158, 11, 0.4)", display: "flex", flexDirection: "column", gap: 10 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, color: "#fbbf24", fontWeight: 700, fontSize: 13 }}>
                      <span>⚠️ Operator Authorization Required</span>
                    </div>
                    <p style={{ fontSize: 12, color: "#F4F7FC", margin: 0 }}>
                      This task includes high-impact or sensitive operations requiring explicit operator approval before execution.
                    </p>
                    <div style={{ display: "flex", gap: 10, marginTop: 4 }}>
                      <button
                        onClick={() => handleConfirmStep(selectedTask.id, true)}
                        disabled={actionInProgress}
                        className="fusion-btn-primary"
                        style={{ background: "#10b981", borderColor: "#059669", fontSize: 12 }}
                      >
                        Authorize & Execute Step
                      </button>
                      <button
                        onClick={() => handleConfirmStep(selectedTask.id, false)}
                        disabled={actionInProgress}
                        className="fusion-btn-danger"
                        style={{ fontSize: 12 }}
                      >
                        Reject Action
                      </button>
                    </div>
                  </div>
                )}

                {/* 2. Interactive Input Prompt (NEEDS_INPUT) */}
                {selectedTask.status?.toLowerCase() === "needs_input" && (
                  <div style={{ padding: 14, borderRadius: 10, background: "rgba(59, 130, 246, 0.1)", border: "1px solid rgba(59, 130, 246, 0.4)", display: "flex", flexDirection: "column", gap: 10 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, color: "#60a5fa", fontWeight: 700, fontSize: 13 }}>
                      <span>ℹ️ Input Required to Continue</span>
                    </div>
                    <p style={{ fontSize: 12, color: "#F4F7FC", margin: 0 }}>
                      {selectedTask.result_summary || "Orchestrator requires additional parameters to complete planning."}
                    </p>
                    <div style={{ display: "flex", gap: 8 }}>
                      <input
                        type="text"
                        placeholder="Provide missing details or parameters..."
                        value={missingInputValue}
                        onChange={(e) => setMissingInputValue(e.target.value)}
                        className="fusion-search-input"
                        style={{ flex: 1, padding: "8px 12px", borderRadius: 8 }}
                      />
                      <button
                        onClick={() => handleProvideInput(selectedTask.id)}
                        disabled={actionInProgress || !missingInputValue.trim()}
                        className="fusion-btn-primary"
                        style={{ fontSize: 12 }}
                      >
                        Submit
                      </button>
                    </div>
                  </div>
                )}

                {/* Steps Timeline & Verification Evidence */}
                <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: "var(--text-secondary)", textTransform: "uppercase" }}>
                    Execution Step Pipeline ({selectedTask.steps?.length || 0} stages)
                  </div>

                  {(selectedTask.steps || []).length === 0 ? (
                    <div style={{ padding: 14, borderRadius: 8, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)", fontSize: 12, color: "var(--text-muted)" }}>
                      {selectedTask.result_summary || "Directive registered in cognitive pipeline. Awaiting step compilation."}
                    </div>
                  ) : (
                    selectedTask.steps.map((st, i) => {
                      const verStatus = st.verification_status || (st.verified ? "VERIFIED" : "PENDING");
                      const verBadgeClass =
                        verStatus === "VERIFIED"
                          ? "success"
                          : verStatus === "UNVERIFIABLE"
                          ? "warning"
                          : verStatus === "FAILED"
                          ? "danger"
                          : "neutral";

                      return (
                        <div
                          key={st.id || i}
                          style={{
                            padding: "12px 14px",
                            borderRadius: 8,
                            background: "rgba(7, 17, 31, 0.7)",
                            border: "1px solid var(--border-subtle)",
                            display: "flex",
                            flexDirection: "column",
                            gap: 6,
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <span style={{ fontSize: 13, fontWeight: 600, color: "#F4F7FC" }}>
                              Step {st.step_number || i + 1}: {st.action || "Execute Specialist Action"}
                            </span>
                            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                              <span className={`fusion-badge ${getStatusBadgeClass(st.status)}`} style={{ fontSize: 9 }}>
                                {st.status?.toUpperCase() || "PENDING"}
                              </span>
                              <span className={`fusion-badge ${verBadgeClass}`} style={{ fontSize: 9 }}>
                                🛡️ {verStatus}
                              </span>
                            </div>
                          </div>

                          <div style={{ fontSize: 11, color: "var(--text-muted)", display: "flex", gap: 12 }}>
                            <span>Specialist: {st.specialist_name || "CentralOrchestrator"}</span>
                          </div>

                          {st.error_message && (
                            <div style={{ fontSize: 11, color: "#f43f5e", marginTop: 2 }}>
                              Error: {st.error_message}
                            </div>
                          )}

                          {st.output && Object.keys(st.output).length > 0 && (
                            <details style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 4 }}>
                              <summary style={{ cursor: "pointer", color: "var(--text-secondary)" }}>View Output Payload</summary>
                              <pre style={{ margin: "4px 0 0 0", padding: 8, borderRadius: 6, background: "rgba(0,0,0,0.4)", overflowX: "auto" }}>
                                {JSON.stringify(st.output, null, 2)}
                              </pre>
                            </details>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            ) : (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">Select a Task Execution</div>
                <div className="fusion-empty-desc">Inspect multi-agent steps, independent verification, and pipeline state.</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
