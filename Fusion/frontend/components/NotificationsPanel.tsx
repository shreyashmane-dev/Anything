"use client";

import React, { useState, useEffect } from "react";
import { API_BASE } from "@/lib/fusionApi";

interface NotificationItem {
  id: string;
  type: string;
  title: string;
  message: string;
  is_read?: boolean;
  read?: boolean;
  metadata?: Record<string, any>;
  created_at: string;
}

export default function NotificationsPanel({ onClose }: { onClose: () => void }) {
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [activeCategory, setActiveCategory] = useState<string>("all");
  const [selectedNotification, setSelectedNotification] = useState<NotificationItem | null>(null);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const fetchNotifications = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/notifications`, {
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        const list: NotificationItem[] = (data.notifications || []).map((n: any) => ({
          ...n,
          is_read: n.is_read !== undefined ? n.is_read : n.read,
        }));
        setNotifications(list);
        setUnreadCount(data.unread_count ?? list.filter((n) => !n.is_read).length);
        if (list.length > 0 && !selectedNotification) {
          setSelectedNotification(list[0]);
        }
      }
    } catch (err: any) {
      console.warn("Error fetching notifications:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchNotifications();
  }, []);

  const handleMarkRead = async (id: string) => {
    try {
      await fetch(`${API_BASE}/api/notifications/${id}/read`, {
        method: "POST",
        credentials: "include",
      });
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true, read: true } : n))
      );
      setUnreadCount((c) => Math.max(0, c - 1));
      if (selectedNotification?.id === id) {
        setSelectedNotification({ ...selectedNotification, is_read: true, read: true });
      }
    } catch (err: any) {
      console.warn("Mark read error:", err);
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await fetch(`${API_BASE}/api/notifications/read_all`, {
        method: "POST",
        credentials: "include",
      });
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true, read: true })));
      setUnreadCount(0);
    } catch (err: any) {
      console.warn("Mark all read error:", err);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await fetch(`${API_BASE}/api/notifications/${id}`, {
        method: "DELETE",
        credentials: "include",
      });
      setNotifications((prev) => prev.filter((n) => n.id !== id));
      if (selectedNotification?.id === id) {
        setSelectedNotification(null);
      }
    } catch (err: any) {
      console.warn("Delete error:", err);
    }
  };

  const filtered = notifications.filter((n) => {
    if (activeCategory === "unread") return !n.is_read;
    if (activeCategory === "security") return n.type?.toLowerCase().includes("sec");
    if (activeCategory === "agent") return n.type?.toLowerCase().includes("agent") || n.type?.toLowerCase().includes("task");
    if (activeCategory === "system") return n.type?.toLowerCase().includes("sys");
    return true;
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header flex items-center justify-between px-6 py-4 border-b border-border-subtle bg-bg-surface/90">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-accent-amber/10 border border-accent-amber/30 flex items-center justify-center text-accent-amber">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                <path d="M13.73 21a2 2 0 0 1-3.46 0" />
              </svg>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-sm font-semibold tracking-wide text-text-primary">
                  System Notification & Alert Center
                </h2>
                {unreadCount > 0 && (
                  <span className="fusion-badge fusion-badge-amber">
                    {unreadCount} Unread
                  </span>
                )}
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Audit events, security dispatches, and specialist task completion telemetry
              </p>
            </div>
          </div>
          <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
            ✕
          </button>
        </div>

        {/* Toolbar */}
        <div className="px-6 py-3 border-b border-border-subtle bg-bg-surface/50 flex items-center justify-between">
          {/* Category Filter Tabs */}
          <div className="flex items-center space-x-1">
            {[
              { id: "all", label: "All Alerts" },
              { id: "unread", label: `Unread (${unreadCount})` },
              { id: "security", label: "Security" },
              { id: "agent", label: "Specialists" },
              { id: "system", label: "System" },
            ].map((cat) => (
              <button
                key={cat.id}
                onClick={() => setActiveCategory(cat.id)}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                  activeCategory === cat.id
                    ? "bg-accent-amber/20 text-accent-amber border border-accent-amber/40"
                    : "text-text-muted hover:text-text-primary hover:bg-bg-card"
                }`}
              >
                {cat.label}
              </button>
            ))}
          </div>

          <div className="flex items-center space-x-2">
            {unreadCount > 0 && (
              <button
                onClick={handleMarkAllRead}
                className="text-xs text-text-secondary hover:text-text-primary px-3 py-1 rounded-lg border border-border-subtle hover:bg-bg-card transition"
              >
                Mark all read
              </button>
            )}
            <button
              onClick={fetchNotifications}
              className="text-xs text-text-muted hover:text-text-primary px-2.5 py-1 rounded-lg border border-border-subtle hover:bg-bg-card transition"
            >
              Refresh
            </button>
          </div>
        </div>

        {/* Split View */}
        <div className="flex-1 flex overflow-hidden p-6 gap-6">
          {/* Notifications List */}
          <div className="flex-1 flex flex-col min-w-0 bg-bg-surface/60 border border-border-subtle rounded-xl overflow-hidden">
            <div className="flex-1 overflow-y-auto p-3 space-y-2 scrollbar-thin">
              {loading ? (
                <div className="py-16 text-center text-xs text-text-muted animate-pulse">
                  Querying notifications log...
                </div>
              ) : filtered.length === 0 ? (
                <div className="py-16 text-center text-xs text-text-muted">
                  No notifications found matching category &quot;{activeCategory}&quot;.
                </div>
              ) : (
                filtered.map((n) => {
                  const isUnread = !n.is_read;
                  const isSecurity = n.type?.toLowerCase().includes("sec");
                  const isWarning = n.type?.toLowerCase().includes("warn");

                  return (
                    <div
                      key={n.id}
                      onClick={() => setSelectedNotification(n)}
                      className={`p-3.5 rounded-lg border transition cursor-pointer flex items-start justify-between gap-3 ${
                        selectedNotification?.id === n.id
                          ? "border-accent-amber/50 bg-accent-amber/5"
                          : isUnread
                          ? "border-border-strong bg-bg-card hover:border-accent-amber/40"
                          : "border-border-subtle bg-bg-card/40 opacity-70 hover:opacity-100"
                      }`}
                    >
                      <div className="flex items-start space-x-3 min-w-0">
                        {/* Dot / Indicator */}
                        <div className="mt-1 flex-shrink-0">
                          {isUnread ? (
                            <span className="block w-2 h-2 rounded-full bg-accent-amber animate-pulse" />
                          ) : (
                            <span className="block w-2 h-2 rounded-full bg-text-muted/40" />
                          )}
                        </div>

                        <div className="min-w-0">
                          <div className="flex items-center space-x-2">
                            <span
                              className={`text-xs font-medium truncate ${
                                isUnread ? "text-text-primary font-semibold" : "text-text-secondary"
                              }`}
                            >
                              {n.title}
                            </span>
                            <span
                              className={`text-[10px] px-1.5 py-0.2 rounded font-mono uppercase ${
                                isSecurity
                                  ? "bg-red-500/10 text-red-400 border border-red-500/20"
                                  : isWarning
                                  ? "bg-amber-500/10 text-amber-400 border border-amber-500/20"
                                  : "bg-blue-500/10 text-blue-400 border border-blue-500/20"
                              }`}
                            >
                              {n.type}
                            </span>
                          </div>
                          <div className="text-xs text-text-muted truncate mt-0.5">
                            {n.message}
                          </div>
                          <div className="text-[10px] font-mono text-text-muted/70 mt-1">
                            {new Date(n.created_at).toLocaleString()}
                          </div>
                        </div>
                      </div>

                      {/* Action buttons */}
                      <div className="flex items-center space-x-1.5 flex-shrink-0">
                        {isUnread && (
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleMarkRead(n.id);
                            }}
                            className="text-[10px] px-2 py-0.5 rounded border border-border-subtle hover:bg-bg-surface text-text-muted hover:text-text-primary"
                            title="Mark as read"
                          >
                            Read
                          </button>
                        )}
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDelete(n.id);
                          }}
                          className="text-[11px] text-text-muted hover:text-red-400 p-1"
                          title="Delete notification"
                        >
                          ✕
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Right: Notification Inspector */}
          <div className="w-84 flex flex-col p-4 rounded-xl border border-border-subtle bg-bg-surface/60 flex-shrink-0">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary mb-3">
              Alert Payload Inspector
            </h3>
            {selectedNotification ? (
              <div className="space-y-4 overflow-y-auto pr-1">
                <div>
                  <span className="text-[10px] text-text-muted uppercase">Notification Title</span>
                  <div className="text-xs font-semibold text-text-primary mt-0.5">
                    {selectedNotification.title}
                  </div>
                </div>

                <div>
                  <span className="text-[10px] text-text-muted uppercase">Alert Type & Status</span>
                  <div className="flex items-center space-x-2 mt-1">
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-bg-card border border-border-subtle text-text-secondary uppercase">
                      {selectedNotification.type}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded ${
                        selectedNotification.is_read
                          ? "bg-emerald-500/10 text-emerald-400"
                          : "bg-accent-amber/10 text-accent-amber"
                      }`}
                    >
                      {selectedNotification.is_read ? "READ" : "UNREAD"}
                    </span>
                  </div>
                </div>

                <div>
                  <span className="text-[10px] text-text-muted uppercase">Message Body</span>
                  <div className="text-xs text-text-secondary bg-bg-card p-3 rounded-lg border border-border-subtle mt-0.5 leading-relaxed whitespace-pre-wrap">
                    {selectedNotification.message}
                  </div>
                </div>

                {selectedNotification.metadata &&
                  Object.keys(selectedNotification.metadata).length > 0 && (
                    <div>
                      <span className="text-[10px] text-text-muted uppercase">Payload Metadata</span>
                      <pre className="text-[10px] font-mono text-text-muted bg-bg-card p-2.5 rounded-lg border border-border-subtle mt-0.5 overflow-x-auto">
                        {JSON.stringify(selectedNotification.metadata, null, 2)}
                      </pre>
                    </div>
                  )}

                <div>
                  <span className="text-[10px] text-text-muted uppercase">Timestamp</span>
                  <div className="text-xs font-mono text-text-muted mt-0.5">
                    {new Date(selectedNotification.created_at).toUTCString()}
                  </div>
                </div>

                <div>
                  <span className="text-[10px] text-text-muted uppercase">Record Identifier</span>
                  <div className="text-[11px] font-mono text-text-muted mt-0.5">
                    {selectedNotification.id}
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex-1 flex items-center justify-center text-xs text-text-muted">
                Select an alert to inspect detailed payload
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
