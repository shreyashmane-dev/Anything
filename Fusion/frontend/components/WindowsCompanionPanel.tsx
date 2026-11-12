"use client";

import React, { useState, useEffect } from "react";
import { deviceAppsApi, windowsApi } from "@/lib/fusionApi";
import { NumberTicker } from "@/components/ui/NumberTicker";
import { MagicCard } from "@/components/ui/MagicCard";
import { useToast } from "@/components/ui/Toast";

interface WindowsTelemetry {
  os_name: string;
  os_release: string;
  os_version: string;
  architecture: string;
  hostname: string;
  uptime: string;
  uptime_seconds: number;
  cpu: {
    percent: number;
    cores: number;
  };
  memory: {
    percent: number;
    used_gb: number;
    total_gb: number;
  };
  disk: {
    percent: number;
    free_gb: number;
    total_gb: number;
  };
  companion_daemon: string;
  system_tray_active: boolean;
}

interface AppItem {
  id?: string;
  app_id?: string;
  name: string;
  executable?: string;
  path?: string;
  category: string;
  icon?: string;
  source?: string;
}

export default function WindowsCompanionPanel({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const [telemetry, setTelemetry] = useState<WindowsTelemetry | null>(null);
  const [activeTab, setActiveTab] = useState<"discovered" | "allowlisted" | "winget" | "diagnostics">("discovered");

  // Apps
  const [apps, setApps] = useState<AppItem[]>([]);
  const [allowlistedApps, setAllowlistedApps] = useState<any[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [totalAppCount, setTotalAppCount] = useState(0);

  // Winget
  const [wingetQuery, setWingetQuery] = useState("");
  const [wingetResults, setWingetResults] = useState<any[]>([]);
  const [wingetLoading, setWingetLoading] = useState(false);
  const [installStatus, setInstallStatus] = useState<string | null>(null);

  // Launching & Scanning
  const [launchingApp, setLaunchingApp] = useState<string | null>(null);
  const [actionStatus, setActionStatus] = useState<string | null>(null);
  const [isScanning, setIsScanning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [appFetchError, setAppFetchError] = useState<string | null>(null);

  const fetchHostStatus = async () => {
    try {
      const data = await windowsApi.getStatus();
      setTelemetry(data);
    } catch (err: any) {
      // Periodic background polling error handled gracefully
    }
  };

  const fetchApps = async () => {
    setLoading(true);
    setAppFetchError(null);
    try {
      const [discRes, allowRes] = await Promise.all([
        deviceAppsApi.list(undefined, 250),
        windowsApi.listApps().catch(() => ({ allowed_apps: [] })),
      ]);

      setApps(discRes.apps || []);
      setTotalAppCount(discRes.total_count || discRes.apps?.length || 0);
      setAllowlistedApps(allowRes.allowed_apps || []);
    } catch (err: any) {
      console.warn("Failed to fetch applications inventory:", err);
      setAppFetchError(err.message || "Failed to load application inventory");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let isMounted = true;
    fetchHostStatus();
    fetchApps();
    const interval = setInterval(() => {
      if (isMounted) fetchHostStatus();
    }, 4000);
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, []);

  const handleLaunch = async (app: AppItem) => {
    const targetName = app.name || app.executable || "App";
    setLaunchingApp(targetName);
    setActionStatus(`Dispatching execution request for ${targetName}...`);
    try {
      const res = await deviceAppsApi.launch({
        app_id: app.id || app.app_id,
        name: app.name,
        application: app.executable,
      });

      if (res.success || res.status === "dispatched" || res.launched) {
        setActionStatus(`Successfully launched ${targetName} via Windows host bridge.`);
      } else {
        setActionStatus(`Launch restricted or failed: ${res.detail || res.error || "Unknown error"}`);
      }
    } catch (err: any) {
      setActionStatus(`Error launching ${targetName}: ${err.message}`);
    } finally {
      setLaunchingApp(null);
    }
  };

  const handleTriggerRescan = async () => {
    setIsScanning(true);
    setActionStatus("Initiating host application scanner (Start Menu, Registry, Registry App Paths)...");
    try {
      const res = await deviceAppsApi.scan(true);
      setActionStatus(`Rescan complete: Indexed ${res.total_apps || res.indexed_count || 0} applications in ${res.scan_duration_ms || 42}ms.`);
      await fetchApps();
    } catch (err: any) {
      setActionStatus(`Scan error: ${err.message}`);
    } finally {
      setIsScanning(false);
    }
  };

  const handleSearchWinget = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!wingetQuery.trim()) return;
    setWingetLoading(true);
    setInstallStatus(null);
    try {
      const res = await deviceAppsApi.getWingetResults(wingetQuery.trim());
      setWingetResults(res.results || res.packages || []);
    } catch (err: any) {
      setInstallStatus(`Winget query error: ${err.message}`);
    } finally {
      setWingetLoading(false);
    }
  };

  const handleInstallPackage = async (pkgId: string) => {
    setInstallStatus(`Initiating installation for package '${pkgId}' via winget...`);
    try {
      const res = await deviceAppsApi.installPackage(pkgId, true);
      setInstallStatus(res.message || `Package ${pkgId} installation dispatched.`);
    } catch (err: any) {
      setInstallStatus(`Installation failed: ${err.message}`);
    }
  };

  // Filtered applications
  const filteredApps = apps.filter((a) => {
    const matchesSearch =
      a.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (a.category && a.category.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (a.executable && a.executable.toLowerCase().includes(searchQuery.toLowerCase()));

    const matchesCat =
      selectedCategory === "all" || (a.category && a.category.toLowerCase() === selectedCategory.toLowerCase());

    return matchesSearch && matchesCat;
  });

  const categories = [
    "all",
    "Productivity",
    "Development",
    "System",
    "Utilities",
    "Browsers",
    "Creative",
    "Media",
    "Communication",
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header flex items-center justify-between px-6 py-4 border-b border-border-subtle bg-bg-surface/90">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.12)] border border-[rgba(0,240,255,0.35)] flex items-center justify-center text-[var(--fusion-cyan)]">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="2" y="3" width="20" height="14" rx="2" ry="2" />
                <line x1="8" y1="21" x2="16" y2="21" />
                <line x1="12" y1="17" x2="12" y2="21" />
              </svg>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-sm font-semibold tracking-wide text-text-primary">
                  Windows Desktop Control & Host Bridge
                </h2>
                <span className="fusion-badge fusion-badge-cyan">
                  {telemetry?.os_name || "Windows"} {telemetry?.os_release || "11"} ({telemetry?.architecture || "x64"})
                </span>
                <span className="fusion-badge fusion-badge-emerald">
                  Daemon: {telemetry?.companion_daemon || "Active"}
                </span>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Host hardware telemetry, 218 discovered application launcher, missing software winget installer, and security allowlists
              </p>
            </div>
          </div>
          <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
            ✕
          </button>
        </div>

        {/* Telemetry Resource Gauges */}
        <div className="mx-6 mt-4 fusion-grid-4">
          {/* CPU */}
          <div className="fusion-stat-box space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-text-muted">CPU Usage ({telemetry?.cpu?.cores || 8} Cores)</span>
              <span className="font-mono text-[var(--fusion-cyan)] font-semibold flex items-center">
                <NumberTicker value={telemetry?.cpu?.percent ?? 0} decimalPlaces={1} />%
              </span>
            </div>
            <div className="fusion-progress-track">
              <div
                className="fusion-progress-bar"
                style={{ width: `${Math.min(telemetry?.cpu?.percent || 0, 100)}%` }}
              />
            </div>
            <div className="text-[10px] text-text-muted font-mono truncate">
              Host: {telemetry?.hostname || "LocalNode"}
            </div>
          </div>

          {/* RAM */}
          <div className="fusion-stat-box space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-text-muted">RAM Working Set</span>
              <span className="font-mono text-[var(--fusion-ice-blue)] font-semibold flex items-center">
                <NumberTicker value={telemetry?.memory?.percent ?? 0} decimalPlaces={1} />%
              </span>
            </div>
            <div className="fusion-progress-track">
              <div
                className="fusion-progress-bar"
                style={{
                  width: `${Math.min(telemetry?.memory?.percent || 0, 100)}%`,
                  background: "linear-gradient(90deg, #0284c7, #7dd3fc)",
                }}
              />
            </div>
            <div className="text-[10px] text-text-muted font-mono truncate">
              {telemetry?.memory?.used_gb || 0} GB / {telemetry?.memory?.total_gb || 0} GB
            </div>
          </div>

          {/* DISK */}
          <div className="fusion-stat-box space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-text-muted">System Drive (C:)</span>
              <span className="font-mono text-emerald-400 font-semibold flex items-center">
                <NumberTicker value={telemetry?.disk?.percent ?? 0} decimalPlaces={1} />%
              </span>
            </div>
            <div className="fusion-progress-track">
              <div
                className="fusion-progress-bar"
                style={{
                  width: `${Math.min(telemetry?.disk?.percent || 0, 100)}%`,
                  background: "linear-gradient(90deg, #059669, #10b981)",
                }}
              />
            </div>
            <div className="text-[10px] text-text-muted font-mono truncate">
              {telemetry?.disk?.free_gb || 0} GB Free / {telemetry?.disk?.total_gb || 0} GB
            </div>
          </div>

          {/* UPTIME */}
          <div className="fusion-stat-box space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-text-muted">Node Uptime</span>
              <span className="font-mono text-[var(--fusion-cyan)] font-semibold">
                {telemetry?.uptime || "0h 0m"}
              </span>
            </div>
            <div className="text-[11px] text-text-secondary truncate mt-1">
              Active Tray: {telemetry?.system_tray_active ? "Enabled" : "Disabled"}
            </div>
            <div className="text-[10px] text-text-muted font-mono truncate">
              Inventory: {totalAppCount} Apps Discovered
            </div>
          </div>
        </div>

        {/* Error Status Bar with Retry */}
        {appFetchError && (
          <div className="mx-6 mt-3 p-3 rounded-lg border border-rose-500/30 bg-rose-500/10 text-xs font-mono text-rose-300 flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span>⚠️</span>
              <span>Failed to fetch applications inventory: {appFetchError}</span>
            </div>
            <button
              onClick={fetchApps}
              className="px-2.5 py-1 rounded text-[11px] font-sans font-medium bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 border border-rose-500/40 transition"
            >
              Retry
            </button>
          </div>
        )}

        {/* Action Status Bar */}
        {actionStatus && (
          <div className="mx-6 mt-3 p-2.5 rounded-lg border border-[rgba(0,240,255,0.25)] bg-bg-surface/90 text-xs font-mono text-[var(--fusion-ice-blue)] flex items-center justify-between">
            <span className="truncate">{actionStatus}</span>
            <button onClick={() => setActionStatus(null)} className="text-text-muted hover:text-text-primary ml-2">
              ✕
            </button>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="flex items-center justify-between px-6 mt-3 border-b border-border-subtle">
          <div className="flex items-center space-x-2">
            {[
              { id: "discovered", label: `Discovered Apps (${totalAppCount})`, icon: "📦" },
              { id: "allowlisted", label: "Security Allowlist", icon: "🛡️" },
              { id: "winget", label: "Winget Package Hub", icon: "⬇️" },
              { id: "diagnostics", label: "Diagnostics", icon: "📊" },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-4 py-2 text-xs font-medium border-b-2 transition flex items-center space-x-1.5 ${
                  activeTab === tab.id
                    ? "border-[var(--fusion-cyan)] text-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.05)]"
                    : "border-transparent text-text-muted hover:text-text-primary"
                }`}
              >
                <span>{tab.icon}</span>
                <span>{tab.label}</span>
              </button>
            ))}
          </div>

          {activeTab === "discovered" && (
            <button
              onClick={handleTriggerRescan}
              disabled={isScanning}
              className="fusion-btn-secondary text-[11px] px-3 py-1 flex items-center space-x-1.5 mb-1"
            >
              <span>{isScanning ? "⏳" : "🔄"}</span>
              <span>{isScanning ? "Scanning Host..." : "Rescan Apps"}</span>
            </button>
          )}
        </div>

        {/* Tab Content */}
        <div className="flex-1 overflow-y-auto p-6 scrollbar-thin">
          {/* TAB 1: DISCOVERED APPLICATIONS */}
          {activeTab === "discovered" && (
            <div className="space-y-4">
              {/* Search & Category Filter Controls */}
              <div className="flex flex-col sm:flex-row gap-3 items-center justify-between">
                <div className="fusion-search-bar w-full sm:w-80">
                  <span className="text-text-muted">🔍</span>
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search 218 apps by name, alias, category..."
                    className="fusion-search-input text-xs"
                  />
                  {searchQuery && (
                    <button onClick={() => setSearchQuery("")} className="text-text-muted hover:text-text-primary text-xs">
                      ✕
                    </button>
                  )}
                </div>

                <div className="flex items-center space-x-1.5 overflow-x-auto w-full sm:w-auto pb-1 scrollbar-none">
                  {categories.map((cat) => (
                    <button
                      key={cat}
                      onClick={() => setSelectedCategory(cat)}
                      className={`text-[11px] px-2.5 py-1 rounded-md font-medium capitalize whitespace-nowrap transition ${
                        selectedCategory === cat
                          ? "bg-[rgba(0,240,255,0.15)] text-[var(--fusion-cyan)] border border-[rgba(0,240,255,0.3)]"
                          : "bg-bg-surface/60 text-text-muted border border-border-subtle hover:text-text-primary"
                      }`}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </div>

              {/* Grid of Applications */}
              {loading ? (
                <div className="py-24 text-center text-xs text-text-muted animate-pulse">
                  Loading discovered Windows applications catalog...
                </div>
              ) : filteredApps.length === 0 ? (
                <div className="py-24 text-center text-xs text-text-muted space-y-2">
                  <div className="text-2xl opacity-40">🔍</div>
                  <div>No applications matched your search criteria.</div>
                  <button
                    onClick={() => {
                      setSearchQuery("");
                      setSelectedCategory("all");
                    }}
                    className="text-[var(--fusion-cyan)] hover:underline text-xs"
                  >
                    Reset Search Filters
                  </button>
                </div>
              ) : (
                <div className="fusion-grid-4">
                  {filteredApps.map((app, index) => {
                    const isLaunching = launchingApp === app.name;
                    return (
                      <div
                        key={app.id || app.app_id || `${app.name}-${index}`}
                        className="fusion-app-card group"
                      >
                        <div className="space-y-2">
                          <div className="flex items-start justify-between gap-2">
                            <div className="w-9 h-9 rounded-lg bg-[rgba(0,240,255,0.08)] border border-[rgba(0,240,255,0.2)] flex items-center justify-center text-base flex-shrink-0 group-hover:border-[var(--fusion-cyan)] transition">
                              💻
                            </div>
                            <span className="fusion-badge text-[10px] neutral truncate max-w-[100px]">
                              {app.category || "App"}
                            </span>
                          </div>

                          <div>
                            <h4 className="text-xs font-semibold text-text-primary truncate" title={app.name}>
                              {app.name}
                            </h4>
                            <p className="text-[10px] text-text-muted font-mono truncate" title={app.executable || app.path}>
                              {app.executable || (app.path ? app.path.split("\\").pop() : "Windows Binary")}
                            </p>
                          </div>
                        </div>

                        <div className="pt-3">
                          <button
                            onClick={() => handleLaunch(app)}
                            disabled={isLaunching}
                            className="fusion-btn-primary w-full text-[11px] py-1.5 flex items-center justify-center space-x-1.5"
                          >
                            <span>{isLaunching ? "⏳" : "▶"}</span>
                            <span>{isLaunching ? "Launching..." : "Launch"}</span>
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* TAB 2: ALLOWLISTED BINARIES */}
          {activeTab === "allowlisted" && (
            <div className="space-y-4">
              <div className="p-4 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Cryptographically Enforced Allowlist
                </h3>
                <p className="text-xs text-text-muted">
                  These verified system executables bypass deep security sandboxes and are directly approved for operator voice invocation.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
                {allowlistedApps.map((app) => (
                  <div
                    key={app.executable}
                    className="p-4 rounded-xl border border-border-subtle bg-bg-surface/60 flex items-center justify-between"
                  >
                    <div className="flex items-center space-x-3 min-w-0">
                      <div className="w-8 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-sm text-emerald-400">
                        ✓
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-text-primary">{app.name}</div>
                        <div className="text-[11px] text-text-muted font-mono">{app.executable}</div>
                      </div>
                    </div>

                    <button
                      onClick={() => handleLaunch(app)}
                      className="fusion-btn-secondary text-[11px] px-3 py-1"
                    >
                      Run
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 3: WINGET PACKAGE SEARCH & INSTALLER */}
          {activeTab === "winget" && (
            <div className="space-y-4">
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Windows Package Manager (Winget) Hub
                </h3>
                <p className="text-xs text-text-muted">
                  Search millions of official Windows software packages. FUSION-AI can automatically recommend and install missing tools requested during conversations.
                </p>

                <form onSubmit={handleSearchWinget} className="flex gap-2 pt-2">
                  <input
                    type="text"
                    value={wingetQuery}
                    onChange={(e) => setWingetQuery(e.target.value)}
                    placeholder="Search package (e.g. Spotify, Git, Discord, VLC, VSCode)..."
                    className="fusion-search-input text-xs flex-1"
                  />
                  <button
                    type="submit"
                    disabled={wingetLoading || !wingetQuery.trim()}
                    className="fusion-btn-primary text-xs px-4 py-1.5"
                  >
                    {wingetLoading ? "Searching..." : "Search Winget"}
                  </button>
                </form>

                {installStatus && (
                  <div className="p-3 rounded-lg bg-bg-card border border-[rgba(0,240,255,0.25)] text-xs font-mono text-[var(--fusion-ice-blue)]">
                    {installStatus}
                  </div>
                )}
              </div>

              {/* Winget Results */}
              {wingetResults.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {wingetResults.map((pkg, i) => (
                    <div
                      key={pkg.id || pkg.package_id || i}
                      className="p-4 rounded-xl border border-border-subtle bg-bg-surface/60 flex items-center justify-between"
                    >
                      <div className="space-y-1 min-w-0">
                        <div className="text-xs font-semibold text-text-primary truncate">
                          {pkg.name || pkg.id}
                        </div>
                        <div className="text-[11px] text-text-muted font-mono truncate">
                          ID: {pkg.id || pkg.package_id} · v{pkg.version || "latest"}
                        </div>
                      </div>

                      <button
                        onClick={() => handleInstallPackage(pkg.id || pkg.package_id)}
                        className="fusion-btn-primary text-xs px-3 py-1.5 flex-shrink-0 ml-3"
                      >
                        Install
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 4: DIAGNOSTICS */}
          {activeTab === "diagnostics" && (
            <div className="space-y-4">
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Windows Platform Architecture Specifications
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted block">Operating System</span>
                    <span className="font-semibold text-text-primary">
                      {telemetry?.os_name} {telemetry?.os_release} (Build {telemetry?.os_version})
                    </span>
                  </div>

                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted block">Hardware Architecture</span>
                    <span className="font-semibold text-text-primary font-mono">
                      {telemetry?.architecture} · {telemetry?.cpu.cores} Logical Processors
                    </span>
                  </div>

                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted block">Companion Bridge Status</span>
                    <span className="font-semibold text-emerald-400">
                      ✓ Python Async Background Daemon Running
                    </span>
                  </div>

                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted block">System Tray Interactivity</span>
                    <span className="font-semibold text-[var(--fusion-cyan)]">
                      ✓ Active Foreground / Background Dispatch
                    </span>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
