"use client";

import React, { useEffect, useState } from "react";
import { automationApi } from "@/lib/fusionApi";

export default function AutomationPanel({ onClose }: { onClose: () => void }) {
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [isRecording, setIsRecording] = useState(false);
  const [activeWorkflowId, setActiveWorkflowId] = useState<string | null>(null);
  const [workflowName, setWorkflowName] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    try {
      const listData = await automationApi.getWorkflows();
      const statusData = await automationApi.getStatus();
      setWorkflows(listData.workflows || []);
      setIsRecording(statusData.is_recording);
      setActiveWorkflowId(statusData.active_workflow_id);
    } catch (err: any) {
      console.error("Failed to load workflows:", err);
      setStatusMessage(`Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleStartRecord = async () => {
    if (!workflowName.trim()) {
      setStatusMessage("Please specify a workflow name before recording.");
      return;
    }
    setStatusMessage("Initializing Watch Me event listener...");
    try {
      const res = await automationApi.startRecording({ name: workflowName.trim() });
      setIsRecording(true);
      setActiveWorkflowId(res.workflow_id);
      setStatusMessage(`Recording started (ID: ${res.workflow_id}). Perform actions on your desktop.`);
      setWorkflowName("");
    } catch (err: any) {
      setStatusMessage(`Record error: ${err.message}`);
    }
  };

  const handleStopRecord = async () => {
    setStatusMessage("Finalizing recording and validating schema...");
    try {
      const res = await automationApi.stopRecording();
      setIsRecording(false);
      setActiveWorkflowId(null);
      setStatusMessage(`Recording complete! Saved ${res.step_count} verified actions.`);
      loadData();
    } catch (err: any) {
      setStatusMessage(`Stop record error: ${err.message}`);
    }
  };

  const handleReplay = async (workflowId: string) => {
    setStatusMessage(`Replaying workflow ${workflowId}...`);
    try {
      const res = await automationApi.replayWorkflow(workflowId);
      setStatusMessage(`Replay complete: ${res.steps_executed} steps executed successfully.`);
    } catch (err: any) {
      setStatusMessage(`Replay error: ${err.message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xl animate-fadeInScale">
      <div className="w-full max-w-3xl max-h-[85vh] bg-slate-950/90 backdrop-blur-2xl border border-slate-700/40 rounded-2xl p-6 flex flex-col shadow-2xl overflow-hidden font-sans">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-cyan-400" />
              <span>Watch Me Automation</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Deterministic Desktop Automation · Mouse & Keystroke Schema · Safe Replay
            </p>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full border border-slate-700/50 text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 flex items-center justify-center transition"
          >
            ✕
          </button>
        </div>

        {/* Status Message Notification */}
        {statusMessage && (
          <div className="my-3 p-3 rounded-xl bg-blue-950/40 border border-blue-500/30 text-xs text-blue-200">
            {statusMessage}
          </div>
        )}

        {/* Recorder Controller Box */}
        <div className="my-3 p-3.5 rounded-xl border border-slate-800 bg-slate-900/60 flex flex-col md:flex-row items-center justify-between gap-3">
          <div className="flex-1 w-full">
            {!isRecording ? (
              <div className="flex items-center space-x-2">
                <input
                  type="text"
                  value={workflowName}
                  onChange={(e) => setWorkflowName(e.target.value)}
                  placeholder="Enter workflow name (e.g. 'Open Notepad and Type')..."
                  className="flex-1 bg-slate-950/80 border border-slate-700/50 rounded-xl px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500/60"
                />
                <button
                  onClick={handleStartRecord}
                  className="px-4 py-2 bg-red-600 hover:bg-red-500 text-white text-xs font-medium rounded-xl transition flex items-center space-x-2 shadow-lg"
                >
                  <span className="w-2 h-2 rounded-full bg-white animate-pulse" />
                  <span>Start Recording</span>
                </button>
              </div>
            ) : (
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-ping" />
                  <span className="text-xs text-red-400 font-medium">
                    Recording Active: {activeWorkflowId}
                  </span>
                </div>
                <button
                  onClick={handleStopRecord}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium rounded-xl transition shadow-lg"
                >
                  Stop & Save
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Workflow Library */}
        <div className="flex-1 overflow-y-auto space-y-2 pr-2 scrollbar-thin">
          <div className="text-xs text-slate-400 font-medium uppercase tracking-wider pb-1">
            Saved Workflows ({workflows.length})
          </div>
          {loading ? (
            <div className="text-center py-12 text-sm text-slate-400 animate-pulse">
              Loading workflow repository...
            </div>
          ) : workflows.length === 0 ? (
            <div className="text-center py-12 text-sm text-slate-500">
              No recorded workflows found. Click &quot;Start Recording&quot; to create one.
            </div>
          ) : (
            workflows.map((wf) => (
              <div
                key={wf.id}
                className="p-3.5 rounded-xl border border-slate-800 bg-slate-900/40 hover:border-slate-700/60 transition flex items-center justify-between"
              >
                <div>
                  <div className="font-medium text-sm text-slate-200">{wf.name}</div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    Steps: {wf.step_count} · Created: {wf.created_at?.slice(0, 19).replace("T", " ")}
                  </div>
                </div>
                <button
                  onClick={() => handleReplay(wf.id)}
                  className="px-3 py-1.5 bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-400 text-xs font-medium rounded-lg transition"
                >
                  Replay
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
