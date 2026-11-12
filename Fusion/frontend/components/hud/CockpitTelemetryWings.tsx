"use client";

import React, { useState, useEffect, useCallback } from "react";
import { windowsApi, deviceAppsApi, productivityApi, automationApi } from "@/lib/fusionApi";
import type { ModalType } from "@/components/hud/TacticalDock";
import { MagicCard } from "@/components/ui/MagicCard";
import { NumberTicker } from "@/components/ui/NumberTicker";
import { DynamicStatusBadge, type AIActivityState } from "@/components/ui/DynamicStatusBadge";
import { BorderBeam } from "@/components/ui/BorderBeam";
import { ShimmerButton } from "@/components/ui/ShimmerButton";

interface CockpitTelemetryWingsProps {
  activity: AIActivityState | string;
  backendOnline: boolean;
  onSelectModal: (modal: ModalType) => void;
}

export function CockpitTelemetryWings({
  activity,
  backendOnline,
  onSelectModal,
}: CockpitTelemetryWingsProps) {
  const [cpuPercent, setCpuPercent] = useState<number>(14);
  const [ramUsedGb, setRamUsedGb] = useState<number>(6.2);
  const [ramTotalGb, setRamTotalGb] = useState<number>(16.0);
  const [diskPercent, setDiskPercent] = useState<number>(48);
  const [appCount, setAppCount] = useState<number>(42);
  const [pendingTasks, setPendingTasks] = useState<number>(3);
  const [hostname, setHostname] = useState<string>("WINDOWS-HOST");
  const [batteryPercent, setBatteryPercent] = useState<number | null>(null);
  const [batteryPlugged, setBatteryPlugged] = useState<boolean>(false);
  const [activeWindow, setActiveWindow] = useState<string>("");
  const [activeSubsystems, setActiveSubsystems] = useState<number>(5);
  const [totalSubsystems, setTotalSubsystems] = useState<number>(6);
  const [bootingAll, setBootingAll] = useState<boolean>(false);
  const [bootBanner, setBootBanner] = useState<string | null>(null);

  const fetchLiveTelemetry = useCallback(async () => {
    try {
      const [winRes, appRes, prodRes, svcRes] = await Promise.allSettled([
        windowsApi.getStatus(),
        deviceAppsApi.list(undefined, 1),
        productivityApi.getStats(),
        automationApi.getServicesStatus(),
      ]);

      if (winRes.status === "fulfilled" && winRes.value) {
        const w = winRes.value;
        if (w.cpu?.percent !== undefined) setCpuPercent(Math.round(w.cpu.percent));
        if (w.memory?.used_gb !== undefined) setRamUsedGb(Number(w.memory.used_gb.toFixed(1)));
        if (w.memory?.total_gb !== undefined) setRamTotalGb(Math.round(w.memory.total_gb));
        if (w.disk?.percent !== undefined) setDiskPercent(Math.round(w.disk.percent));
        if (w.hostname) setHostname(w.hostname);
        if (w.battery && typeof w.battery.percent === "number") {
          setBatteryPercent(Math.round(w.battery.percent));
          setBatteryPlugged(Boolean(w.battery.power_plugged));
        } else {
          setBatteryPercent(null);
        }
        if (typeof w.active_window === "string") {
          setActiveWindow(w.active_window);
        }
      }

      if (appRes.status === "fulfilled" && appRes.value?.total_count !== undefined) {
        setAppCount(appRes.value.total_count);
      }

      if (prodRes.status === "fulfilled" && prodRes.value) {
        const p = prodRes.value;
        const pending = (p.pending ?? 0) + (p.upcoming_reminders ?? 0);
        setPendingTasks(pending);
      }

      if (svcRes.status === "fulfilled" && svcRes.value) {
        if (typeof svcRes.value.active_subsystems === "number") {
          setActiveSubsystems(svcRes.value.active_subsystems);
        }
        if (typeof svcRes.value.total_subsystems === "number") {
          setTotalSubsystems(svcRes.value.total_subsystems);
        }
      }
    } catch {}
  }, []);

  useEffect(() => {
    let isMounted = true;
    const run = () => {
      if (isMounted) fetchLiveTelemetry();
    };
    run();
    const timer = setInterval(run, 4000);
    return () => {
      isMounted = false;
      clearInterval(timer);
    };
  }, [fetchLiveTelemetry]);

  const handleStartAll = async () => {
    if (bootingAll) return;
    setBootingAll(true);
    setBootBanner(null);
    try {
      const res = await automationApi.startAllFunctions();
      setBootBanner(`${res.active_subsystems}/${res.total_subsystems} Active`);
      await fetchLiveTelemetry();
    } catch {
      setBootBanner("Boot retry required");
    } finally {
      setBootingAll(false);
    }
  };

  return (
    <>
      {/* ══════════════════════════════════════════════════════════
          1. LEFT 3D ANIME WING — CRIMSON COMMAND & AUTOMATION
          ══════════════════════════════════════════════════════════ */}
      <div className="hidden xl:flex flex-col gap-3 absolute left-16 top-24 w-72 z-20 pointer-events-auto animate-fade-in anime-wing-stage">
        <MagicCard
          className="anime-wing-left anime-mecha-cut p-4 backdrop-blur-xl bg-[linear-gradient(155deg,rgba(24,8,18,0.84),rgba(9,14,32,0.84))] border border-[rgba(255,30,66,0.38)] shadow-[0_12px_36px_rgba(0,0,0,0.65),0_0_24px_rgba(255,30,66,0.16)]"
          gradientColor="rgba(255, 30, 66, 0.22)"
        >
          <BorderBeam size={170} duration={11} borderWidth={1.5} colorFrom="#ff1e42" colorTo="#00d4ff" />

          <div className="flex items-center justify-between pb-3 border-b border-[rgba(255,30,66,0.22)]">
            <div className="flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-[#ff1e42] animate-pulse shadow-[0_0_10px_#ff1e42]" />
              <h3 className="text-[11px] font-bold tracking-widest uppercase text-text-primary">
                Crimson Fleet
              </h3>
            </div>
            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-[rgba(255,30,66,0.14)] text-[#ff6b81] border border-[rgba(255,30,66,0.32)]">
              {activeSubsystems}/{totalSubsystems} CORE
            </span>
          </div>

          <div className="mt-3 space-y-2.5">
            {/* Commander Agent */}
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center space-x-2">
                <span className="text-sm text-[#ff1e42]">⚡</span>
                <div>
                  <div className="font-semibold text-text-primary text-[11px]">Commander</div>
                  <div className="text-[9px] text-text-muted">Heuristic Engine</div>
                </div>
              </div>
              <DynamicStatusBadge status={backendOnline ? "online" : "offline"} label={backendOnline ? "Active" : "Down"} size="sm" />
            </div>

            {/* Windows Host Bridge */}
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center space-x-2">
                <span className="text-sm text-[#00d4ff]">🪟</span>
                <div>
                  <div className="font-semibold text-text-primary text-[11px]">Windows Bridge</div>
                  <div className="text-[9px] text-text-muted">{hostname}</div>
                </div>
              </div>
              <DynamicStatusBadge status="online" label="Ready" size="sm" />
            </div>

            {/* Voice Specialist */}
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center space-x-2">
                <span className="text-sm text-[#ff1e42]">🎙️</span>
                <div>
                  <div className="font-semibold text-text-primary text-[11px]">Voice Engine</div>
                  <div className="text-[9px] text-text-muted">Trilingual STT/TTS</div>
                </div>
              </div>
              <DynamicStatusBadge
                status={
                  activity === "listening"
                    ? "listening"
                    : activity === "speaking"
                    ? "speaking"
                    : "idle"
                }
                size="sm"
              />
            </div>
          </div>

          {/* Direct All-Systems Boot & Quick Triggers */}
          <div className="mt-4 pt-3 border-t border-[rgba(255,30,66,0.2)] flex flex-col gap-2">
            <button
              onClick={handleStartAll}
              disabled={bootingAll}
              className="w-full h-8 px-3 rounded-lg font-bold text-[11px] tracking-wider uppercase text-white transition-all active:scale-95 flex items-center justify-between border border-[rgba(255,30,66,0.55)]"
              style={{
                background: "linear-gradient(135deg, #ff1e42 0%, #2563eb 100%)",
                boxShadow: "0 0 18px rgba(255,30,66,0.35), 0 0 14px rgba(0,212,255,0.25)",
              }}
            >
              <span>{bootingAll ? "Booting Systems..." : "⚡ Start All Systems"}</span>
              <span className="font-mono text-[9px] opacity-90">{bootBanner || "AUTO"}</span>
            </button>

            <div className="grid grid-cols-2 gap-2">
              <ShimmerButton
                variant="secondary"
                onClick={() => onSelectModal("automation")}
                className="h-7 text-[10px] border-[rgba(255,30,66,0.3)] hover:border-[#ff1e42]"
              >
                Automations
              </ShimmerButton>
              <ShimmerButton
                variant="secondary"
                onClick={() => onSelectModal("windows")}
                className="h-7 text-[10px] border-[rgba(0,212,255,0.3)] hover:border-[#00d4ff]"
              >
                Host Control
              </ShimmerButton>
            </div>
          </div>
        </MagicCard>
      </div>

      {/* ══════════════════════════════════════════════════════════
          2. RIGHT 3D ANIME WING — ELECTRIC BLUE TELEMETRY HUD
          ══════════════════════════════════════════════════════════ */}
      <div className="hidden xl:flex flex-col gap-3 absolute right-6 top-24 w-80 z-20 pointer-events-auto animate-fade-in anime-wing-stage">
        <MagicCard
          className="anime-wing-right anime-mecha-cut relative p-4 backdrop-blur-xl bg-[linear-gradient(155deg,rgba(8,14,32,0.84),rgba(22,8,18,0.84))] border border-[rgba(0,212,255,0.38)] shadow-[0_12px_36px_rgba(0,0,0,0.65),0_0_24px_rgba(0,212,255,0.16)]"
          gradientColor="rgba(0, 212, 255, 0.2)"
        >
          <BorderBeam size={180} duration={13} borderWidth={1.5} colorFrom="#00d4ff" colorTo="#ff1e42" />

          <div className="flex items-center justify-between pb-3 border-b border-[rgba(0,212,255,0.22)]">
            <div className="flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-[#00d4ff] animate-pulse shadow-[0_0_10px_#00d4ff]" />
              <h3 className="text-[11px] font-bold tracking-widest uppercase text-text-primary">
                Blue Telemetry
              </h3>
            </div>
            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-[rgba(0,212,255,0.12)] text-[#00d4ff] border border-[rgba(0,212,255,0.3)]">
              3D SYNC
            </span>
          </div>

          <div className="mt-3.5 space-y-3">
            {/* CPU Metric */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="text-text-muted text-[11px] flex items-center space-x-1.5">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-[#ff1e42]">
                    <rect x="4" y="4" width="16" height="16" rx="2" />
                    <rect x="9" y="9" width="6" height="6" />
                    <line x1="9" y1="1" x2="9" y2="4" />
                    <line x1="15" y1="1" x2="15" y2="4" />
                    <line x1="9" y1="20" x2="9" y2="23" />
                    <line x1="15" y1="20" x2="15" y2="23" />
                    <line x1="20" y1="9" x2="23" y2="9" />
                    <line x1="20" y1="14" x2="23" y2="14" />
                    <line x1="1" y1="9" x2="4" y2="9" />
                    <line x1="1" y1="14" x2="4" y2="14" />
                  </svg>
                  <span>CPU Utilization</span>
                </span>
                <span className="font-mono font-bold text-text-primary text-[11px]">
                  <NumberTicker value={cpuPercent} />%
                </span>
              </div>
              <div className="w-full h-1.5 rounded-full bg-[rgba(11,18,36,0.85)] overflow-hidden border border-[rgba(255,30,66,0.22)]">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#ff1e42] to-[#00d4ff] transition-all duration-500 shadow-[0_0_10px_rgba(255,30,66,0.55)]"
                  style={{ width: `${Math.min(100, Math.max(5, cpuPercent))}%` }}
                />
              </div>
            </div>

            {/* RAM Metric */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="text-text-muted text-[11px] flex items-center space-x-1.5">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-[#00d4ff]">
                    <path d="M6 19v-3" /><path d="M10 19v-3" /><path d="M14 19v-3" /><path d="M18 19v-3" /><rect x="2" y="5" width="20" height="10" rx="2" />
                  </svg>
                  <span>RAM Working Set</span>
                </span>
                <span className="font-mono font-bold text-text-primary text-[11px]">
                  <NumberTicker value={ramUsedGb} decimalPlaces={1} /> / {ramTotalGb} GB
                </span>
              </div>
              <div className="w-full h-1.5 rounded-full bg-[rgba(11,18,36,0.85)] overflow-hidden border border-[rgba(0,212,255,0.2)]">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#00d4ff] to-[#2563eb] transition-all duration-500 shadow-[0_0_10px_rgba(0,212,255,0.55)]"
                  style={{ width: `${Math.min(100, Math.max(5, (ramUsedGb / ramTotalGb) * 100))}%` }}
                />
              </div>
            </div>

            {/* Storage Metric */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="text-text-muted text-[11px] flex items-center space-x-1.5">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-[#ff4766]">
                    <line x1="22" y1="12" x2="2" y2="12" /><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
                  </svg>
                  <span>Storage (C:)</span>
                </span>
                <span className="font-mono font-bold text-text-primary text-[11px]">
                  <NumberTicker value={diskPercent} />%
                </span>
              </div>
              <div className="w-full h-1.5 rounded-full bg-[rgba(11,18,36,0.85)] overflow-hidden border border-[rgba(0,212,255,0.16)]">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#2563eb] via-[#00d4ff] to-[#ff1e42] transition-all duration-500 shadow-[0_0_8px_rgba(0,212,255,0.45)]"
                  style={{ width: `${Math.min(100, Math.max(5, diskPercent))}%` }}
                />
              </div>
            </div>

            {/* Battery & Focused Window */}
            {(batteryPercent !== null || activeWindow) && (
              <div className="pt-1 space-y-1.5 text-[10px] font-mono">
                {batteryPercent !== null && (
                  <div className="flex items-center justify-between px-2 py-1 rounded bg-[rgba(11,18,36,0.65)] border border-[rgba(0,212,255,0.16)]">
                    <span className="text-text-muted">Battery</span>
                    <span className={batteryPlugged ? "text-[#00d4ff] font-bold" : "text-[#ff6b81] font-bold"}>
                      {batteryPercent}% {batteryPlugged ? "⚡ AC" : "BAT"}
                    </span>
                  </div>
                )}
                {activeWindow && (
                  <div
                    className="flex items-center justify-between gap-2 px-2 py-1 rounded bg-[rgba(11,18,36,0.65)] border border-[rgba(255,30,66,0.18)]"
                    title={activeWindow}
                  >
                    <span className="text-text-muted shrink-0">Focus</span>
                    <span className="text-[#00d4ff] truncate text-right">{activeWindow}</span>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Quick Metrics Bar */}
          <div className="mt-4 pt-3 border-t border-[rgba(0,212,255,0.14)] grid grid-cols-2 gap-2">
            <div
              onClick={() => onSelectModal("productivity")}
              className="cursor-pointer p-2 rounded-lg bg-[rgba(14,12,28,0.68)] border border-[rgba(255,30,66,0.24)] hover:border-[#ff1e42] transition flex flex-col items-center justify-center text-center"
            >
              <div className="font-mono font-bold text-sm text-[#ff4766]">
                <NumberTicker value={pendingTasks} />
              </div>
              <div className="text-[9px] text-text-muted mt-0.5">Tasks Active</div>
            </div>

            <div
              onClick={() => onSelectModal("apps")}
              className="cursor-pointer p-2 rounded-lg bg-[rgba(9,16,34,0.68)] border border-[rgba(0,212,255,0.24)] hover:border-[#00d4ff] transition flex flex-col items-center justify-center text-center"
            >
              <div className="font-mono font-bold text-sm text-[#00d4ff]">
                <NumberTicker value={appCount} />
              </div>
              <div className="text-[9px] text-text-muted mt-0.5">Discovered Apps</div>
            </div>
          </div>
        </MagicCard>
      </div>

      {/* ══════════════════════════════════════════════════════════
          3. RESPONSIVE COMPACT STATUS STRIP (TABLET / MOBILE)
          ══════════════════════════════════════════════════════════ */}
      <div className="xl:hidden absolute top-16 left-0 right-0 z-20 flex items-center justify-center px-4 pointer-events-auto">
        <div className="flex items-center space-x-2 py-1.5 px-3 rounded-full bg-[rgba(9,12,26,0.88)] border border-[rgba(255,30,66,0.34)] backdrop-blur-md shadow-[0_4px_20px_rgba(0,0,0,0.6)] text-[10px] font-mono text-text-muted">
          <span className="flex items-center space-x-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[#ff1e42] animate-pulse" />
            <span className="text-text-primary font-bold"><NumberTicker value={cpuPercent} />%</span> CPU
          </span>
          <span className="text-[rgba(0,212,255,0.28)]">|</span>
          <span className="flex items-center space-x-1">
            <span className="text-text-primary font-bold"><NumberTicker value={ramUsedGb} decimalPlaces={1} /></span>G RAM
          </span>
          <span className="text-[rgba(0,212,255,0.28)]">|</span>
          <button
            onClick={handleStartAll}
            className="text-[#00d4ff] hover:text-[#ff4766] font-bold transition-colors"
          >
            {bootingAll ? "Booting..." : "⚡ Auto All"}
          </button>
        </div>
      </div>
    </>
  );
}
export default CockpitTelemetryWings;
