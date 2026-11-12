"use client";

import React, { useEffect, useState } from "react";
import { automationApi, remindersApi } from "@/lib/fusionApi";

interface WorkflowItem {
  id: string;
  name: string;
  description?: string;
  trigger_keyword?: string;
  requires_elevation?: boolean;
  step_count?: number;
  created_at?: string;
}

interface ReminderItem {
  id: string;
  title: string;
  description?: string;
  scheduled_at: string;
  timezone: string;
  recurrence_type: string;
  recurrence_rule: any;
  status: string;
  next_run_at?: string;
  snoozed_until?: string;
  created_at?: string;
}

interface AutomationItem {
  id: string;
  name: string;
  description?: string;
  tool_name: string;
  tool_params: any;
  schedule_type: string;
  recurrence_rule: any;
  scheduled_at?: string;
  next_run_at?: string;
  status: string;
  requires_confirmation: boolean;
  max_retries: number;
  retry_count: number;
  last_status?: string;
  created_at?: string;
}

interface ExecutionLogItem {
  id: string;
  item_id: string;
  execution_type: string;
  scheduled_time: string;
  start_time: string;
  end_time?: string;
  status: string;
  result_json?: any;
  error_message?: string;
  retry_attempt: number;
  created_at?: string;
}

export default function AutomationPanel({ onClose }: { onClose: () => void }) {
  const [activeTab, setActiveTab] = useState<"reminders" | "automations" | "history" | "workflows">("reminders");
  const [loading, setLoading] = useState(true);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Telemetry
  const [telemetry, setTelemetry] = useState<any>(null);
  const [servicesStatus, setServicesStatus] = useState<any>(null);
  const [startingAll, setStartingAll] = useState(false);

  // Reminders State
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [remFilter, setRemFilter] = useState<string>("UPCOMING");
  const [newRemTitle, setNewRemTitle] = useState("");
  const [newRemDesc, setNewRemDesc] = useState("");
  const [newRemDate, setNewRemDate] = useState("");
  const [newRemRecurrence, setNewRemRecurrence] = useState("none");
  const [showCreateReminder, setShowCreateReminder] = useState(false);

  // Automations State
  const [automations, setAutomations] = useState<AutomationItem[]>([]);
  const [newAutoName, setNewAutoName] = useState("");
  const [newAutoTool, setNewAutoTool] = useState("get_system_telemetry");
  const [newAutoScheduleType, setNewAutoScheduleType] = useState("once");
  const [newAutoRecurrence, setNewAutoRecurrence] = useState("daily");
  const [newAutoDate, setNewAutoDate] = useState("");
  const [showCreateAuto, setShowCreateAuto] = useState(false);

  // History State
  const [logs, setLogs] = useState<ExecutionLogItem[]>([]);

  // Watch-Me Workflows State
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [isRecording, setIsRecording] = useState(false);
  const [workflowName, setWorkflowName] = useState("");
  const [triggerKeyword, setTriggerKeyword] = useState("");
  const [workflowDesc, setWorkflowDesc] = useState("");

  const loadData = async () => {
    try {
      setLoading(true);
      const [telRes, svcRes, remRes, autoRes, histRes, wfRes] = await Promise.all([
        automationApi.getSchedulerStatus().catch(() => null),
        automationApi.getServicesStatus().catch(() => null),
        remindersApi.list(remFilter === "ALL" ? undefined : remFilter).catch(() => ({ reminders: [] })),
        automationApi.getScheduled().catch(() => ({ automations: [] })),
        automationApi.getHistory().catch(() => ({ history: [] })),
        automationApi.getWorkflows().catch(() => ({ workflows: [] })),
      ]);

      if (telRes?.success) setTelemetry(telRes.status);
      if (svcRes?.success) setServicesStatus(svcRes);
      setReminders(remRes.reminders || []);
      setAutomations(autoRes.automations || []);
      setLogs(histRes.history || []);
      setWorkflows(wfRes.workflows || []);
    } catch (err: any) {
      console.warn("Failed to load automation data:", err);
    } finally {
      setLoading(false);
    }
  };

  const handleStartAllFunctions = async () => {
    try {
      setStartingAll(true);
      setStatusMessage("Activating automation scheduler, agents, MCP, voice, and companion subsystems...");
      const res = await automationApi.startAllFunctions();
      setServicesStatus(res);
      if (res.services?.scheduler) {
        setTelemetry((prev: any) => ({ ...prev, is_running: res.services.scheduler.active }));
      }
      setStatusMessage(res.message || "All FUSION-AI automation and subsystems active.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Activation error: ${err.message}`);
    } finally {
      setStartingAll(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [remFilter]);

  // Reminder Actions
  const handleCreateReminder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRemTitle.trim()) return;
    try {
      setStatusMessage("Saving reminder...");
      await remindersApi.create({
        title: newRemTitle.trim(),
        description: newRemDesc.trim(),
        scheduled_at: newRemDate ? new Date(newRemDate).toISOString() : undefined,
        recurrence_type: newRemRecurrence,
      });
      setNewRemTitle("");
      setNewRemDesc("");
      setNewRemDate("");
      setNewRemRecurrence("none");
      setShowCreateReminder(false);
      setStatusMessage("Reminder saved to durable scheduler.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Error: ${err.message}`);
    }
  };

  const handleSnooze = async (id: string) => {
    try {
      await remindersApi.snooze(id, 10);
      setStatusMessage("Reminder postponed by 10 minutes.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Error snoozing: ${err.message}`);
    }
  };

  const handleAcknowledge = async (id: string) => {
    try {
      await remindersApi.acknowledge(id);
      setStatusMessage("Reminder acknowledged.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Error: ${err.message}`);
    }
  };

  const handleDeleteReminder = async (id: string) => {
    try {
      await remindersApi.delete(id);
      setStatusMessage("Reminder removed.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Error: ${err.message}`);
    }
  };

  // Automation Actions
  const handleCreateAutomation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newAutoName.trim()) return;
    try {
      setStatusMessage("Registering automation schedule...");
      await automationApi.createScheduled({
        name: newAutoName.trim(),
        tool_name: newAutoTool,
        schedule_type: newAutoScheduleType,
        recurrence_rule: newAutoScheduleType === "recurring" ? { type: newAutoRecurrence, interval: 1 } : {},
        scheduled_at: newAutoDate ? new Date(newAutoDate).toISOString() : undefined,
      });
      setNewAutoName("");
      setNewAutoDate("");
      setShowCreateAuto(false);
      setStatusMessage("Scheduled automation created successfully.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Error: ${err.message}`);
    }
  };

  const handleTogglePause = async (item: AutomationItem) => {
    try {
      if (item.status === "ACTIVE") {
        await automationApi.pauseScheduled(item.id);
        setStatusMessage(`Automation '${item.name}' paused.`);
      } else {
        await automationApi.resumeScheduled(item.id);
        setStatusMessage(`Automation '${item.name}' resumed.`);
      }
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Error toggling: ${err.message}`);
    }
  };

  const handleTriggerNow = async (id: string) => {
    try {
      setStatusMessage("Executing automation immediately...");
      const res = await automationApi.triggerScheduled(id);
      if (res.result?.success) {
        setStatusMessage("Execution completed successfully.");
      } else {
        setStatusMessage(`Execution status: ${res.result?.status || "PENDING"}`);
      }
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Trigger error: ${err.message}`);
    }
  };

  const handleDeleteAuto = async (id: string) => {
    try {
      await automationApi.deleteScheduled(id);
      setStatusMessage("Automation schedule deleted.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Error: ${err.message}`);
    }
  };

  // Watch-Me Handlers
  const handleStartRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!workflowName.trim()) return;
    try {
      setStatusMessage("Starting Watch-Me listener...");
      await automationApi.startRecording({
        name: workflowName.trim(),
        trigger_keyword: triggerKeyword.trim(),
        description: workflowDesc.trim(),
      });
      setIsRecording(true);
      setStatusMessage("Watch-Me active. Actions performed in FUSION-AI are recorded.");
    } catch (err: any) {
      setStatusMessage(`Error: ${err.message}`);
    }
  };

  const handleStopRecord = async () => {
    try {
      setStatusMessage("Compiling workflow...");
      await automationApi.stopRecording();
      setIsRecording(false);
      setWorkflowName("");
      setStatusMessage("Workflow successfully saved and registered.");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Stop error: ${err.message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 backdrop-blur-md p-4 animate-fade-in">
      <div className="relative flex flex-col w-full max-w-5xl h-[90vh] bg-[#060914]/95 border border-[#ff1e42]/40 rounded-2xl shadow-[0_0_55px_rgba(255,30,66,0.18),0_0_55px_rgba(0,212,255,0.14)] overflow-hidden">
        {/* Top Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[#00d4ff]/25 bg-gradient-to-r from-[#ff1e42]/12 via-[#090d1e]/90 to-[#00d4ff]/12">
          <div className="flex items-center gap-3">
            <span className="text-2xl">⚡</span>
            <div>
              <h2 className="text-lg font-bold text-white tracking-wider flex items-center gap-2 font-display">
                DURABLE AUTOMATION & SYSTEM REACTOR
                <span className="px-2 py-0.5 text-xs bg-[#ff1e42]/15 text-[#ff5c77] border border-[#ff1e42]/40 rounded-full font-mono">
                  {servicesStatus ? `${servicesStatus.active_subsystems}/${servicesStatus.total_subsystems} ONLINE` : "ENGINE"}
                </span>
              </h2>
              <p className="text-xs text-slate-400 font-mono">
                Scheduler · Multi-Agent Commander · MCP Bridge · Neural Voice · Desktop Companion
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleStartAllFunctions}
              disabled={startingAll}
              className="px-3.5 py-1.5 rounded-lg text-xs font-bold tracking-wider uppercase text-white bg-gradient-to-r from-[#ff1e42] to-[#0099ff] hover:brightness-110 shadow-[0_0_18px_rgba(255,30,66,0.4)] transition-all disabled:opacity-50"
            >
              {startingAll ? "Activating..." : "⚡ Start Automation & All Functions"}
            </button>
            <button
              onClick={onClose}
              className="p-2 text-gray-400 hover:text-white rounded-lg hover:bg-white/5 transition-colors"
            >
              ✕
            </button>
          </div>
        </div>

        {/* Telemetry Status Bar */}
        <div className="grid grid-cols-2 md:grid-cols-6 gap-2 px-6 py-3 border-b border-[#00d4ff]/15 bg-[#080c1c]/80 text-xs font-mono">
          <div className="flex items-center gap-2">
            <span className={`w-2 h-2 rounded-full ${telemetry?.is_running ? "bg-[#00d4ff] animate-pulse" : "bg-[#ff1e42]"}`}></span>
            <span className="text-gray-400">SCHEDULER:</span>
            <span className="text-[#00d4ff] font-semibold">{telemetry?.is_running ? "ONLINE" : "STANDBY"}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-gray-400">AGENTS:</span>
            <span className="text-[#ff5c77] font-semibold">{servicesStatus?.services?.commander?.specialists ?? 6} ACTIVE</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-gray-400">MCP:</span>
            <span className="text-[#00d4ff] font-semibold">{servicesStatus?.services?.mcp?.connected ?? 0}/{servicesStatus?.services?.mcp?.configured ?? 1}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-gray-400">REMINDERS:</span>
            <span className="text-sky-300 font-semibold">{telemetry?.active_reminders ?? reminders.length}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-gray-400">AUTOMATIONS:</span>
            <span className="text-rose-400 font-semibold">{telemetry?.active_automations ?? automations.length}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-gray-400">EXECUTIONS:</span>
            <span className="text-amber-300 font-semibold">{telemetry?.total_executions ?? logs.length}</span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex border-b border-cyan-500/20 px-6 gap-2 bg-black/30">
          {[
            { id: "reminders", label: "Reminders", icon: "⏰" },
            { id: "automations", label: "Scheduled Tasks", icon: "⚙️" },
            { id: "history", label: "Execution Audit", icon: "📋" },
            { id: "workflows", label: "Watch-Me Replay", icon: "🎥" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center gap-2 px-4 py-3 text-sm font-medium transition-all border-b-2 ${
                activeTab === tab.id
                  ? "border-cyan-400 text-cyan-400 bg-cyan-500/10"
                  : "border-transparent text-gray-400 hover:text-white"
              }`}
            >
              <span>{tab.icon}</span>
              {tab.label}
            </button>
          ))}
        </div>

        {/* Feedback / Alert */}
        {statusMessage && (
          <div className="mx-6 mt-3 px-4 py-2 bg-cyan-950/40 border border-cyan-500/30 rounded-lg text-xs font-mono text-cyan-300 flex justify-between items-center">
            <span>{statusMessage}</span>
            <button onClick={() => setStatusMessage(null)} className="text-gray-400 hover:text-white">✕</button>
          </div>
        )}

        {/* Tab Content Area */}
        <div className="flex-1 overflow-y-auto p-6">
          {/* TAB 1: REMINDERS */}
          {activeTab === "reminders" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-gray-400 font-mono">FILTER:</span>
                  {["UPCOMING", "COMPLETED", "MISSED", "ALL"].map((f) => (
                    <button
                      key={f}
                      onClick={() => setRemFilter(f)}
                      className={`px-3 py-1 rounded-md text-xs font-mono transition-colors ${
                        remFilter === f
                          ? "bg-cyan-500/20 border border-cyan-500/50 text-cyan-300"
                          : "bg-white/5 text-gray-400 hover:text-white"
                      }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
                <button
                  onClick={() => setShowCreateReminder(!showCreateReminder)}
                  className="px-4 py-2 bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white rounded-lg text-xs font-semibold shadow-lg shadow-cyan-500/20 transition-all"
                >
                  {showCreateReminder ? "✕ Close Form" : "+ New Reminder"}
                </button>
              </div>

              {/* Create Reminder Form */}
              {showCreateReminder && (
                <form onSubmit={handleCreateReminder} className="p-4 bg-cyan-950/20 border border-cyan-500/20 rounded-xl space-y-3 animate-fade-in">
                  <h3 className="text-sm font-semibold text-cyan-400 font-mono">Create Scheduled Reminder</h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <input
                      type="text"
                      placeholder="Reminder title (e.g. Study DSA at 8 PM)"
                      value={newRemTitle}
                      onChange={(e) => setNewRemTitle(e.target.value)}
                      className="px-3 py-2 bg-black/40 border border-cyan-500/30 rounded-lg text-sm text-white placeholder-gray-500 focus:outline-none focus:border-cyan-400"
                      required
                    />
                    <input
                      type="datetime-local"
                      value={newRemDate}
                      onChange={(e) => setNewRemDate(e.target.value)}
                      className="px-3 py-2 bg-black/40 border border-cyan-500/30 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                    />
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <input
                      type="text"
                      placeholder="Optional description / details"
                      value={newRemDesc}
                      onChange={(e) => setNewRemDesc(e.target.value)}
                      className="px-3 py-2 bg-black/40 border border-cyan-500/30 rounded-lg text-sm text-white placeholder-gray-500 focus:outline-none focus:border-cyan-400"
                    />
                    <select
                      value={newRemRecurrence}
                      onChange={(e) => setNewRemRecurrence(e.target.value)}
                      className="px-3 py-2 bg-black/40 border border-cyan-500/30 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                    >
                      <option value="none">One-time (No recurrence)</option>
                      <option value="daily">Daily</option>
                      <option value="weekdays">Weekdays (Mon-Fri)</option>
                      <option value="weekly">Weekly</option>
                      <option value="monthly">Monthly</option>
                    </select>
                  </div>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowCreateReminder(false)}
                      className="px-3 py-1.5 text-xs text-gray-400 hover:text-white"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="px-4 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-white rounded-lg text-xs font-semibold"
                    >
                      Save Reminder
                    </button>
                  </div>
                </form>
              )}

              {/* Reminders List */}
              <div className="space-y-2">
                {reminders.length === 0 ? (
                  <div className="p-8 text-center text-gray-500 font-mono text-sm border border-dashed border-gray-800 rounded-xl">
                    No reminders found in category '{remFilter}'.
                  </div>
                ) : (
                  reminders.map((r) => (
                    <div
                      key={r.id}
                      className="flex flex-col md:flex-row md:items-center justify-between p-4 bg-white/5 border border-white/10 rounded-xl hover:border-cyan-500/30 transition-all gap-3"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-white text-sm">{r.title}</span>
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
                              r.status === "ACTIVE" || r.status === "PENDING"
                                ? "bg-cyan-500/10 text-cyan-400 border border-cyan-500/30"
                                : r.status === "COMPLETED" || r.status === "ACKNOWLEDGED"
                                ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                                : r.status === "SNOOZED"
                                ? "bg-purple-500/10 text-purple-400 border border-purple-500/30"
                                : "bg-red-500/10 text-red-400 border border-red-500/30"
                            }`}
                          >
                            {r.status}
                          </span>
                          {r.recurrence_type !== "none" && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-blue-500/10 text-blue-400 border border-blue-500/20">
                              🔁 {r.recurrence_type}
                            </span>
                          )}
                        </div>
                        {r.description && <p className="text-xs text-gray-400">{r.description}</p>}
                        <div className="flex items-center gap-4 text-[11px] text-gray-500 font-mono">
                          <span>📅 Due: {r.next_run_at || r.scheduled_at}</span>
                          {r.snoozed_until && <span>💤 Snoozed until: {r.snoozed_until}</span>}
                        </div>
                      </div>

                      <div className="flex items-center gap-2 self-end md:self-center">
                        <button
                          onClick={() => handleSnooze(r.id)}
                          className="px-2.5 py-1.5 bg-purple-500/10 hover:bg-purple-500/20 text-purple-300 border border-purple-500/30 rounded text-xs transition-colors"
                        >
                          💤 Snooze 10m
                        </button>
                        <button
                          onClick={() => handleAcknowledge(r.id)}
                          className="px-2.5 py-1.5 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 rounded text-xs transition-colors"
                        >
                          ✓ Done
                        </button>
                        <button
                          onClick={() => handleDeleteReminder(r.id)}
                          className="px-2.5 py-1.5 bg-red-500/10 hover:bg-red-500/20 text-red-300 border border-red-500/30 rounded text-xs transition-colors"
                        >
                          ✕ Delete
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* TAB 2: SCHEDULED AUTOMATIONS */}
          {activeTab === "automations" && (
            <div className="space-y-4">
              <div className="flex justify-between items-center">
                <p className="text-xs text-gray-400 font-mono">
                  Autonomous task workflows executing registered tools on deterministic schedules.
                </p>
                <button
                  onClick={() => setShowCreateAuto(!showCreateAuto)}
                  className="px-4 py-2 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white rounded-lg text-xs font-semibold shadow-lg shadow-purple-500/20 transition-all"
                >
                  {showCreateAuto ? "✕ Close Form" : "+ New Scheduled Task"}
                </button>
              </div>

              {/* Create Automation Form */}
              {showCreateAuto && (
                <form onSubmit={handleCreateAutomation} className="p-4 bg-purple-950/20 border border-purple-500/20 rounded-xl space-y-3 animate-fade-in">
                  <h3 className="text-sm font-semibold text-purple-400 font-mono">Schedule Tool Automation</h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <input
                      type="text"
                      placeholder="Automation Name (e.g. Hourly Telemetry Check)"
                      value={newAutoName}
                      onChange={(e) => setNewAutoName(e.target.value)}
                      className="px-3 py-2 bg-black/40 border border-purple-500/30 rounded-lg text-sm text-white focus:outline-none focus:border-purple-400"
                      required
                    />
                    <select
                      value={newAutoTool}
                      onChange={(e) => setNewAutoTool(e.target.value)}
                      className="px-3 py-2 bg-black/40 border border-purple-500/30 rounded-lg text-sm text-white focus:outline-none focus:border-purple-400"
                    >
                      <option value="get_system_telemetry">get_system_telemetry (Host CPU, RAM, Disk)</option>
                      <option value="list_files">list_files (Sandbox directory audit)</option>
                      <option value="list_apps">list_apps (Discovered apps check)</option>
                    </select>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <select
                      value={newAutoScheduleType}
                      onChange={(e) => setNewAutoScheduleType(e.target.value)}
                      className="px-3 py-2 bg-black/40 border border-purple-500/30 rounded-lg text-sm text-white focus:outline-none focus:border-purple-400"
                    >
                      <option value="once">Run Once</option>
                      <option value="recurring">Recurring Schedule</option>
                    </select>
                    {newAutoScheduleType === "recurring" ? (
                      <select
                        value={newAutoRecurrence}
                        onChange={(e) => setNewAutoRecurrence(e.target.value)}
                        className="px-3 py-2 bg-black/40 border border-purple-500/30 rounded-lg text-sm text-white focus:outline-none focus:border-purple-400"
                      >
                        <option value="daily">Daily</option>
                        <option value="weekdays">Weekdays (Mon-Fri)</option>
                        <option value="weekly">Weekly</option>
                        <option value="monthly">Monthly</option>
                      </select>
                    ) : (
                      <input
                        type="datetime-local"
                        value={newAutoDate}
                        onChange={(e) => setNewAutoDate(e.target.value)}
                        className="px-3 py-2 bg-black/40 border border-purple-500/30 rounded-lg text-sm text-white focus:outline-none focus:border-purple-400"
                      />
                    )}
                  </div>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowCreateAuto(false)}
                      className="px-3 py-1.5 text-xs text-gray-400 hover:text-white"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="px-4 py-1.5 bg-purple-600 hover:bg-purple-500 text-white rounded-lg text-xs font-semibold"
                    >
                      Register Automation
                    </button>
                  </div>
                </form>
              )}

              {/* Automations List */}
              <div className="space-y-2">
                {automations.length === 0 ? (
                  <div className="p-8 text-center text-gray-500 font-mono text-sm border border-dashed border-gray-800 rounded-xl">
                    No scheduled automations configured. Create one above!
                  </div>
                ) : (
                  automations.map((a) => (
                    <div
                      key={a.id}
                      className="flex flex-col md:flex-row md:items-center justify-between p-4 bg-white/5 border border-white/10 rounded-xl hover:border-purple-500/30 transition-all gap-3"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-white text-sm">{a.name}</span>
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
                              a.status === "ACTIVE"
                                ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                                : a.status === "PAUSED"
                                ? "bg-amber-500/10 text-amber-400 border border-amber-500/30"
                                : "bg-red-500/10 text-red-400 border border-red-500/30"
                            }`}
                          >
                            {a.status}
                          </span>
                          <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                            🛠️ {a.tool_name}
                          </span>
                          {a.requires_confirmation && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-amber-500/10 text-amber-400 border border-amber-500/20">
                              ⚠️ Requires Confirmation
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-4 text-[11px] text-gray-500 font-mono">
                          <span>Next Run: {a.next_run_at || "None"}</span>
                          <span>Last Status: {a.last_status || "None"}</span>
                        </div>
                      </div>

                      <div className="flex items-center gap-2 self-end md:self-center">
                        <button
                          onClick={() => handleTriggerNow(a.id)}
                          className="px-2.5 py-1.5 bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 rounded text-xs transition-colors"
                        >
                          ▶ Trigger Now
                        </button>
                        <button
                          onClick={() => handleTogglePause(a)}
                          className={`px-2.5 py-1.5 rounded text-xs border transition-colors ${
                            a.status === "ACTIVE"
                              ? "bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 border-amber-500/30"
                              : "bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 border-emerald-500/30"
                          }`}
                        >
                          {a.status === "ACTIVE" ? "⏸ Pause" : "▶ Resume"}
                        </button>
                        <button
                          onClick={() => handleDeleteAuto(a.id)}
                          className="px-2.5 py-1.5 bg-red-500/10 hover:bg-red-500/20 text-red-300 border border-red-500/30 rounded text-xs transition-colors"
                        >
                          ✕
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* TAB 3: EXECUTION HISTORY */}
          {activeTab === "history" && (
            <div className="space-y-3">
              <p className="text-xs text-gray-400 font-mono">
                Persistent execution logs with idempotency keys, timestamps, and error recovery traces.
              </p>
              {logs.length === 0 ? (
                <div className="p-8 text-center text-gray-500 font-mono text-sm border border-dashed border-gray-800 rounded-xl">
                  No execution logs recorded yet.
                </div>
              ) : (
                <div className="space-y-2">
                  {logs.map((log) => (
                    <div
                      key={log.id}
                      className="p-3 bg-white/5 border border-white/10 rounded-lg font-mono text-xs space-y-1 hover:border-cyan-500/30 transition-all"
                    >
                      <div className="flex justify-between items-center">
                        <div className="flex items-center gap-2">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              log.status === "SUCCESS"
                                ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                                : log.status === "FAILED"
                                ? "bg-red-500/10 text-red-400 border border-red-500/30"
                                : log.status === "AWAITING_CONFIRMATION"
                                ? "bg-amber-500/10 text-amber-400 border border-amber-500/30"
                                : "bg-cyan-500/10 text-cyan-400 border border-cyan-500/30"
                            }`}
                          >
                            {log.status}
                          </span>
                          <span className="text-gray-300 font-semibold">{log.execution_type} ({log.item_id})</span>
                        </div>
                        <span className="text-gray-500">{log.start_time}</span>
                      </div>
                      {log.error_message && (
                        <p className="text-red-400 text-[11px]">Error: {log.error_message}</p>
                      )}
                      {log.result_json && (
                        <pre className="text-[10px] text-gray-400 overflow-x-auto bg-black/30 p-2 rounded">
                          {JSON.stringify(log.result_json, null, 2)}
                        </pre>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 4: WATCH-ME REPLAY */}
          {activeTab === "workflows" && (
            <div className="space-y-4">
              <div className="p-4 bg-white/5 border border-white/10 rounded-xl space-y-3">
                <h3 className="text-sm font-semibold text-white">Watch-Me Interactive Task Recorder</h3>
                <p className="text-xs text-gray-400">
                  Record real-time user directives into multi-step repeatable workflows.
                </p>
                {!isRecording ? (
                  <form onSubmit={handleStartRecord} className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Workflow name (e.g. Daily Setup)"
                      value={workflowName}
                      onChange={(e) => setWorkflowName(e.target.value)}
                      className="flex-1 px-3 py-2 bg-black/40 border border-white/10 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                      required
                    />
                    <button
                      type="submit"
                      className="px-4 py-2 bg-red-600 hover:bg-red-500 text-white rounded-lg text-xs font-semibold flex items-center gap-1.5"
                    >
                      <span className="w-2 h-2 rounded-full bg-white animate-ping"></span>
                      Record
                    </button>
                  </form>
                ) : (
                  <div className="flex items-center justify-between p-3 bg-red-500/10 border border-red-500/30 rounded-lg">
                    <span className="text-xs text-red-300 font-mono animate-pulse">● Recording active session...</span>
                    <button
                      onClick={handleStopRecord}
                      className="px-3 py-1.5 bg-red-600 hover:bg-red-500 text-white rounded text-xs font-semibold"
                    >
                      Stop & Save
                    </button>
                  </div>
                )}
              </div>

              {/* Workflows List */}
              <div className="space-y-2">
                <h4 className="text-xs font-mono text-gray-400 uppercase tracking-wider">Saved Workflows ({workflows.length})</h4>
                {workflows.map((wf) => (
                  <div
                    key={wf.id}
                    className="flex justify-between items-center p-3 bg-white/5 border border-white/10 rounded-lg"
                  >
                    <div>
                      <span className="text-sm font-semibold text-white">{wf.name}</span>
                      {wf.description && <p className="text-xs text-gray-400">{wf.description}</p>}
                    </div>
                    <button
                      onClick={async () => {
                        try {
                          setStatusMessage(`Replaying workflow '${wf.name}'...`);
                          const res = await automationApi.replayWorkflow(wf.id);
                          setStatusMessage(`Replayed successfully (${res.steps_executed} steps).`);
                        } catch (err: any) {
                          setStatusMessage(`Replay failed: ${err.message}`);
                        }
                      }}
                      className="px-3 py-1 bg-cyan-600 hover:bg-cyan-500 text-white rounded text-xs font-semibold"
                    >
                      ▶ Replay
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
