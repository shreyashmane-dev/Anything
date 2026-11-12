"use client";

import React, { useEffect, useState, useMemo } from "react";
import { productivityApi, automationApi, API_BASE } from "@/lib/fusionApi";
import { useToast } from "@/components/ui/Toast";
import { NumberTicker } from "@/components/ui/NumberTicker";
import { MagicCard } from "@/components/ui/MagicCard";

interface ProductivityItem {
  id: string;
  type: "task" | "reminder" | "note" | "briefing";
  title: string;
  content?: string;
  due_at?: string | null;
  is_completed?: boolean;
  created_at?: string;
  priority?: "high" | "medium" | "low";
  category?: string;
}

interface WorkflowItem {
  id: string;
  name: string;
  description?: string;
  trigger_keyword?: string;
  step_count?: number;
  created_at?: string;
}

interface TaskExecution {
  id: string;
  command: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled";
  steps: any[];
  created_at: string;
}

type TabType = "overview" | "agenda" | "tasks" | "reminders" | "automation" | "history";

export default function ProductivityPanel({
  language,
  onClose,
}: {
  language: "en" | "mr" | "hi";
  onClose: () => void;
}) {
  const toast = useToast();
  const [activeTab, setActiveTab] = useState<TabType>("overview");
  const [items, setItems] = useState<ProductivityItem[]>([]);
  const [stats, setStats] = useState<any>({
    total: 0,
    completed: 0,
    pending: 0,
    overdue: 0,
    upcoming_reminders: 0,
    notes_count: 0,
  });
  const [dailyBriefing, setDailyBriefing] = useState<any>(null);
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [taskExecutions, setTaskExecutions] = useState<TaskExecution[]>([]);
  const [loading, setLoading] = useState(true);

  // Form states
  const [newTitle, setNewTitle] = useState("");
  const [newContent, setNewContent] = useState("");
  const [newType, setNewType] = useState<"task" | "reminder" | "note">("task");
  const [newDueDate, setNewDueDate] = useState("");
  const [newPriority, setNewPriority] = useState<"high" | "medium" | "low">("medium");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ text: string; type: "info" | "success" | "error" } | null>(null);

  // Search & Filter
  const [searchQuery, setSearchQuery] = useState("");
  const [filterPriority, setFilterPriority] = useState<string>("all");
  const [filterStatus, setFilterStatus] = useState<string>("all");

  // Agenda View Calendar state
  const [agendaDate, setAgendaDate] = useState<Date>(new Date());
  const [agendaViewMode, setAgendaViewMode] = useState<"day" | "week" | "month">("day");

  // Automation Watch-Me state
  const [isRecording, setIsRecording] = useState(false);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [workflowName, setWorkflowName] = useState("");
  const [triggerKeyword, setTriggerKeyword] = useState("");
  const [replayingWfId, setReplayingWfId] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [itemsRes, statsRes, briefRes, wfRes] = await Promise.all([
        productivityApi.getItems(),
        productivityApi.getStats().catch(() => ({
          total: 0,
          completed: 0,
          pending: 0,
          overdue: 0,
          upcoming_reminders: 0,
          notes_count: 0,
        })),
        productivityApi.getDailyBriefing(language).catch(() => null),
        automationApi.getWorkflows().catch(() => ({ workflows: [] })),
      ]);

      setItems(itemsRes.items || []);
      setStats(statsRes);
      setDailyBriefing(briefRes);
      setWorkflows(wfRes.workflows || []);

      // Load task executions for history
      try {
        const tasksRes = await fetch(`${API_BASE}/api/tasks`, { credentials: "include" });
        if (tasksRes.ok) {
          const tData = await tasksRes.json();
          setTaskExecutions(tData.tasks || []);
        }
      } catch {}
    } catch (err: any) {
      console.warn("Productivity load error:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [language]);

  const handleCreateItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim() || isSubmitting) return;

    setIsSubmitting(true);
    setFeedback({ text: "Registering item...", type: "info" });
    try {
      await productivityApi.createItem({
        title: newTitle.trim(),
        type: newType,
        content: newContent.trim(),
        due_at: newDueDate ? new Date(newDueDate).toISOString() : undefined,
      });

      setNewTitle("");
      setNewContent("");
      setNewDueDate("");
      setFeedback({ text: `Successfully added ${newType}!`, type: "success" });
      toast.success(`Successfully registered ${newType}: "${newTitle.trim()}"`, "Agenda Updated");
      setTimeout(() => setFeedback(null), 3000);
      await loadData();
    } catch (err: any) {
      setFeedback({ text: `Failed to create item: ${err.message}`, type: "error" });
      toast.error(`Failed to create item: ${err.message}`, "Item Creation Error");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleToggleComplete = async (item: ProductivityItem) => {
    try {
      await productivityApi.toggleItem(item.id);
      toast.success(`Updated status for "${item.title}"`, "Agenda Synced");
      await loadData();
    } catch (err: any) {
      setFeedback({ text: `Update error: ${err.message}`, type: "error" });
      toast.error(`Update error: ${err.message}`, "Update Failed");
    }
  };

  const handleDeleteItem = async (item: ProductivityItem) => {
    if (!confirm(`Are you sure you want to delete '${item.title}'?`)) return;
    try {
      await productivityApi.deleteItem(item.id);
      setFeedback({ text: `Deleted '${item.title}'.`, type: "info" });
      setTimeout(() => setFeedback(null), 2500);
      await loadData();
    } catch (err: any) {
      setFeedback({ text: `Delete error: ${err.message}`, type: "error" });
    }
  };

  const handleStartRecordWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!workflowName.trim()) {
      setFeedback({ text: "Please enter a workflow name.", type: "error" });
      return;
    }
    try {
      setFeedback({ text: "Starting Watch-Me macro listener...", type: "info" });
      const res = await automationApi.startRecording({
        name: workflowName.trim(),
        trigger_keyword: triggerKeyword.trim(),
      });
      setIsRecording(true);
      setActiveSessionId(res.workflow_id);
      setFeedback({ text: "Watch-Me recording ACTIVE. Your desktop & AI actions are being indexed.", type: "success" });
    } catch (err: any) {
      setFeedback({ text: `Recording error: ${err.message}`, type: "error" });
    }
  };

  const handleStopRecordWorkflow = async () => {
    try {
      setFeedback({ text: "Finalizing and registering workflow...", type: "info" });
      await automationApi.stopRecording(activeSessionId || "");
      setIsRecording(false);
      setActiveSessionId(null);
      setWorkflowName("");
      setTriggerKeyword("");
      setFeedback({ text: "Workflow recorded and compiled successfully!", type: "success" });
      setTimeout(() => setFeedback(null), 3000);
      await loadData();
    } catch (err: any) {
      setFeedback({ text: `Error finalizing workflow: ${err.message}`, type: "error" });
    }
  };

  const handleReplayWorkflow = async (wf: WorkflowItem) => {
    setReplayingWfId(wf.id);
    setFeedback({ text: `Replaying workflow '${wf.name}'...`, type: "info" });
    try {
      const res = await automationApi.replayWorkflow(wf.id);
      setFeedback({
        text: `Workflow '${wf.name}' executed successfully (${res.steps_executed} steps).`,
        type: "success",
      });
      await loadData();
    } catch (err: any) {
      setFeedback({ text: `Workflow replay failed: ${err.message}`, type: "error" });
    } finally {
      setReplayingWfId(null);
    }
  };

  // Filtered lists
  const filteredTasks = useMemo(() => {
    return items
      .filter((i) => i.type === "task")
      .filter((i) => {
        const matchesSearch = !searchQuery || i.title.toLowerCase().includes(searchQuery.toLowerCase());
        const matchesStatus =
          filterStatus === "all" ||
          (filterStatus === "completed" && i.is_completed) ||
          (filterStatus === "pending" && !i.is_completed);
        return matchesSearch && matchesStatus;
      });
  }, [items, searchQuery, filterStatus]);

  const filteredReminders = useMemo(() => {
    return items
      .filter((i) => i.type === "reminder")
      .filter((i) => !searchQuery || i.title.toLowerCase().includes(searchQuery.toLowerCase()));
  }, [items, searchQuery]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-6xl h-[88vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header flex items-center justify-between px-6 py-4 border-b border-border-subtle bg-bg-surface/90">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-accent-cyan/10 border border-accent-cyan/30 flex items-center justify-center text-accent-cyan">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
              </svg>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-sm font-semibold tracking-wide text-text-primary">
                  Productivity, Agenda & Workflow Automation
                </h2>
                <span className="fusion-badge fusion-badge-cyan">
                  {stats.total || items.length} Active Items
                </span>
                <span className="fusion-badge fusion-badge-emerald">
                  {stats.completed} Completed
                </span>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Task decomposition, scheduled agenda calendar, persistent reminders, and Watch-Me automation pipelines
              </p>
            </div>
          </div>
          <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
            ✕
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="px-6 py-2.5 border-b border-border-subtle bg-bg-surface/60 flex items-center justify-between">
          <div className="flex items-center space-x-1.5 overflow-x-auto">
            {[
              { id: "overview", label: "Executive Overview" },
              { id: "agenda", label: "Agenda & Calendar" },
              { id: "tasks", label: `Tasks (${filteredTasks.length})` },
              { id: "reminders", label: `Reminders (${filteredReminders.length})` },
              { id: "automation", label: `Automations (${workflows.length})` },
              { id: "history", label: `Execution History (${taskExecutions.length})` },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                  activeTab === tab.id
                    ? "bg-accent-cyan/20 text-accent-cyan border border-accent-cyan/40"
                    : "text-text-muted hover:text-text-primary hover:bg-bg-card"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="text-xs font-mono text-text-muted">
            {language === "mr" ? "मराठी आणि इंग्रजी" : "Bilingual Runtime (EN/MR)"}
          </div>
        </div>

        {/* Status Feedback Banner */}
        {feedback && (
          <div
            className={`px-6 py-2 text-xs flex items-center justify-between border-b ${
              feedback.type === "success"
                ? "bg-accent-emerald/10 border-accent-emerald/30 text-accent-emerald"
                : feedback.type === "error"
                ? "bg-accent-rose/10 border-accent-rose/30 text-accent-rose"
                : "bg-accent-cyan/10 border-accent-cyan/30 text-accent-cyan"
            }`}
          >
            <span>{feedback.text}</span>
            <button onClick={() => setFeedback(null)} className="ml-3 hover:opacity-75">
              ✕
            </button>
          </div>
        )}

        {/* Tab Content Body */}
        <div className="flex-1 overflow-y-auto p-6 scrollbar-thin">
          {/* TAB 1: EXECUTIVE OVERVIEW */}
          {activeTab === "overview" && (
            <div className="space-y-6">
              {/* Daily Briefing Card */}
              {dailyBriefing && (
                <div className="p-4 rounded-xl border border-accent-cyan/30 bg-accent-cyan/5 flex items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center space-x-2 mb-1">
                      <span className="w-2 h-2 rounded-full bg-accent-cyan animate-pulse" />
                      <span className="text-xs font-semibold uppercase tracking-wider text-accent-cyan">
                        Daily Operational Briefing
                      </span>
                      <span className="text-[10px] text-text-muted font-mono">{dailyBriefing.date}</span>
                    </div>
                    <p className="text-xs text-text-secondary leading-relaxed">{dailyBriefing.summary}</p>
                  </div>
                  <button
                    onClick={loadData}
                    className="fusion-btn-secondary text-xs px-3 py-1 whitespace-nowrap"
                  >
                    Refresh Briefing
                  </button>
                </div>
              )}

              {/* Stat Metric Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                <MagicCard className="p-3.5 space-y-1">
                  <div className="text-[10px] text-text-muted uppercase tracking-wider">Total Items</div>
                  <div className="text-xl font-bold text-text-primary mt-1 font-mono">
                    <NumberTicker value={stats.total || items.length} />
                  </div>
                </MagicCard>
                <MagicCard className="p-3.5 space-y-1">
                  <div className="text-[10px] text-text-muted uppercase tracking-wider">Completed</div>
                  <div className="text-xl font-bold text-accent-emerald mt-1 font-mono">
                    <NumberTicker value={stats.completed || 0} />
                  </div>
                </MagicCard>
                <MagicCard className="p-3.5 space-y-1">
                  <div className="text-[10px] text-text-muted uppercase tracking-wider">Pending</div>
                  <div className="text-xl font-bold text-accent-amber mt-1 font-mono">
                    <NumberTicker value={stats.pending || items.filter(i => !i.is_completed).length} />
                  </div>
                </MagicCard>
                <MagicCard className="p-3.5 space-y-1">
                  <div className="text-[10px] text-text-muted uppercase tracking-wider">Overdue</div>
                  <div className="text-xl font-bold text-accent-rose mt-1 font-mono">
                    <NumberTicker value={stats.overdue || 0} />
                  </div>
                </MagicCard>
                <MagicCard className="p-3.5 space-y-1">
                  <div className="text-[10px] text-text-muted uppercase tracking-wider">Reminders</div>
                  <div className="text-xl font-bold text-sky-400 mt-1 font-mono">
                    <NumberTicker value={filteredReminders.length} />
                  </div>
                </MagicCard>
                <MagicCard className="p-3.5 space-y-1">
                  <div className="text-[10px] text-text-muted uppercase tracking-wider">Workflows</div>
                  <div className="text-xl font-bold text-purple-400 mt-1 font-mono">
                    <NumberTicker value={workflows.length} />
                  </div>
                </MagicCard>
              </div>

              {/* Quick Item Creation Bar */}
              <form onSubmit={handleCreateItem} className="p-4 rounded-xl border border-border-subtle bg-bg-card/70 flex flex-wrap items-center gap-3">
                <div className="flex items-center space-x-2">
                  <select
                    value={newType}
                    onChange={(e: any) => setNewType(e.target.value)}
                    className="bg-bg-surface border border-border-subtle rounded-lg px-2.5 py-1.5 text-xs text-accent-cyan font-medium focus:outline-none"
                  >
                    <option value="task">Task</option>
                    <option value="reminder">Reminder</option>
                    <option value="note">Note</option>
                  </select>
                </div>

                <input
                  type="text"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder={`Enter ${newType} title (e.g. Prepare architecture brief)...`}
                  className="flex-1 min-w-[200px] bg-bg-surface border border-border-subtle rounded-lg px-3 py-1.5 text-xs text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent-cyan/60"
                />

                <input
                  type="datetime-local"
                  value={newDueDate}
                  onChange={(e) => setNewDueDate(e.target.value)}
                  className="bg-bg-surface border border-border-subtle rounded-lg px-2.5 py-1.5 text-xs text-text-secondary focus:outline-none"
                  title="Due Date / Reminder Time"
                />

                <button
                  type="submit"
                  disabled={isSubmitting || !newTitle.trim()}
                  className="fusion-btn-primary px-4 py-1.5 text-xs disabled:opacity-50"
                >
                  {isSubmitting ? "Adding..." : "+ Create Item"}
                </button>
              </form>

              {/* Recent Pending Agenda Items Preview */}
              <div className="space-y-2">
                <div className="text-xs font-semibold text-text-secondary uppercase tracking-wider">
                  Upcoming Priority Items
                </div>
                <div className="space-y-2">
                  {items.filter(i => !i.is_completed).slice(0, 5).map((item) => (
                    <div
                      key={item.id}
                      className="p-3 rounded-lg border border-border-subtle bg-bg-surface/60 hover:bg-bg-surface transition flex items-center justify-between"
                    >
                      <div className="flex items-center space-x-3">
                        <input
                          type="checkbox"
                          checked={item.is_completed}
                          onChange={() => handleToggleComplete(item)}
                          className="rounded accent-accent-cyan cursor-pointer w-4 h-4"
                        />
                        <div>
                          <div className="text-xs font-medium text-text-primary">{item.title}</div>
                          <div className="text-[10px] text-text-muted">
                            Type: <span className="capitalize">{item.type}</span>
                            {item.due_at && ` • Due: ${new Date(item.due_at).toLocaleDateString()}`}
                          </div>
                        </div>
                      </div>
                      <button
                        onClick={() => handleDeleteItem(item)}
                        className="text-xs text-text-muted hover:text-accent-rose px-2 py-1 rounded"
                        title="Delete item"
                      >
                        ✕
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: AGENDA & CALENDAR */}
          {activeTab === "agenda" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between p-3 rounded-xl border border-border-subtle bg-bg-surface/60">
                <div className="flex items-center space-x-3">
                  <button
                    onClick={() => {
                      const d = new Date(agendaDate);
                      d.setDate(d.getDate() - 1);
                      setAgendaDate(d);
                    }}
                    className="p-1.5 rounded hover:bg-bg-card text-text-muted hover:text-text-primary"
                  >
                    ◀
                  </button>
                  <span className="text-sm font-semibold text-text-primary font-mono">
                    {agendaDate.toLocaleDateString(undefined, { weekday: "long", year: "numeric", month: "long", day: "numeric" })}
                  </span>
                  <button
                    onClick={() => {
                      const d = new Date(agendaDate);
                      d.setDate(d.getDate() + 1);
                      setAgendaDate(d);
                    }}
                    className="p-1.5 rounded hover:bg-bg-card text-text-muted hover:text-text-primary"
                  >
                    ▶
                  </button>
                  <button
                    onClick={() => setAgendaDate(new Date())}
                    className="fusion-btn-secondary text-[11px] px-2.5 py-1"
                  >
                    Today
                  </button>
                </div>

                <div className="flex items-center space-x-1">
                  {(["day", "week", "month"] as const).map((mode) => (
                    <button
                      key={mode}
                      onClick={() => setAgendaViewMode(mode)}
                      className={`px-2.5 py-1 rounded text-xs capitalize ${
                        agendaViewMode === mode
                          ? "bg-accent-cyan/20 text-accent-cyan border border-accent-cyan/40"
                          : "text-text-muted hover:text-text-primary"
                      }`}
                    >
                      {mode} View
                    </button>
                  ))}
                </div>
              </div>

              {/* Day Agenda Timeline */}
              <div className="space-y-2">
                {items.length === 0 ? (
                  <div className="text-center py-12 text-text-muted text-xs">
                    No agenda events scheduled. Use the form above to register upcoming tasks.
                  </div>
                ) : (
                  items.map((item) => (
                    <div
                      key={item.id}
                      className="p-3.5 rounded-xl border border-border-subtle bg-bg-card/70 flex items-center justify-between"
                    >
                      <div className="flex items-center space-x-3">
                        <div className={`w-2.5 h-2.5 rounded-full ${item.is_completed ? "bg-accent-emerald" : "bg-accent-cyan"}`} />
                        <div>
                          <div className={`text-xs font-medium ${item.is_completed ? "line-through text-text-muted" : "text-text-primary"}`}>
                            {item.title}
                          </div>
                          {item.content && <p className="text-[11px] text-text-muted mt-0.5">{item.content}</p>}
                        </div>
                      </div>
                      <div className="flex items-center space-x-3 text-xs">
                        <span className="font-mono text-text-muted">
                          {item.due_at ? new Date(item.due_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : "All Day"}
                        </span>
                        <button
                          onClick={() => handleToggleComplete(item)}
                          className="fusion-btn-secondary text-[11px] px-2.5 py-0.5"
                        >
                          {item.is_completed ? "Reopen" : "Complete"}
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* TAB 3: TASKS DASHBOARD */}
          {activeTab === "tasks" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl border border-border-subtle bg-bg-surface/60">
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter tasks by keyword..."
                  className="bg-bg-card border border-border-subtle rounded-lg px-3 py-1.5 text-xs text-text-primary focus:outline-none w-64"
                />

                <div className="flex items-center space-x-2 text-xs">
                  <span className="text-text-muted">Status:</span>
                  <select
                    value={filterStatus}
                    onChange={(e) => setFilterStatus(e.target.value)}
                    className="bg-bg-card border border-border-subtle rounded-lg px-2.5 py-1 text-xs text-text-secondary focus:outline-none"
                  >
                    <option value="all">All Tasks</option>
                    <option value="pending">Pending Only</option>
                    <option value="completed">Completed Only</option>
                  </select>
                </div>
              </div>

              <div className="space-y-2">
                {filteredTasks.map((task) => (
                  <div
                    key={task.id}
                    className="p-3.5 rounded-xl border border-border-subtle bg-bg-card/70 flex items-center justify-between hover:border-accent-cyan/30 transition"
                  >
                    <div className="flex items-center space-x-3">
                      <input
                        type="checkbox"
                        checked={task.is_completed}
                        onChange={() => handleToggleComplete(task)}
                        className="rounded accent-accent-cyan cursor-pointer w-4 h-4"
                      />
                      <div>
                        <div className={`text-xs font-semibold ${task.is_completed ? "line-through text-text-muted" : "text-text-primary"}`}>
                          {task.title}
                        </div>
                        {task.content && <p className="text-[11px] text-text-muted mt-0.5">{task.content}</p>}
                      </div>
                    </div>
                    <div className="flex items-center space-x-2">
                      <span className="fusion-badge fusion-badge-cyan">
                        Task
                      </span>
                      <button
                        onClick={() => handleDeleteItem(task)}
                        className="text-text-muted hover:text-accent-rose text-xs p-1"
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 4: REMINDERS DASHBOARD */}
          {activeTab === "reminders" && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {filteredReminders.map((rem) => (
                  <div
                    key={rem.id}
                    className="p-4 rounded-xl border border-border-subtle bg-bg-card/70 space-y-2 flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-start justify-between">
                        <h4 className="text-xs font-semibold text-text-primary">{rem.title}</h4>
                        <span className="fusion-badge fusion-badge-amber">
                          Reminder
                        </span>
                      </div>
                      {rem.content && <p className="text-[11px] text-text-muted mt-1">{rem.content}</p>}
                    </div>

                    <div className="pt-2 border-t border-border-subtle/40 flex items-center justify-between text-xs">
                      <span className="text-[10px] text-text-muted font-mono">
                        {rem.due_at ? `Due: ${new Date(rem.due_at).toLocaleString()}` : "Active"}
                      </span>
                      <div className="flex items-center space-x-2">
                        <button
                          onClick={() => handleToggleComplete(rem)}
                          className="fusion-btn-secondary text-[10px] px-2 py-0.5"
                        >
                          {rem.is_completed ? "Dismissed" : "Dismiss"}
                        </button>
                        <button
                          onClick={() => handleDeleteItem(rem)}
                          className="text-text-muted hover:text-accent-rose text-xs"
                        >
                          ✕
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 5: WORKFLOW AUTOMATION (WATCH-ME) */}
          {activeTab === "automation" && (
            <div className="space-y-6">
              {/* Watch-Me Recorder Control Card */}
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/70 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-text-primary flex items-center space-x-2">
                      <span className={`w-2 h-2 rounded-full ${isRecording ? "bg-accent-rose animate-ping" : "bg-accent-cyan"}`} />
                      <span>Watch-Me: Task Learning & Macro Engine</span>
                    </h3>
                    <p className="text-xs text-text-muted mt-0.5">
                      Record real desktop, application, and file management steps into executable deterministic workflows
                    </p>
                  </div>
                  {isRecording && (
                    <span className="fusion-badge fusion-badge-danger">
                      Recording Active
                    </span>
                  )}
                </div>

                {!isRecording ? (
                  <form onSubmit={handleStartRecordWorkflow} className="flex flex-wrap items-center gap-3 pt-2">
                    <input
                      type="text"
                      value={workflowName}
                      onChange={(e) => setWorkflowName(e.target.value)}
                      placeholder="Workflow name (e.g. Daily Setup Routine)..."
                      className="flex-1 min-w-[220px] bg-bg-card border border-border-subtle rounded-lg px-3 py-1.5 text-xs text-text-primary focus:outline-none"
                    />
                    <input
                      type="text"
                      value={triggerKeyword}
                      onChange={(e) => setTriggerKeyword(e.target.value)}
                      placeholder="Trigger keyword (optional)..."
                      className="w-48 bg-bg-card border border-border-subtle rounded-lg px-3 py-1.5 text-xs text-text-primary focus:outline-none"
                    />
                    <button type="submit" className="fusion-btn-primary px-4 py-1.5 text-xs">
                      ● Start Recording
                    </button>
                  </form>
                ) : (
                  <div className="flex items-center justify-between p-3 rounded-lg bg-accent-rose/10 border border-accent-rose/30">
                    <span className="text-xs text-accent-rose font-medium">
                      Recording actions. Perform actions via transceiver or desktop.
                    </span>
                    <button
                      onClick={handleStopRecordWorkflow}
                      className="fusion-btn-danger text-xs px-4 py-1.5"
                    >
                      ■ Stop & Save Workflow
                    </button>
                  </div>
                )}
              </div>

              {/* Registered Workflows Grid */}
              <div className="space-y-3">
                <div className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                  Registered Automations ({workflows.length})
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {workflows.map((wf) => (
                    <div
                      key={wf.id}
                      className="p-4 rounded-xl border border-border-subtle bg-bg-card/70 flex flex-col justify-between"
                    >
                      <div>
                        <div className="flex items-start justify-between">
                          <h4 className="text-xs font-semibold text-text-primary">{wf.name}</h4>
                          <span className="fusion-badge fusion-badge-cyan">
                            Macro
                          </span>
                        </div>
                        {wf.description && <p className="text-[11px] text-text-muted mt-1">{wf.description}</p>}
                      </div>

                      <div className="pt-3 mt-3 border-t border-border-subtle/40 flex items-center justify-between">
                        <span className="text-[10px] text-text-muted font-mono">
                          ID: {wf.id.slice(0, 12)}...
                        </span>
                        <button
                          onClick={() => handleReplayWorkflow(wf)}
                          disabled={replayingWfId === wf.id}
                          className="fusion-btn-secondary text-xs px-3 py-1 disabled:opacity-50"
                        >
                          {replayingWfId === wf.id ? "Replaying..." : "▶ Replay Workflow"}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 6: EXECUTION HISTORY */}
          {activeTab === "history" && (
            <div className="space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                Agent Command Execution Trail ({taskExecutions.length})
              </div>
              <div className="space-y-2">
                {taskExecutions.length === 0 ? (
                  <div className="text-center py-12 text-text-muted text-xs">
                    No task execution history available. Dispatch a command via Command Transceiver to see live step traces.
                  </div>
                ) : (
                  taskExecutions.map((task) => (
                    <div
                      key={task.id}
                      className="p-3.5 rounded-xl border border-border-subtle bg-bg-card/70 flex items-center justify-between"
                    >
                      <div>
                        <div className="text-xs font-medium text-text-primary font-mono">{task.command}</div>
                        <div className="text-[10px] text-text-muted mt-0.5">
                          ID: {task.id} • Created: {new Date(task.created_at).toLocaleString()}
                        </div>
                      </div>
                      <span
                        className={`fusion-badge ${
                          task.status === "completed"
                            ? "fusion-badge-emerald"
                            : task.status === "failed"
                            ? "fusion-badge-danger"
                            : "fusion-badge-cyan"
                        }`}
                      >
                        {task.status}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
