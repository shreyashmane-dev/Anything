"use client";

import React, { useEffect, useState } from "react";
import { conversationsApi } from "@/lib/fusionApi";

interface HistoryEntry {
  id: string;
  title: string;
  message_count?: number;
  last_message?: string;
  created_at: string;
  updated_at?: string;
  status?: string;
}

export default function TaskHistoryPanel({ onClose }: { onClose: () => void }) {
  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [selectedEntry, setSelectedEntry] = useState<HistoryEntry | null>(null);
  const [selectedMessages, setSelectedMessages] = useState<any[]>([]);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const data = await conversationsApi.list();
      const list = data.conversations || [];
      setEntries(list);
      if (list.length > 0 && !selectedEntry) {
        inspectEntry(list[0]);
      }
    } catch (err) {
      console.error("Failed to load conversation history:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const inspectEntry = async (entry: HistoryEntry) => {
    setSelectedEntry(entry);
    try {
      const data = await conversationsApi.get(entry.id);
      setSelectedMessages(data.messages || []);
    } catch {
      setSelectedMessages([]);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await conversationsApi.delete(id);
      setEntries((prev) => prev.filter((e) => e.id !== id));
      if (selectedEntry?.id === id) {
        const rem = entries.filter((e) => e.id !== id);
        setSelectedEntry(rem[0] || null);
        setSelectedMessages([]);
      }
      setConfirmDeleteId(null);
      setStatusNotice("Conversation archive purged.");
      setTimeout(() => setStatusNotice(null), 3000);
    } catch {
      setStatusNotice("Failed to purge conversation.");
    }
  };

  const filtered = entries.filter((e) =>
    e.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
    (e.last_message && e.last_message.toLowerCase().includes(searchQuery.toLowerCase()))
  );

  // Group entries by date
  const groupByDate = (items: HistoryEntry[]) => {
    const groups: Record<string, HistoryEntry[]> = {
      Today: [],
      Yesterday: [],
      "Earlier this Week": [],
      Older: [],
    };

    const now = new Date();
    const todayStr = now.toDateString();
    const yesterday = new Date(now.getTime() - 86400000).toDateString();

    items.forEach((item) => {
      const d = new Date(item.created_at || item.updated_at || Date.now());
      const dStr = d.toDateString();
      if (dStr === todayStr) {
        groups.Today.push(item);
      } else if (dStr === yesterday) {
        groups.Yesterday.push(item);
      } else if (now.getTime() - d.getTime() < 7 * 86400000) {
        groups["Earlier this Week"].push(item);
      } else {
        groups.Older.push(item);
      }
    });

    return groups;
  };

  const grouped = groupByDate(filtered);

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 960, height: "86vh" }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#F5A623" strokeWidth="1.8">
                <circle cx="12" cy="12" r="10" />
                <polyline points="12 6 12 12 16 14" />
              </svg>
              <span>Conversation & Execution History</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Searchable archive of multi-turn dialogues, specialist dispatches, and cognitive interactions
            </p>
          </div>
          <div className="fusion-workspace-actions">
            <span className="fusion-badge neutral">
              {entries.length} Total Sessions
            </span>
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {statusNotice && (
          <div style={{ marginBottom: 12, padding: "8px 12px", borderRadius: 8, background: "rgba(16, 185, 129, 0.12)", border: "1px solid rgba(16, 185, 129, 0.3)", color: "#10b981", fontSize: 12 }}>
            {statusNotice}
          </div>
        )}

        {/* Search Bar */}
        <div style={{ marginBottom: 16 }}>
          <div className="fusion-search-bar" style={{ padding: "6px 12px" }}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ color: "var(--text-muted)" }}>
              <circle cx="11" cy="11" r="8" />
              <line x1="21" y1="21" x2="16.65" y2="16.65" />
            </svg>
            <input
              type="text"
              placeholder="Search conversation transcripts, directive keywords, or dates..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="fusion-search-input"
            />
          </div>
        </div>

        {/* Split View: Grouped List on Left, Transcript Preview on Right */}
        <div className="fusion-split-view">
          {/* Master List Grouped by Date */}
          <div className="fusion-split-master">
            {filtered.length === 0 ? (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">No Historical Sessions</div>
                <div className="fusion-empty-desc">No sessions found matching your search. Start a new chat to build history.</div>
              </div>
            ) : (
              Object.entries(grouped).map(([groupName, groupItems]) => {
                if (groupItems.length === 0) return null;
                return (
                  <div key={groupName} style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 10 }}>
                    <div style={{ fontSize: 10, fontWeight: 700, color: "var(--text-muted)", letterSpacing: "0.06em", padding: "0 4px" }}>
                      {groupName.toUpperCase()}
                    </div>
                    {groupItems.map((item) => {
                      const isSelected = selectedEntry?.id === item.id;
                      return (
                        <div
                          key={item.id}
                          onClick={() => inspectEntry(item)}
                          style={{
                            padding: "8px 10px",
                            borderRadius: 8,
                            background: isSelected ? "rgba(245, 166, 35, 0.12)" : "rgba(255, 255, 255, 0.02)",
                            border: `1px solid ${isSelected ? "rgba(245, 166, 35, 0.4)" : "transparent"}`,
                            cursor: "pointer",
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                          }}
                        >
                          <div style={{ flex: 1, minWidth: 0 }}>
                            <div style={{ fontSize: 12.5, fontWeight: isSelected ? 600 : 500, color: isSelected ? "#F4F7FC" : "var(--text-secondary)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                              {item.title}
                            </div>
                            <div style={{ fontSize: 10, color: "var(--text-muted)", marginTop: 2 }}>
                              {new Date(item.created_at || item.updated_at || Date.now()).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                            </div>
                          </div>
                          <span className="fusion-badge neutral" style={{ fontSize: 9.5 }}>
                            {item.message_count || 0} msgs
                          </span>
                        </div>
                      );
                    })}
                  </div>
                );
              })
            )}
          </div>

          {/* Detail: Session Transcript Inspection */}
          <div className="fusion-split-detail">
            {selectedEntry ? (
              <div style={{ display: "flex", flexDirection: "column", height: "100%", gap: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--border-subtle)", paddingBottom: 10 }}>
                  <div>
                    <h3 style={{ fontSize: 15, fontWeight: 700, color: "#F4F7FC" }}>{selectedEntry.title}</h3>
                    <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 3 }}>
                      Session ID: <span style={{ fontFamily: "monospace", color: "var(--text-secondary)" }}>{selectedEntry.id}</span>
                    </div>
                  </div>

                  {confirmDeleteId === selectedEntry.id ? (
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        onClick={() => handleDelete(selectedEntry.id)}
                        className="fusion-btn-danger"
                        style={{ padding: "3px 8px", fontSize: 11 }}
                      >
                        Confirm Purge
                      </button>
                      <button
                        onClick={() => setConfirmDeleteId(null)}
                        className="fusion-btn-secondary"
                        style={{ padding: "3px 8px", fontSize: 11 }}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      onClick={() => setConfirmDeleteId(selectedEntry.id)}
                      className="fusion-btn-danger"
                      style={{ padding: "4px 10px", fontSize: 11 }}
                    >
                      Purge Session
                    </button>
                  )}
                </div>

                {/* Transcript Message Feed */}
                <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
                  {selectedMessages.length === 0 ? (
                    <div className="fusion-empty-state">
                      <div className="fusion-empty-title">Transcript Empty</div>
                      <div className="fusion-empty-desc">No messages recorded in this conversation thread.</div>
                    </div>
                  ) : (
                    selectedMessages.map((m) => (
                      <div
                        key={m.id}
                        style={{
                          padding: "10px 12px",
                          borderRadius: 10,
                          background: m.sender === "user" ? "rgba(245, 166, 35, 0.08)" : "rgba(255, 255, 255, 0.03)",
                          border: "1px solid var(--border-subtle)",
                          fontSize: 12.5,
                          lineHeight: 1.55,
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-muted)", marginBottom: 4 }}>
                          <span style={{ fontWeight: 600, color: m.sender === "user" ? "var(--accent-amber)" : "var(--accent-cyan)" }}>
                            {m.sender === "user" ? "OPERATOR" : "FUSION-AI COMMANDER"}
                          </span>
                          <span>{new Date(m.created_at || Date.now()).toLocaleTimeString()}</span>
                        </div>
                        <div style={{ color: "#F4F7FC", whiteSpace: "pre-wrap" }}>{m.content}</div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            ) : (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">Select a Session</div>
                <div className="fusion-empty-desc">Choose a historical conversation from the left to read its full transcript.</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
