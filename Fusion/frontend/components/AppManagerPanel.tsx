"use client";

import React, { useState, useEffect, useMemo } from "react";
import { deviceAppsApi } from "@/lib/fusionApi";
import { useToast } from "@/components/ui/Toast";
import { NumberTicker } from "@/components/ui/NumberTicker";
import { MagicCard } from "@/components/ui/MagicCard";

interface DiscoveredApp {
  id: string;
  name: string;
  executable: string;
  launch_method: "exe" | "lnk" | "uwp" | "path" | "registry" | "system";
  publisher: string;
  version: string;
  source: string;
  category: string;
  aliases: string[];
  icon: string;
  is_available: boolean;
}

interface WingetPackage {
  name: string;
  id: string;
  version: string;
  source: string;
}

export default function AppManagerPanel({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const [apps, setApps] = useState<DiscoveredApp[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("All");
  const [loading, setLoading] = useState(true);
  const [isScanning, setIsScanning] = useState(false);
  const [launchingAppId, setLaunchingAppId] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<{ text: string; type: "info" | "success" | "error" } | null>(null);

  // Winget proposal state
  const [wingetSearching, setWingetSearching] = useState(false);
  const [wingetResults, setWingetResults] = useState<WingetPackage[]>([]);
  const [installingPkgId, setInstallingPkgId] = useState<string | null>(null);

  const fetchApps = async () => {
    setLoading(true);
    try {
      const data = await deviceAppsApi.list(undefined, 300);
      setApps(data.apps || []);
    } catch (err: any) {
      console.warn("Failed to load apps inventory:", err);
      setStatusMessage({ text: `Could not reach backend API: ${err.message}`, type: "error" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let isMounted = true;
    fetchApps();
    return () => {
      isMounted = false;
    };
  }, []);

  const handleScan = async () => {
    setIsScanning(true);
    setStatusMessage({ text: "Scanning Windows Start Menu, Registry, and UWP manifests...", type: "info" });
    try {
      const data = await deviceAppsApi.scan(true);
      if (data.status === "completed") {
        setStatusMessage({
          text: `Scan complete: Discovered ${data.apps_count} applications in ${data.duration_seconds || 1.5}s.`,
          type: "success",
        });
        await fetchApps();
      } else {
        setStatusMessage({ text: `Scan result: Discovered ${data.apps_count || 0} applications.`, type: "info" });
        await fetchApps();
      }
    } catch (err: any) {
      setStatusMessage({ text: `Scan failed: ${err.message}`, type: "error" });
    } finally {
      setIsScanning(false);
    }
  };

  const handleLaunch = async (app: DiscoveredApp) => {
    setLaunchingAppId(app.id);
    setStatusMessage({ text: `Launching ${app.name}...`, type: "info" });
    try {
      const data = await deviceAppsApi.launch({ app_id: app.id, name: app.name, application: app.executable });
      if (data.success) {
        const msg = `Successfully launched ${app.name} (${app.launch_method.toUpperCase()}${data.pid ? `, PID: ${data.pid}` : ""}).`;
        setStatusMessage({
          text: msg,
          type: "success",
        });
        toast.success(msg, "Process Dispatched");
      } else {
        const errMsg = data.message || data.detail || `Failed to launch ${app.name}.`;
        setStatusMessage({
          text: errMsg,
          type: "error",
        });
        toast.error(errMsg, "Launch Blocked");
      }
    } catch (err: any) {
      const errMsg = `Error launching ${app.name}: ${err.message}`;
      setStatusMessage({ text: errMsg, type: "error" });
      toast.error(errMsg, "Execution Error");
    } finally {
      setLaunchingAppId(null);
    }
  };

  const handleWingetSearch = async () => {
    if (!searchQuery.trim()) return;
    setWingetSearching(true);
    setWingetResults([]);
    try {
      const data = await deviceAppsApi.getWingetResults(searchQuery.trim());
      if (data.available && data.results) {
        setWingetResults(data.results);
        if (data.results.length === 0) {
          setStatusMessage({ text: `No package matches for '${searchQuery}' in winget.`, type: "info" });
        }
      } else {
        setStatusMessage({ text: "Windows Package Manager query returned no results.", type: "info" });
      }
    } catch (err: any) {
      setStatusMessage({ text: `Winget search failed: ${err.message}`, type: "error" });
    } finally {
      setWingetSearching(false);
    }
  };

  const handleInstallPackage = async (pkg: WingetPackage) => {
    setInstallingPkgId(pkg.id);
    setStatusMessage({ text: `Initiating winget installation for ${pkg.name} (${pkg.id})...`, type: "info" });
    try {
      const data = await deviceAppsApi.installPackage(pkg.id, true);
      if (data.success) {
        setStatusMessage({ text: `Installation dispatched: ${data.message || "Package installing in background."}`, type: "success" });
        await fetchApps();
      } else {
        setStatusMessage({ text: data.message || `Installation command failed.`, type: "error" });
      }
    } catch (err: any) {
      setStatusMessage({ text: `Install failed: ${err.message}`, type: "error" });
    } finally {
      setInstallingPkgId(null);
    }
  };

  const categories = useMemo(() => {
    const set = new Set<string>();
    apps.forEach((a) => {
      if (a.category) set.add(a.category);
    });
    return ["All", ...Array.from(set).sort()];
  }, [apps]);

  const filteredApps = useMemo(() => {
    return apps.filter((app) => {
      const matchesSearch =
        !searchQuery.trim() ||
        app.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        app.executable.toLowerCase().includes(searchQuery.toLowerCase()) ||
        (app.publisher && app.publisher.toLowerCase().includes(searchQuery.toLowerCase())) ||
        (app.aliases && app.aliases.some((al) => al.toLowerCase().includes(searchQuery.toLowerCase())));

      const matchesCategory =
        selectedCategory === "All" || app.category.toLowerCase() === selectedCategory.toLowerCase();

      return matchesSearch && matchesCategory;
    });
  }, [apps, searchQuery, selectedCategory]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header">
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
                  Windows Application Discovery & Launch Intelligence
                </h2>
                <span className="fusion-badge fusion-badge-cyan inline-flex items-center gap-1">
                  <NumberTicker value={apps.length} /> Apps Indexed
                </span>
                <span className="fusion-badge fusion-badge-amber">
                  Windows 10/11 Host
                </span>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Multi-source crawler indexing Start Menu shortcuts, Registry uninstalls, and UWP manifests with verified process launching
              </p>
            </div>
          </div>
          <div className="flex items-center space-x-3">
            <button
              onClick={handleScan}
              disabled={isScanning}
              className="fusion-btn-secondary text-xs"
              title="Rescan Windows Start Menu and Registry"
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                className={isScanning ? "animate-spin" : ""}
              >
                <path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.2" />
              </svg>
              <span>{isScanning ? "Scanning..." : "Rescan Desktop"}</span>
            </button>
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
              ✕
            </button>
          </div>
        </div>

        {/* Filter & Search Bar */}
        <div className="px-6 py-3 border-b border-[rgba(0,240,255,0.18)] bg-[rgba(7,18,36,0.7)] flex flex-wrap items-center justify-between gap-3">
          {/* Search Input with Guaranteed Styling */}
          <div className="relative flex-1 min-w-[280px]">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search apps by name, alias, executable, or publisher..."
              className="fusion-input"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery("")}
                className="absolute right-3 top-2.5 text-xs text-text-muted hover:text-text-primary"
              >
                ✕
              </button>
            )}
          </div>

          {/* Category Tabs */}
          <div className="flex items-center space-x-1 overflow-x-auto py-1">
            {categories.map((cat) => (
              <button
                key={cat}
                onClick={() => setSelectedCategory(cat)}
                className={`fusion-tab-btn ${selectedCategory === cat ? "active" : ""}`}
              >
                {cat}
              </button>
            ))}
          </div>
        </div>

        {/* Status Notification Banner */}
        {statusMessage && (
          <div
            className={`px-6 py-2 text-xs flex items-center justify-between border-b ${
              statusMessage.type === "success"
                ? "bg-emerald-950/40 border-emerald-500/30 text-emerald-400"
                : statusMessage.type === "error"
                ? "bg-rose-950/40 border-rose-500/30 text-rose-400"
                : "bg-cyan-950/40 border-cyan-500/30 text-[var(--fusion-cyan)]"
            }`}
          >
            <span>{statusMessage.text}</span>
            <button onClick={() => setStatusMessage(null)} className="ml-3 hover:opacity-75">
              ✕
            </button>
          </div>
        )}

        {/* Winget Search & Missing App Proposal */}
        {filteredApps.length === 0 && searchQuery && !loading && (
          <div className="p-6 text-center border-b border-[rgba(0,240,255,0.18)] bg-[rgba(11,23,44,0.5)]">
            <div className="w-10 h-10 mx-auto rounded-full bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400 mb-2">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="11" cy="11" r="8" />
                <line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
            </div>
            <h3 className="text-sm font-semibold text-text-primary">
              '{searchQuery}' is not installed locally
            </h3>
            <p className="text-xs text-text-muted max-w-md mx-auto mt-1 mb-4">
              Would you like FUSION-AI to search the Windows Package Manager (winget) repository to propose installation?
            </p>
            <button
              onClick={handleWingetSearch}
              disabled={wingetSearching}
              className="fusion-btn-secondary text-xs"
            >
              {wingetSearching ? "Querying Windows Package Manager..." : `Search winget for '${searchQuery}'`}
            </button>

            {wingetResults.length > 0 && (
              <div className="mt-4 max-w-xl mx-auto text-left bg-[rgba(7,18,36,0.9)] rounded-lg p-3 border border-[rgba(0,240,255,0.2)]">
                <div className="text-xs font-semibold text-text-primary mb-2">
                  Matching Windows Packages Available:
                </div>
                <div className="space-y-2">
                  {wingetResults.map((pkg) => (
                    <div
                      key={pkg.id}
                      className="flex items-center justify-between p-2.5 rounded bg-[rgba(11,23,44,0.8)] border border-[rgba(0,240,255,0.15)]"
                    >
                      <div>
                        <div className="text-xs font-medium text-text-primary">{pkg.name}</div>
                        <div className="text-[10px] text-text-muted">
                          ID: <span className="font-mono text-[var(--fusion-cyan)]">{pkg.id}</span> • v{pkg.version || "Latest"}
                        </div>
                      </div>
                      <button
                        onClick={() => handleInstallPackage(pkg)}
                        disabled={installingPkgId === pkg.id}
                        className="fusion-btn-primary text-xs"
                      >
                        {installingPkgId === pkg.id ? "Installing..." : "Install via Winget"}
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Applications Grid */}
        <div className="flex-1 overflow-y-auto p-6 scrollbar-thin">
          {loading ? (
            <div className="flex flex-col items-center justify-center h-48 space-y-3">
              <div className="w-8 h-8 rounded-full border-2 border-[var(--fusion-cyan)] border-t-transparent animate-spin" />
              <div className="text-xs text-text-muted tracking-wider">
                Reading application discovery manifest...
              </div>
            </div>
          ) : filteredApps.length === 0 && !searchQuery ? (
            <div className="text-center py-12 text-text-muted text-xs">
              No applications discovered in category '{selectedCategory}'. Click "Rescan Desktop" above.
            </div>
          ) : (
            <div className="fusion-grid-3">
              {filteredApps.map((app) => {
                const isLaunching = launchingAppId === app.id;
                const methodBadgeColor =
                  app.launch_method === "uwp"
                    ? "text-purple-400 border-purple-500/40 bg-purple-500/15"
                    : app.launch_method === "lnk"
                    ? "text-sky-400 border-sky-500/40 bg-sky-500/15"
                    : "text-emerald-400 border-emerald-500/40 bg-emerald-500/15";

                return (
                  <MagicCard key={app.id} className="flex flex-col justify-between p-3.5">
                    <div>
                      <div className="flex items-start justify-between gap-2 mb-2">
                        <h4 className="text-xs font-semibold text-text-primary truncate" title={app.name}>
                          {app.name}
                        </h4>
                        <span className={`text-[10px] font-mono px-1.5 py-0.5 rounded border uppercase ${methodBadgeColor}`}>
                          {app.launch_method}
                        </span>
                      </div>
                      <div className="flex items-center space-x-2 text-[10px] text-text-muted mb-2">
                        <span className="text-[var(--fusion-ice-blue)]">{app.category}</span>
                        <span>•</span>
                        <span className="truncate max-w-[120px]">{app.publisher || "Windows"}</span>
                        {app.version && (
                          <>
                            <span>•</span>
                            <span>v{app.version}</span>
                          </>
                        )}
                      </div>
                      <div
                        className="text-[10px] font-mono text-text-muted truncate bg-[rgba(7,18,36,0.6)] px-2 py-1 rounded border border-[rgba(0,240,255,0.12)] mb-3"
                        title={app.executable}
                      >
                        {app.executable || `${app.name}.exe`}
                      </div>
                    </div>

                    <div className="flex items-center justify-between pt-2 border-t border-[rgba(0,240,255,0.12)]">
                      <span className="text-[10px] text-text-muted">
                        Source: <span className="capitalize text-text-secondary">{app.source.replace("_", " ")}</span>
                      </span>
                      <button
                        onClick={() => handleLaunch(app)}
                        disabled={isLaunching}
                        className="fusion-btn-primary text-xs px-3 py-1 active:scale-95 transition-transform"
                        title={`Launch ${app.name}`}
                      >
                        {isLaunching ? (
                          <>
                            <div className="w-3 h-3 rounded-full border border-current border-t-transparent animate-spin" />
                            <span>Launching...</span>
                          </>
                        ) : (
                          <>
                            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                              <polygon points="5 3 19 12 5 21 5 3" />
                            </svg>
                            <span>Launch</span>
                          </>
                        )}
                      </button>
                    </div>
                  </MagicCard>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
