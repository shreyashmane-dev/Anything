"use client";

import React, { useEffect, useState } from "react";
import { storageApi } from "@/lib/fusionApi";

export default function SettingsPanel({ onClose }: { onClose: () => void }) {
  const [currentStorage, setCurrentStorage] = useState<any>(null);
  const [targetDir, setTargetDir] = useState("");
  const [backups, setBackups] = useState<any[]>([]);
  const [backupLabel, setBackupLabel] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isMigrating, setIsMigrating] = useState(false);

  const loadData = async () => {
    try {
      const cur = await storageApi.getCurrent();
      const bks = await storageApi.getBackups();
      setCurrentStorage(cur);
      setBackups(bks.backups || []);
    } catch (err: any) {
      console.error("Failed to load storage config:", err);
      setStatusMessage(`Error loading storage: ${err.message}`);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleMigrate = async () => {
    if (!targetDir.trim()) {
      setStatusMessage("Please enter a valid target directory path.");
      return;
    }
    setIsMigrating(true);
    setStatusMessage("Performing transactional data migration with automatic rollback protection...");
    try {
      const res = await storageApi.migrate(targetDir.trim());
      setStatusMessage(`Migration successful! Moved ${res.files_moved} files to: ${res.new_directory}`);
      setTargetDir("");
      loadData();
    } catch (err: any) {
      setStatusMessage(`Migration failed & safely rolled back: ${err.message}`);
    } finally {
      setIsMigrating(false);
    }
  };

  const handleCreateBackup = async () => {
    setStatusMessage("Creating compressed snapshot backup of central storage...");
    try {
      const res = await storageApi.createBackup(backupLabel.trim() || undefined);
      setStatusMessage(`Backup created successfully: ${res.backup_file} (${Math.round(res.size_bytes / 1024)} KB)`);
      setBackupLabel("");
      loadData();
    } catch (err: any) {
      setStatusMessage(`Backup failed: ${err.message}`);
    }
  };

  const handleRestoreBackup = async (backupFile: string) => {
    if (!confirm(`Are you sure you want to restore from ${backupFile}? Current uncommitted state will be backed up.`)) {
      return;
    }
    setStatusMessage(`Restoring central data repository from ${backupFile}...`);
    try {
      const res = await storageApi.restoreBackup(backupFile);
      setStatusMessage(`Restoration complete! Central data restored to: ${res.restored_to}`);
      loadData();
    } catch (err: any) {
      setStatusMessage(`Restore error: ${err.message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xl animate-fadeInScale">
      <div className="w-full max-w-4xl max-h-[85vh] bg-slate-950/90 backdrop-blur-2xl border border-slate-700/40 rounded-2xl p-6 flex flex-col shadow-2xl overflow-hidden font-sans">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-blue-500" />
              <span>Central Storage & System Settings</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              User-Selected Data Directory · Transactional Safe Migration · Local Backup & Restore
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

        <div className="flex-1 overflow-y-auto space-y-4 pr-1 scrollbar-thin">
          {/* Current Storage Authority Card */}
          <div className="p-4 rounded-xl border border-slate-800 bg-slate-900/50 space-y-2">
            <div className="text-xs text-slate-300 font-semibold uppercase tracking-wider">
              Active Storage Authority (Windows Central Data)
            </div>
            {currentStorage ? (
              <div className="space-y-1.5 text-xs">
                <div className="text-slate-300">
                  Directory: <span className="font-mono font-medium text-blue-400">{currentStorage.storage_directory}</span>
                </div>
                <div className="text-slate-400">
                  SQLite Database: <span className="font-mono text-slate-300">{currentStorage.database_path}</span>
                </div>
                <div className="flex items-center space-x-4 pt-1">
                  <span className="text-emerald-400 flex items-center space-x-1.5 font-medium">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                    <span>Integrity: {currentStorage.integrity_ok ? "Verified / Healthy" : "Check Failed"}</span>
                  </span>
                  <span className="text-slate-400">
                    Free Disk Space: {Math.round((currentStorage.free_space_bytes || 0) / (1024 * 1024 * 1024))} GB
                  </span>
                </div>
              </div>
            ) : (
              <div className="text-xs text-slate-500">Querying storage telemetry...</div>
            )}
          </div>

          {/* User Directory Relocation & Migration */}
          <div className="p-4 rounded-xl border border-slate-800 bg-slate-900/50 space-y-3">
            <div className="text-xs text-slate-300 font-semibold uppercase tracking-wider">
              Relocate User Data Directory (Safe Migration)
            </div>
            <p className="text-xs text-slate-400">
              Change where FUSION-AI stores your personal memory, databases, workflows, and productivity records.
              All files are atomically moved and verified. Automatic rollback is triggered if any error occurs.
            </p>
            <div className="flex space-x-2">
              <input
                type="text"
                value={targetDir}
                onChange={(e) => setTargetDir(e.target.value)}
                placeholder="Enter absolute directory path (e.g. D:\Fusion_Data or C:\Users\YourName\Documents\FusionData)..."
                className="flex-1 bg-slate-950/80 border border-slate-700/50 rounded-xl px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500/60"
              />
              <button
                onClick={handleMigrate}
                disabled={isMigrating || !targetDir.trim()}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium rounded-xl transition disabled:opacity-40"
              >
                {isMigrating ? "Migrating..." : "Migrate Data"}
              </button>
            </div>
          </div>

          {/* Backup & Restore Deck */}
          <div className="p-4 rounded-xl border border-slate-800 bg-slate-900/50 space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-xs text-slate-300 font-semibold uppercase tracking-wider">
                Backup Archives ({backups.length})
              </div>
              <div className="flex items-center space-x-2">
                <input
                  type="text"
                  value={backupLabel}
                  onChange={(e) => setBackupLabel(e.target.value)}
                  placeholder="Optional label..."
                  className="bg-slate-950/80 border border-slate-700/50 rounded-xl px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 w-36 focus:outline-none focus:border-blue-500/60"
                />
                <button
                  onClick={handleCreateBackup}
                  className="px-3.5 py-1.5 bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-400 text-xs font-medium rounded-xl transition"
                >
                  Create Backup
                </button>
              </div>
            </div>

            {backups.length === 0 ? (
              <div className="text-xs text-slate-500 py-4 text-center">
                No backup archives created yet.
              </div>
            ) : (
              <div className="space-y-2">
                {backups.map((bk) => (
                  <div
                    key={bk.name}
                    className="p-3 rounded-xl border border-slate-800 bg-slate-950/40 flex items-center justify-between text-xs"
                  >
                    <div>
                      <div className="text-slate-200 font-medium">{bk.name}</div>
                      <div className="text-slate-500 text-[11px] font-mono mt-0.5">
                        Size: {Math.round(bk.size_bytes / 1024)} KB · Path: {bk.path}
                      </div>
                    </div>
                    <button
                      onClick={() => handleRestoreBackup(bk.path)}
                      className="px-3 py-1 border border-slate-700 text-slate-300 hover:bg-slate-800 rounded-lg transition text-xs"
                    >
                      Restore
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
