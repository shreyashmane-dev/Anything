"use client";

import React, { useState, useEffect } from "react";
import { API_BASE } from "@/lib/fusionApi";

interface ResearchRecord {
  id: string;
  topic: string;
  summary: string;
  findings: string[];
  comparison_table?: any[];
  sources?: string[];
  created_at: string;
}

export default function ResearchPanel({ onClose }: { onClose: () => void }) {
  const [topic, setTopic] = useState("");
  const [compareTopics, setCompareTopics] = useState("");
  const [depth, setDepth] = useState<"standard" | "deep">("deep");
  const [loading, setLoading] = useState(false);
  const [stageIndex, setStageIndex] = useState(0);
  const [activeRecord, setActiveRecord] = useState<ResearchRecord | null>(null);
  const [history, setHistory] = useState<ResearchRecord[]>([]);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const stages = [
    "Formulating research hypothesis",
    "Querying authoritative knowledge bases",
    "Extracting comparative parameters",
    "Synthesizing final intelligence report",
  ];

  const fetchHistory = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/research/history`, { credentials: "include" });
      if (res.ok) {
        const data = await res.json();
        const list = data.history || [];
        setHistory(list);
        if (list.length > 0 && !activeRecord) {
          setActiveRecord(list[0]);
        }
      }
    } catch (err: any) {
      console.warn("Error fetching research history:", err);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  const handleExecuteResearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim() || loading) return;

    setLoading(true);
    setStageIndex(0);

    const stageInterval = setInterval(() => {
      setStageIndex((prev) => (prev < stages.length - 1 ? prev + 1 : prev));
    }, 1200);

    try {
      const compareList = compareTopics
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);

      const res = await fetch(`${API_BASE}/api/research/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          topic: topic.trim(),
          compare_topics: compareList.length > 0 ? compareList : undefined,
          depth,
        }),
      });

      if (res.ok) {
        const record = await res.json();
        setActiveRecord(record);
        fetchHistory();
      }
    } catch (err: any) {
      console.warn("Research query error:", err);
    } finally {
      clearInterval(stageInterval);
      setLoading(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await fetch(`${API_BASE}/api/research/${id}`, { method: "DELETE", credentials: "include" });
      setHistory((prev) => prev.filter((h) => h.id !== id));
      if (activeRecord?.id === id) setActiveRecord(null);
    } catch (err: any) {
      console.warn("Delete research error:", err);
    }
  };

  const handleExport = (rec: ResearchRecord) => {
    const jsonStr = JSON.stringify(rec, null, 2);
    navigator.clipboard.writeText(jsonStr);
    setExportNotice("Research synthesis copied to clipboard.");
    setTimeout(() => setExportNotice(null), 3000);
  };

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 980, height: "88vh" }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#00D9FF" strokeWidth="1.8">
                <circle cx="11" cy="11" r="8" />
                <line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
              <span>Deep Research Agent & Synthesis Matrix</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Multi-angle analytical investigation, multi-source fact verification, and structured cross-entity comparisons
            </p>
          </div>
          <div className="fusion-workspace-actions">
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {exportNotice && (
          <div style={{ marginBottom: 12, padding: "8px 12px", borderRadius: 8, background: "rgba(16, 185, 129, 0.12)", border: "1px solid rgba(16, 185, 129, 0.3)", color: "#10b981", fontSize: 12 }}>
            {exportNotice}
          </div>
        )}

        {/* Research Query Configuration Box */}
        <form onSubmit={handleExecuteResearch} style={{ padding: 14, borderRadius: 12, background: "rgba(7, 17, 31, 0.8)", border: "1px solid var(--border-subtle)", marginBottom: 16 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr 140px auto", gap: 10, alignItems: "center" }}>
            <input
              type="text"
              placeholder="Primary Research Topic (e.g., Quantum Computing Architectures)"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              className="fusion-search-bar fusion-search-input"
              style={{ padding: "8px 12px", borderRadius: 8 }}
              required
            />
            <input
              type="text"
              placeholder="Compare With (optional, comma-separated)"
              value={compareTopics}
              onChange={(e) => setCompareTopics(e.target.value)}
              className="fusion-search-bar fusion-search-input"
              style={{ padding: "8px 12px", borderRadius: 8 }}
            />
            <select
              value={depth}
              onChange={(e) => setDepth(e.target.value as any)}
              style={{ background: "#07111F", border: "1px solid var(--border-subtle)", borderRadius: 8, color: "#F4F7FC", padding: "8px 10px", fontSize: 12 }}
            >
              <option value="standard">Standard Depth</option>
              <option value="deep">Deep Rigor (4 stages)</option>
            </select>
            <button type="submit" disabled={loading || !topic.trim()} className="fusion-btn-primary">
              {loading ? "Researching..." : "Launch Synthesis"}
            </button>
          </div>

          {/* Research Progress Stepper */}
          {loading && (
            <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", gap: 12 }}>
              <span className="sidebar-pulse-dot" />
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: "var(--accent-cyan)" }}>
                  Stage {stageIndex + 1} of {stages.length}: {stages[stageIndex]}
                </div>
                <div style={{ height: 3, width: "100%", background: "rgba(255, 255, 255, 0.1)", borderRadius: 2, marginTop: 6, overflow: "hidden" }}>
                  <div style={{ height: "100%", width: `${((stageIndex + 1) / stages.length) * 100}%`, background: "var(--accent-cyan)", transition: "width 0.4s ease" }} />
                </div>
              </div>
            </div>
          )}
        </form>

        {/* Split View: Left Saved Investigations + Right Findings & Matrix */}
        <div className="fusion-split-view">
          {/* Saved History */}
          <div className="fusion-split-master">
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--text-muted)", letterSpacing: "0.06em", marginBottom: 6 }}>
              RESEARCH DOSSIERS ({history.length})
            </div>
            {history.length === 0 ? (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">No Prior Research</div>
                <div className="fusion-empty-desc">Initiate a topic inquiry above to generate a research dossier.</div>
              </div>
            ) : (
              history.map((h) => {
                const isSelected = activeRecord?.id === h.id;
                return (
                  <div
                    key={h.id}
                    onClick={() => setActiveRecord(h)}
                    style={{
                      padding: "10px 12px",
                      borderRadius: 8,
                      background: isSelected ? "rgba(0, 217, 255, 0.12)" : "rgba(255, 255, 255, 0.02)",
                      border: `1px solid ${isSelected ? "rgba(0, 217, 255, 0.4)" : "transparent"}`,
                      cursor: "pointer",
                      display: "flex",
                      flexDirection: "column",
                      gap: 4,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: 13, fontWeight: 600, color: isSelected ? "#F4F7FC" : "var(--text-secondary)" }}>
                        {h.topic}
                      </span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDelete(h.id);
                        }}
                        style={{ color: "var(--text-muted)", background: "transparent", border: "none" }}
                        title="Delete record"
                      >
                        ✕
                      </button>
                    </div>
                    <div style={{ fontSize: 10, color: "var(--text-muted)" }}>
                      {new Date(h.created_at || Date.now()).toLocaleDateString()}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Dossier Detail: Findings, Citations & Matrix */}
          <div className="fusion-split-detail">
            {activeRecord ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--border-subtle)", paddingBottom: 12 }}>
                  <div>
                    <h3 style={{ fontSize: 17, fontWeight: 700, color: "#F4F7FC" }}>{activeRecord.topic}</h3>
                    <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                      <span className="fusion-badge cyan">SYNTHESIS COMPLETE</span>
                      <span className="fusion-badge neutral">{new Date(activeRecord.created_at || Date.now()).toLocaleDateString()}</span>
                    </div>
                  </div>
                  <button onClick={() => handleExport(activeRecord)} className="fusion-btn-secondary" style={{ fontSize: 11 }}>
                    Copy Report JSON
                  </button>
                </div>

                {/* Executive Summary */}
                <div>
                  <div style={{ fontSize: 11, fontWeight: 700, color: "var(--text-secondary)", marginBottom: 6, textTransform: "uppercase" }}>
                    Executive Intelligence Summary
                  </div>
                  <div style={{ padding: 14, borderRadius: 10, background: "rgba(0, 0, 0, 0.4)", border: "1px solid var(--border-subtle)", fontSize: 13, lineHeight: 1.6, color: "#F4F7FC" }}>
                    {activeRecord.summary}
                  </div>
                </div>

                {/* Key Findings */}
                {activeRecord.findings?.length > 0 && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 700, color: "var(--text-secondary)", marginBottom: 6, textTransform: "uppercase" }}>
                      Key Findings & Evidentiary Pillars
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                      {activeRecord.findings.map((f, i) => (
                        <div key={i} style={{ display: "flex", gap: 10, padding: 10, borderRadius: 8, background: "rgba(255, 255, 255, 0.02)", border: "1px solid rgba(101, 191, 255, 0.08)", fontSize: 12.5, color: "#F4F7FC" }}>
                          <span style={{ color: "var(--accent-cyan)", fontWeight: 700 }}>#{i + 1}</span>
                          <span>{f}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Comparative Matrix Table (if available) */}
                {activeRecord.comparison_table && activeRecord.comparison_table.length > 0 && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 700, color: "var(--text-secondary)", marginBottom: 6, textTransform: "uppercase" }}>
                      Cross-Entity Comparison Matrix
                    </div>
                    <div className="fusion-table-container">
                      <table className="fusion-table">
                        <thead>
                          <tr>
                            <th>Parameter</th>
                            <th>Target Entity</th>
                            <th>Comparison Baseline</th>
                            <th>Advantage</th>
                          </tr>
                        </thead>
                        <tbody>
                          {activeRecord.comparison_table.map((row: any, idx: number) => (
                            <tr key={idx}>
                              <td style={{ fontWeight: 600 }}>{row.parameter || row.metric}</td>
                              <td>{row.target || row.entity_a}</td>
                              <td>{row.comparison || row.entity_b}</td>
                              <td>
                                <span className="fusion-badge success">{row.advantage || "Optimal"}</span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Sources & Citations */}
                {activeRecord.sources && activeRecord.sources.length > 0 && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 700, color: "var(--text-secondary)", marginBottom: 6, textTransform: "uppercase" }}>
                      Authoritative Sources & Citations
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {activeRecord.sources.map((s, idx) => (
                        <span key={idx} className="fusion-badge neutral" style={{ fontSize: 11 }}>
                          📄 {s}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">Select or Launch an Investigation</div>
                <div className="fusion-empty-desc">Formulate a query above to synthesize findings and comparison tables.</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
