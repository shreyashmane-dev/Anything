"use client";

import React, { useState, useEffect, useCallback } from "react";
import { supervisorApi, SpecialistInfo, SubtaskInfo, WorkflowExecutionResultInfo } from "@/lib/fusionApi";

interface SupervisorPanelProps {
  onClose: () => void;
}

export default function SupervisorPanel({ onClose }: SupervisorPanelProps) {
  const [activeTab, setActiveTab] = useState<"workflows" | "specialists" | "compose">("workflows");
  const [specialists, setSpecialists] = useState<SpecialistInfo[]>([]);
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [selectedWorkflow, setSelectedWorkflow] = useState<any | null>(null);
  const [workflowLogs, setWorkflowLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Composer state
  const [composePrompt, setComposePrompt] = useState<string>(
    "Research lightweight databases and save comparison in a note and notify on android"
  );
  const [decomposedPlan, setDecomposedPlan] = useState<any | null>(null);
  const [executing, setExecuting] = useState<boolean>(false);
  const [executionResult, setExecutionResult] = useState<WorkflowExecutionResultInfo | null>(null);

  const fetchSpecialists = useCallback(async () => {
    try {
      setLoading(true);
      const res = await supervisorApi.getSpecialists();
      if (res.success) {
        setSpecialists(res.specialists);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to load specialists.");
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchWorkflows = useCallback(async () => {
    try {
      setLoading(true);
      const res = await supervisorApi.listWorkflows();
      if (res.success) {
        setWorkflows(res.workflows);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to load workflows.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSpecialists();
    fetchWorkflows();
  }, [fetchSpecialists, fetchWorkflows]);

  const viewWorkflowDetails = async (wfId: string) => {
    try {
      setLoading(true);
      const res = await supervisorApi.getWorkflow(wfId);
      if (res.success) {
        setSelectedWorkflow(res.workflow);
        const logRes = await supervisorApi.getWorkflowLogs(wfId);
        if (logRes.success) {
          setWorkflowLogs(logRes.logs);
        }
      }
    } catch (err: any) {
      setError(err?.message || "Failed to fetch workflow details.");
    } finally {
      setLoading(false);
    }
  };

  const handleDecompose = async () => {
    if (!composePrompt.trim()) return;
    try {
      setExecuting(true);
      setError(null);
      const res = await supervisorApi.decomposeTask(composePrompt);
      if (res.success) {
        setDecomposedPlan(res.plan);
      }
    } catch (err: any) {
      setError(err?.message || "Decomposition failed.");
    } finally {
      setExecuting(false);
    }
  };

  const handleExecute = async (confirmedSubtaskId?: string) => {
    try {
      setExecuting(true);
      setError(null);
      const res = await supervisorApi.executeWorkflow({
        prompt: composePrompt,
        workflow_plan: decomposedPlan,
        confirmed_subtask_id: confirmedSubtaskId,
      });
      if (res.result) {
        setExecutionResult(res.result);
        fetchWorkflows();
      }
    } catch (err: any) {
      setError(err?.message || "Workflow execution failed.");
    } finally {
      setExecuting(false);
    }
  };

  const handleCancelWorkflow = async (wfId: string) => {
    try {
      await supervisorApi.cancelWorkflow(wfId, "Cancelled from Cockpit");
      fetchWorkflows();
      if (selectedWorkflow?.id === wfId) {
        viewWorkflowDetails(wfId);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to cancel workflow.");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm">
      <div className="flex h-[90vh] w-full max-w-6xl flex-col rounded-xl border border-border bg-card text-card-foreground shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/30">
          <div>
            <h2 className="text-xl font-bold tracking-tight flex items-center gap-2">
              <span className="h-3 w-3 rounded-full bg-indigo-500 animate-pulse" />
              Workflow Supervisor & Multi-Agent Engine
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Phase 11 DAG Orchestration, Bounded Concurrency, and Inter-Agent Communication Bus
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          >
            ✕
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="flex border-b border-border bg-muted/10 px-6">
          <button
            onClick={() => setActiveTab("workflows")}
            className={`border-b-2 px-4 py-3 text-sm font-medium transition-colors ${
              activeTab === "workflows"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Active Workflows ({workflows.length})
          </button>
          <button
            onClick={() => setActiveTab("specialists")}
            className={`border-b-2 px-4 py-3 text-sm font-medium transition-colors ${
              activeTab === "specialists"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Registered Specialists ({specialists.length})
          </button>
          <button
            onClick={() => setActiveTab("compose")}
            className={`border-b-2 px-4 py-3 text-sm font-medium transition-colors ${
              activeTab === "compose"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Workflow Composer & DAG Inspector
          </button>
        </div>

        {/* Error Banner */}
        {error && (
          <div className="bg-destructive/10 border-b border-destructive/20 text-destructive px-6 py-2 text-sm flex items-center justify-between">
            <span>{error}</span>
            <button onClick={() => setError(null)} className="text-xs font-semibold">
              Dismiss
            </button>
          </div>
        )}

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* TAB 1: WORKFLOWS */}
          {activeTab === "workflows" && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 h-full">
              {/* Left Column: Workflows List */}
              <div className="lg:col-span-1 space-y-3 overflow-y-auto pr-1">
                <div className="flex justify-between items-center pb-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Workflow Instances
                  </span>
                  <button
                    onClick={fetchWorkflows}
                    className="text-xs text-primary hover:underline"
                  >
                    Refresh
                  </button>
                </div>
                {workflows.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                    No multi-agent workflows executed yet. Use the Composer tab to trigger one.
                  </div>
                ) : (
                  workflows.map((wf) => (
                    <div
                      key={wf.id}
                      onClick={() => viewWorkflowDetails(wf.id)}
                      className={`cursor-pointer rounded-lg border p-4 transition-all ${
                        selectedWorkflow?.id === wf.id
                          ? "border-primary bg-primary/5 shadow-sm"
                          : "border-border hover:bg-muted/50"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-mono font-medium text-muted-foreground">
                          {wf.id.substring(0, 16)}...
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 text-xs font-semibold ${
                            wf.status === "COMPLETED"
                              ? "bg-green-500/10 text-green-500"
                              : wf.status === "AWAITING_CONFIRMATION"
                              ? "bg-amber-500/10 text-amber-500"
                              : wf.status === "FAILED"
                              ? "bg-red-500/10 text-red-500"
                              : wf.status === "CANCELLED"
                              ? "bg-zinc-500/10 text-zinc-500"
                              : "bg-blue-500/10 text-blue-500"
                          }`}
                        >
                          {wf.status}
                        </span>
                      </div>
                      <div className="mt-2 text-sm font-medium line-clamp-2">{wf.goal}</div>
                      <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
                        <span>{new Date(wf.created_at).toLocaleTimeString()}</span>
                        {wf.status === "RUNNING" || wf.status === "AWAITING_CONFIRMATION" ? (
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleCancelWorkflow(wf.id);
                            }}
                            className="text-xs text-destructive hover:underline"
                          >
                            Cancel
                          </button>
                        ) : null}
                      </div>
                    </div>
                  ))
                )}
              </div>

              {/* Right Column: Workflow Details & Execution Trace */}
              <div className="lg:col-span-2 rounded-lg border border-border p-5 bg-muted/10 space-y-4 overflow-y-auto">
                {selectedWorkflow ? (
                  <div className="space-y-5">
                    <div className="border-b border-border pb-3">
                      <div className="flex items-center justify-between">
                        <h3 className="font-semibold text-lg">{selectedWorkflow.goal}</h3>
                        <span
                          className={`rounded px-2.5 py-1 text-xs font-semibold ${
                            selectedWorkflow.status === "COMPLETED"
                              ? "bg-green-500/10 text-green-500"
                              : selectedWorkflow.status === "AWAITING_CONFIRMATION"
                              ? "bg-amber-500/10 text-amber-500"
                              : "bg-muted text-muted-foreground"
                          }`}
                        >
                          {selectedWorkflow.status}
                        </span>
                      </div>
                      <p className="text-xs text-muted-foreground mt-1 font-mono">
                        Workflow ID: {selectedWorkflow.id} | Parent Task: {selectedWorkflow.parent_task_id}
                      </p>
                    </div>

                    {/* Subtask Execution Nodes */}
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-3">
                        Subtask Execution DAG ({selectedWorkflow.subtask_executions?.length || 0})
                      </h4>
                      <div className="space-y-3">
                        {selectedWorkflow.subtask_executions?.map((sub: any) => (
                          <div
                            key={sub.id}
                            className="rounded-lg border border-border bg-card p-4 space-y-2"
                          >
                            <div className="flex items-center justify-between">
                              <div className="flex items-center gap-2">
                                <span className="font-semibold text-sm">{sub.action}</span>
                                <span className="text-xs font-mono rounded bg-muted px-1.5 py-0.5 text-muted-foreground">
                                  {sub.assigned_specialist_id}
                                </span>
                              </div>
                              <span
                                className={`text-xs font-semibold rounded px-2 py-0.5 ${
                                  sub.status === "COMPLETED"
                                    ? "bg-green-500/10 text-green-500"
                                    : sub.status === "FAILED"
                                    ? "bg-red-500/10 text-red-500"
                                    : "bg-blue-500/10 text-blue-500"
                                }`}
                              >
                                {sub.status} {sub.verified ? "✓ Verified" : ""}
                              </span>
                            </div>

                            {/* Parameters */}
                            <div className="text-xs text-muted-foreground">
                              <span className="font-medium text-foreground">Parameters: </span>
                              <code>{JSON.stringify(sub.parameters)}</code>
                            </div>

                            {/* Evidence / Results */}
                            {sub.result && Object.keys(sub.result).length > 0 && (
                              <div className="rounded bg-muted/40 p-2 text-xs font-mono">
                                <div>Result: {JSON.stringify(sub.result)}</div>
                                {sub.evidence?.length > 0 && (
                                  <div className="mt-1 text-green-600 dark:text-green-400">
                                    Evidence: {JSON.stringify(sub.evidence)}
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Coordination Messages Log */}
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-3">
                        Inter-Agent Message Bus Log ({workflowLogs.length})
                      </h4>
                      <div className="max-h-48 overflow-y-auto space-y-2 rounded-lg border border-border bg-card p-3">
                        {workflowLogs.length === 0 ? (
                          <div className="text-xs text-muted-foreground text-center py-2">
                            No bus messages logged for this workflow.
                          </div>
                        ) : (
                          workflowLogs.map((log: any) => (
                            <div
                              key={log.id}
                              className="text-xs font-mono flex items-start gap-2 border-b border-border/40 pb-1.5 last:border-0"
                            >
                              <span className="text-muted-foreground shrink-0">
                                {new Date(log.timestamp).toLocaleTimeString()}
                              </span>
                              <span className="font-semibold text-primary shrink-0">
                                [{log.sender} → {log.recipient}]
                              </span>
                              <span className="text-foreground/90">{JSON.stringify(log.payload)}</span>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                    Select a workflow from the list to view its execution graph and telemetry.
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 2: SPECIALISTS */}
          {activeTab === "specialists" && (
            <div className="space-y-4">
              <div className="text-xs text-muted-foreground">
                The Supervisor coordinates 8 registered domain specialists with capability boundaries and risk tiers:
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {specialists.map((spec) => (
                  <div
                    key={spec.specialist_id}
                    className="rounded-lg border border-border bg-card p-4 flex flex-col justify-between space-y-3"
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <h4 className="font-semibold text-sm">{spec.name}</h4>
                        <span
                          className={`text-xs font-semibold rounded px-2 py-0.5 ${
                            spec.risk_tier === "LOW"
                              ? "bg-green-500/10 text-green-500"
                              : spec.risk_tier === "MEDIUM"
                              ? "bg-blue-500/10 text-blue-500"
                              : "bg-amber-500/10 text-amber-500"
                          }`}
                        >
                          Tier {spec.risk_tier}
                        </span>
                      </div>
                      <p className="text-xs text-muted-foreground mt-1.5">{spec.description}</p>
                    </div>

                    <div className="space-y-2 pt-2 border-t border-border">
                      <div className="text-xs font-medium">Capabilities:</div>
                      <div className="flex flex-wrap gap-1">
                        {spec.capabilities.map((cap) => (
                          <span
                            key={cap}
                            className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground font-mono"
                          >
                            {cap}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 3: COMPOSE & TEST */}
          {activeTab === "compose" && (
            <div className="space-y-6">
              <div className="rounded-lg border border-border bg-card p-5 space-y-4">
                <label className="text-sm font-semibold block">
                  Directive for Multi-Agent Task Decomposition
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={composePrompt}
                    onChange={(e) => setComposePrompt(e.target.value)}
                    placeholder="Enter directive (e.g. Research X and save note and notify)"
                    className="flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                  />
                  <button
                    onClick={handleDecompose}
                    disabled={executing || !composePrompt.trim()}
                    className="rounded-md bg-secondary text-secondary-foreground px-4 py-2 text-sm font-semibold hover:bg-secondary/80 disabled:opacity-50"
                  >
                    {executing ? "Analyzing..." : "1. Decompose DAG"}
                  </button>
                  <button
                    onClick={() => handleExecute()}
                    disabled={executing || !composePrompt.trim()}
                    className="rounded-md bg-primary text-primary-foreground px-5 py-2 text-sm font-semibold hover:bg-primary/90 disabled:opacity-50"
                  >
                    {executing ? "Executing..." : "2. Execute Workflow"}
                  </button>
                </div>
              </div>

              {/* Decomposed Plan Preview */}
              {decomposedPlan && (
                <div className="rounded-lg border border-border bg-card p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <h4 className="font-semibold text-sm">
                      Decomposed Subtasks ({decomposedPlan.subtasks.length})
                    </h4>
                    <span className="text-xs text-muted-foreground font-mono">
                      Workflow ID: {decomposedPlan.workflow_id}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                    {decomposedPlan.subtasks.map((st: SubtaskInfo, idx: number) => (
                      <div
                        key={st.subtask_id}
                        className="rounded border border-border bg-muted/20 p-3 space-y-2"
                      >
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-mono font-semibold">#{idx + 1} {st.subtask_id}</span>
                          <span className="rounded bg-primary/10 text-primary px-1.5 py-0.5 text-[10px]">
                            {st.assigned_specialist_id}
                          </span>
                        </div>
                        <div className="text-xs font-medium">{st.description}</div>
                        <div className="text-[11px] text-muted-foreground">
                          Action: <code className="text-foreground">{st.action}</code>
                        </div>
                        {st.prerequisites.length > 0 && (
                          <div className="text-[11px] text-amber-600 dark:text-amber-400">
                            Prerequisites: {st.prerequisites.join(", ")}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Execution Result */}
              {executionResult && (
                <div className="rounded-lg border border-border bg-card p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <h4 className="font-semibold text-sm">Execution Outcome</h4>
                    <span
                      className={`rounded px-2.5 py-1 text-xs font-semibold ${
                        executionResult.status === "COMPLETED"
                          ? "bg-green-500/10 text-green-500"
                          : executionResult.status === "AWAITING_CONFIRMATION"
                          ? "bg-amber-500/10 text-amber-500"
                          : "bg-red-500/10 text-red-500"
                      }`}
                    >
                      {executionResult.status}
                    </span>
                  </div>
                  <div className="text-sm">{executionResult.summary}</div>

                  {/* Sensitive Subtask Confirmation Banner */}
                  {executionResult.status === "AWAITING_CONFIRMATION" && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 space-y-2">
                      <div className="text-sm font-semibold text-amber-600 dark:text-amber-400">
                        Category C Action Awaiting User Authorization
                      </div>
                      <p className="text-xs text-muted-foreground">
                        The workflow contains a sensitive operation requiring explicit confirmation. Authorize to proceed:
                      </p>
                      <button
                        onClick={() => {
                          const awaitingId = Object.keys(executionResult.subtask_results).find(
                            (k) => executionResult.subtask_results[k].status === "AWAITING_CONFIRMATION"
                          );
                          handleExecute(awaitingId);
                        }}
                        className="rounded bg-amber-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
                      >
                        Authorize & Resume Workflow
                      </button>
                    </div>
                  )}

                  <div className="text-xs text-muted-foreground font-mono">
                    Duration: {executionResult.duration_seconds.toFixed(2)}s | Verified: {executionResult.verified ? "Yes" : "No"}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
