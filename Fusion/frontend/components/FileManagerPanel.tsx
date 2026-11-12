"use client";

import React, { useState, useEffect } from "react";
import { API_BASE } from "@/lib/fusionApi";

interface FileEntry {
  name: string;
  is_dir: boolean;
  size: number;
  modified: string;
  extension: string;
}

export default function FileManagerPanel({ onClose }: { onClose: () => void }) {
  const [currentPath, setCurrentPath] = useState("");
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [newFolderName, setNewFolderName] = useState("");
  const [isCreatingFolder, setIsCreatingFolder] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<FileEntry | null>(null);
  const [previewContent, setPreviewContent] = useState<string | null>(null);
  const [confirmDeleteName, setConfirmDeleteName] = useState<string | null>(null);

  const fetchFiles = async (subPath = "") => {
    setLoading(true);
    try {
      const url = subPath
        ? `${API_BASE}/api/files/list?subpath=${encodeURIComponent(subPath)}`
        : `${API_BASE}/api/files/list`;
      const res = await fetch(url, { credentials: "include" });
      if (res.ok) {
        const data = await res.json();
        const list = data.files || [];
        setFiles(list);
        setCurrentPath(data.current_path || subPath);
        if (list.length > 0 && !selectedFile) {
          handleSelectFile(list[0]);
        }
      }
    } catch (err: any) {
      console.warn("Error fetching files:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchFiles();
  }, []);

  const handleSelectFile = async (file: FileEntry) => {
    setSelectedFile(file);
    if (!file.is_dir) {
      const target = currentPath ? `${currentPath}/${file.name}` : file.name;
      try {
        const res = await fetch(`${API_BASE}/api/files/preview?path=${encodeURIComponent(target)}`, { credentials: "include" });
        if (res.ok) {
          const data = await res.json();
          setPreviewContent(data.content || "");
        } else {
          setPreviewContent("Binary or non-text content not previewable in text mode.");
        }
      } catch {
        setPreviewContent("Error reading file stream.");
      }
    } else {
      setPreviewContent(null);
    }
  };

  const handleCreateFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFolderName.trim()) return;

    try {
      const res = await fetch(`${API_BASE}/api/files/mkdir`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ path: currentPath ? `${currentPath}/${newFolderName.trim()}` : newFolderName.trim() }),
      });
      if (res.ok) {
        setStatusMsg(`Directory created: ${newFolderName}`);
        setNewFolderName("");
        setIsCreatingFolder(false);
        fetchFiles(currentPath);
      }
    } catch (err: any) {
      setStatusMsg(`Folder creation error: ${err.message}`);
    }
    setTimeout(() => setStatusMsg(null), 3500);
  };

  const handleDelete = async (fileName: string) => {
    const target = currentPath ? `${currentPath}/${fileName}` : fileName;
    try {
      const res = await fetch(`${API_BASE}/api/files/delete?path=${encodeURIComponent(target)}`, {
        method: "DELETE",
        credentials: "include",
      });
      if (res.ok) {
        setStatusMsg(`Deleted: ${fileName}`);
        setConfirmDeleteName(null);
        setSelectedFile(null);
        setPreviewContent(null);
        fetchFiles(currentPath);
      }
    } catch (err: any) {
      setStatusMsg(`Delete error: ${err.message}`);
    }
    setTimeout(() => setStatusMsg(null), 3500);
  };

  const navigateUp = () => {
    if (!currentPath) return;
    const parts = currentPath.split("/").filter(Boolean);
    parts.pop();
    const parentPath = parts.join("/");
    setCurrentPath(parentPath);
    fetchFiles(parentPath);
  };

  const filtered = files.filter((f) =>
    f.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const formatBytes = (bytes: number) => {
    if (!bytes || bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i];
  };

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 960, height: "86vh" }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#65BFFF" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" />
              </svg>
              <span>File Intelligence & Local Storage Manager</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Inspect user storage, verified cognitive cache files, local logs, and automated workflow scripts
            </p>
          </div>
          <div className="fusion-workspace-actions">
            <button onClick={() => setIsCreatingFolder(!isCreatingFolder)} className="fusion-btn-primary" style={{ fontSize: 11 }}>
              + New Folder
            </button>
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {statusMsg && (
          <div style={{ marginBottom: 12, padding: "8px 12px", borderRadius: 8, background: "rgba(0, 217, 255, 0.12)", border: "1px solid rgba(0, 217, 255, 0.3)", color: "#00D9FF", fontSize: 12 }}>
            {statusMsg}
          </div>
        )}

        {/* Breadcrumb & Navigation Bar */}
        <div style={{ display: "flex", gap: 10, alignItems: "center", marginBottom: 14 }}>
          <button
            onClick={navigateUp}
            disabled={!currentPath}
            className="fusion-btn-secondary"
            style={{ padding: "6px 10px" }}
            title="Navigate to parent directory"
          >
            ← Up
          </button>

          <div style={{ flex: 1, padding: "6px 12px", borderRadius: 8, background: "rgba(255, 255, 255, 0.03)", border: "1px solid var(--border-subtle)", fontSize: 12, fontFamily: "monospace", color: "#F4F7FC" }}>
            root / {currentPath || "data"}
          </div>

          <div className="fusion-search-bar" style={{ width: 220, padding: "4px 8px" }}>
            <input
              type="text"
              placeholder="Filter files..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="fusion-search-input"
            />
          </div>
        </div>

        {/* Inline Create Folder Form */}
        {isCreatingFolder && (
          <form onSubmit={handleCreateFolder} style={{ display: "flex", gap: 8, marginBottom: 14, padding: 10, borderRadius: 8, background: "rgba(7, 17, 31, 0.8)", border: "1px solid var(--border-subtle)" }}>
            <input
              type="text"
              placeholder="Directory Name..."
              value={newFolderName}
              onChange={(e) => setNewFolderName(e.target.value)}
              className="fusion-search-bar fusion-search-input"
              style={{ flex: 1, padding: "6px 10px", borderRadius: 6 }}
              required
            />
            <button type="submit" className="fusion-btn-primary">
              Create
            </button>
            <button type="button" onClick={() => setIsCreatingFolder(false)} className="fusion-btn-secondary">
              Cancel
            </button>
          </form>
        )}

        {/* Dual-Pane File Workspace */}
        <div className="fusion-split-view">
          {/* Master File Table */}
          <div className="fusion-split-master" style={{ paddingRight: 0 }}>
            <div className="fusion-table-container">
              <table className="fusion-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Size</th>
                    <th>Type</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.length === 0 ? (
                    <tr>
                      <td colSpan={3} style={{ textAlign: "center", color: "var(--text-muted)", padding: 24 }}>
                        Empty Directory
                      </td>
                    </tr>
                  ) : (
                    filtered.map((f) => {
                      const isSelected = selectedFile?.name === f.name;
                      return (
                        <tr
                          key={f.name}
                          onClick={() => {
                            if (f.is_dir) {
                              const nextPath = currentPath ? `${currentPath}/${f.name}` : f.name;
                              setCurrentPath(nextPath);
                              fetchFiles(nextPath);
                            } else {
                              handleSelectFile(f);
                            }
                          }}
                          style={{
                            cursor: "pointer",
                            background: isSelected ? "rgba(0, 217, 255, 0.12)" : undefined,
                          }}
                        >
                          <td style={{ fontWeight: 500, display: "flex", alignItems: "center", gap: 6 }}>
                            <span>{f.is_dir ? "📁" : "📄"}</span>
                            <span>{f.name}</span>
                          </td>
                          <td style={{ color: "var(--text-muted)", fontSize: 11, fontFamily: "monospace" }}>
                            {f.is_dir ? "—" : formatBytes(f.size)}
                          </td>
                          <td>
                            <span className={`fusion-badge ${f.is_dir ? "cyan" : "neutral"}`} style={{ fontSize: 9.5 }}>
                              {f.is_dir ? "DIR" : f.extension.toUpperCase() || "FILE"}
                            </span>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Right Preview Detail */}
          <div className="fusion-split-detail">
            {selectedFile ? (
              <div style={{ display: "flex", flexDirection: "column", height: "100%", gap: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--border-subtle)", paddingBottom: 10 }}>
                  <div>
                    <h3 style={{ fontSize: 15, fontWeight: 700, color: "#F4F7FC" }}>{selectedFile.name}</h3>
                    <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
                      {formatBytes(selectedFile.size)} • Modified {new Date(selectedFile.modified || Date.now()).toLocaleDateString()}
                    </div>
                  </div>

                  {confirmDeleteName === selectedFile.name ? (
                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      <span style={{ fontSize: 11, color: "#f43f5e" }}>Delete?</span>
                      <button
                        onClick={() => handleDelete(selectedFile.name)}
                        className="fusion-btn-danger"
                        style={{ padding: "3px 8px", fontSize: 11 }}
                      >
                        Yes
                      </button>
                      <button
                        onClick={() => setConfirmDeleteName(null)}
                        className="fusion-btn-secondary"
                        style={{ padding: "3px 8px", fontSize: 11 }}
                      >
                        No
                      </button>
                    </div>
                  ) : (
                    <button
                      onClick={() => setConfirmDeleteName(selectedFile.name)}
                      className="fusion-btn-danger"
                      style={{ padding: "4px 10px", fontSize: 11 }}
                    >
                      Delete
                    </button>
                  )}
                </div>

                {/* Text Content Preview Area */}
                <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
                  <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
                    FILE STREAM PREVIEW
                  </div>
                  <div style={{ flex: 1, padding: 12, borderRadius: 8, background: "#020408", border: "1px solid var(--border-subtle)", overflow: "auto", fontFamily: "monospace", fontSize: 12, color: "#929EAE", whiteSpace: "pre-wrap" }}>
                    {selectedFile.is_dir ? (
                      <span style={{ color: "var(--text-muted)" }}>Directory container selected. Click row to open.</span>
                    ) : (
                      previewContent || <span style={{ color: "var(--text-muted)" }}>Reading file content...</span>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">Select a File</div>
                <div className="fusion-empty-desc">Click any file row on the left to inspect its contents and properties.</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
