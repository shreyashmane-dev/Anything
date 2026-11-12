"use client";

import React, { useEffect, useState } from "react";
import { companionApi } from "@/lib/fusionApi";

interface Device {
  id: string;
  name: string;
  platform: string;
  status: string;
  last_seen: string;
  is_adb?: boolean;
}

export default function AndroidPanel({ onClose }: { onClose: () => void }) {
  const [devices, setDevices] = useState<Device[]>([]);
  const [telemetry, setTelemetry] = useState<any>(null);
  const [selectedDevice, setSelectedDevice] = useState<Device | null>(null);
  const [activeTab, setActiveTab] = useState<"pairing" | "actions" | "sync" | "history">("actions");

  // Pairing state
  const [pairingData, setPairingData] = useState<{ session_id: string; qr_svg_data: string; expires_in_seconds?: number } | null>(null);
  const [manualCode, setManualCode] = useState("");
  const [manualDeviceName, setManualDeviceName] = useState("");
  const [pairingStatus, setPairingStatus] = useState<string | null>(null);

  // Actions state
  const [actionOutput, setActionOutput] = useState<string | null>(null);
  const [customCommand, setCustomCommand] = useState("");
  const [wirelessIp, setWirelessIp] = useState("192.168.1.100:5555");
  const [smsRecipient, setSmsRecipient] = useState("");
  const [smsBody, setSmsBody] = useState("");
  const [isExecuting, setIsExecuting] = useState(false);

  // Sync state
  const [syncContacts, setSyncContacts] = useState(true);
  const [syncSms, setSyncSms] = useState(true);
  const [syncNotifications, setSyncNotifications] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);

  // Loading
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    try {
      const [devRes, telemRes] = await Promise.all([
        companionApi.getDevices(),
        companionApi.getTelemetry(),
      ]);

      const allDevices = [...(devRes.adb_devices || []), ...(devRes.devices || [])];
      setDevices(allDevices);
      setTelemetry(telemRes);

      if (telemRes?.sync_state) {
        setSyncContacts(Boolean(telemRes.sync_state.sync_contacts));
        setSyncSms(Boolean(telemRes.sync_state.sync_sms));
        setSyncNotifications(Boolean(telemRes.sync_state.sync_notifications));
      }

      if (allDevices.length > 0 && !selectedDevice) {
        setSelectedDevice(allDevices[0]);
      }
    } catch (err) {
      console.warn("Failed to load Android companion status:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 4000);
    return () => clearInterval(interval);
  }, []);

  const handleGenerateQr = async () => {
    setActiveTab("pairing");
    setPairingStatus("Generating encrypted pairing token...");
    try {
      const res = await companionApi.generatePairingQr();
      setPairingData(res);
      setPairingStatus(null);
    } catch (err: any) {
      setPairingStatus(`Failed to generate pairing QR: ${err.message}`);
    }
  };

  const handleVerifyManualCode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualCode.trim()) return;
    setPairingStatus("Verifying code with local authorization vault...");
    try {
      const res = await companionApi.verifyPairingCode(manualCode.trim(), manualDeviceName.trim() || undefined);
      setPairingStatus(res.message);
      setManualCode("");
      await loadData();
    } catch (err: any) {
      setPairingStatus(`Pairing failed: ${err.message}`);
    }
  };

  const handleExecuteAction = async (action: string, payload?: any) => {
    setIsExecuting(true);
    setActionOutput(`Dispatching action [${action.toUpperCase()}] to device bridge...`);
    try {
      const res = await companionApi.executeAction(
        action,
        payload,
        selectedDevice?.id,
        selectedDevice?.is_adb ? selectedDevice.id : undefined
      );
      if (res.success || res.status === "EXECUTED") {
        setActionOutput(res.message || res.output || `Action [${action}] succeeded.`);
      } else {
        setActionOutput(`Warning: ${res.error || "Action returned unconfirmed state."}`);
      }
      await loadData();
    } catch (err: any) {
      setActionOutput(`Execution failure: ${err.message}`);
    } finally {
      setIsExecuting(false);
    }
  };

  const handleTriggerSync = async () => {
    setIsSyncing(true);
    setSyncMessage("Synchronizing companion data vaults...");
    try {
      const res = await companionApi.triggerSync({
        sync_contacts: syncContacts,
        sync_sms: syncSms,
        sync_notifications: syncNotifications,
      });
      setSyncMessage(res.message);
      await loadData();
    } catch (err: any) {
      setSyncMessage(`Sync failed: ${err.message}`);
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header flex items-center justify-between px-6 py-4 border-b border-border-subtle bg-bg-surface/90">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.12)] border border-[rgba(0,240,255,0.35)] flex items-center justify-center text-[var(--fusion-cyan)]">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="5" y="2" width="14" height="20" rx="2" ry="2" />
                <line x1="12" y1="18" x2="12.01" y2="18" />
              </svg>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-sm font-semibold tracking-wide text-text-primary">
                  Android Device Link & Cross-Device Hub
                </h2>
                <span
                  className={`fusion-badge ${
                    telemetry?.adb_connected
                      ? "fusion-badge-emerald"
                      : telemetry?.adb_available
                      ? "fusion-badge-cyan"
                      : "neutral"
                  }`}
                >
                  {telemetry?.adb_connected
                    ? "ADB Hardware Active"
                    : telemetry?.adb_available
                    ? "ADB Standby / Ready"
                    : "Wi-Fi Hub Mode"}
                </span>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Local Wi-Fi QR pairing, ADB device bridge, notification mirroring, and remote action execution
              </p>
            </div>
          </div>
          <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
            ✕
          </button>
        </div>

        {/* Telemetry Strip */}
        <div className="mx-6 mt-4 p-4 rounded-xl border border-border-subtle bg-bg-surface/50 backdrop-blur-sm grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="flex items-center space-x-3">
            <div className={`w-2.5 h-2.5 rounded-full ${telemetry?.wifi_bridge_active ? "bg-emerald-400" : "bg-red-400"}`} />
            <div>
              <div className="text-xs font-medium text-text-primary">Wi-Fi Bridge</div>
              <div className="text-[11px] text-text-muted">Port 8000 WebSocket</div>
            </div>
          </div>

          <div className="flex items-center space-x-3">
            <div className={`w-2.5 h-2.5 rounded-full ${telemetry?.adb_connected ? "bg-[var(--fusion-cyan)]" : "bg-blue-400"}`} />
            <div>
              <div className="text-xs font-medium text-text-primary">Bridge Latency</div>
              <div className="text-[11px] font-mono text-[var(--fusion-cyan)]">
                {telemetry?.ping_ms || 1.8} ms
              </div>
            </div>
          </div>

          <div className="flex items-center space-x-3">
            <div className="w-2.5 h-2.5 rounded-full bg-purple-400" />
            <div>
              <div className="text-xs font-medium text-text-primary">Known Devices</div>
              <div className="text-[11px] text-text-muted">
                {devices.length} Registered Node{devices.length === 1 ? "" : "s"}
              </div>
            </div>
          </div>

          <div className="flex items-center space-x-3">
            <div className={`w-2.5 h-2.5 rounded-full ${telemetry?.battery ? "bg-emerald-400" : "bg-slate-400"}`} />
            <div>
              <div className="text-xs font-medium text-text-primary">Hardware Battery</div>
              <div className="text-[11px] font-mono text-text-muted">
                {telemetry?.battery ? `${telemetry.battery.level}% (${telemetry.battery.status})` : "Awaiting Device"}
              </div>
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex items-center space-x-2 px-6 mt-4 border-b border-border-subtle">
          {[
            { id: "actions", label: "Remote Actions", icon: "⚡" },
            { id: "pairing", label: "Pairing & QR Hub", icon: "🔗" },
            { id: "sync", label: "Device Sync", icon: "🔄" },
            { id: "history", label: "Activity History", icon: "📋" },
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

        {/* Main Body */}
        <div className="flex-1 flex overflow-hidden p-6 gap-6">
          {/* Left: Device Master List */}
          <div className="w-80 flex flex-col flex-shrink-0 bg-bg-surface/60 border border-border-subtle rounded-xl overflow-hidden">
            <div className="p-3 border-b border-border-subtle flex items-center justify-between bg-bg-surface/80">
              <span className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                Paired & ADB Devices
              </span>
              <button
                onClick={handleGenerateQr}
                className="fusion-btn-primary text-[11px] px-2.5 py-1 flex items-center space-x-1"
              >
                <span>+ Pair Device</span>
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-2 scrollbar-thin">
              {loading ? (
                <div className="py-16 text-center text-xs text-text-muted animate-pulse">
                  Scanning device bus...
                </div>
              ) : devices.length === 0 ? (
                <div className="py-16 text-center text-xs text-text-muted px-4 space-y-3">
                  <div className="text-2xl opacity-40">📱</div>
                  <div>No companion devices connected.</div>
                  <button
                    onClick={handleGenerateQr}
                    className="fusion-btn-primary text-xs px-3 py-1.5"
                  >
                    Generate Pairing QR
                  </button>
                </div>
              ) : (
                devices.map((dev) => (
                  <div
                    key={dev.id}
                    onClick={() => setSelectedDevice(dev)}
                    className={`p-3 rounded-lg border transition cursor-pointer flex items-center justify-between gap-3 ${
                      selectedDevice?.id === dev.id
                        ? "border-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.08)] shadow-[0_0_12px_rgba(0,240,255,0.15)]"
                        : "border-border-subtle bg-bg-card/60 hover:border-border-hover hover:bg-bg-card"
                    }`}
                  >
                    <div className="flex items-center space-x-3 min-w-0">
                      <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.08)] border border-[rgba(0,240,255,0.2)] flex items-center justify-center text-sm">
                        📱
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-text-primary truncate">
                          {dev.name || "Android Companion"}
                        </div>
                        <div className="text-[11px] text-text-muted font-mono truncate">
                          {dev.platform} · {dev.id.substring(0, 14)}
                        </div>
                      </div>
                    </div>

                    <span
                      className={`fusion-badge text-[10px] ${
                        dev.status === "CONNECTED"
                          ? "fusion-badge-emerald"
                          : "neutral"
                      }`}
                    >
                      {dev.status}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Right: Tab Detail Panes */}
          <div className="flex-1 flex flex-col min-w-0 overflow-y-auto scrollbar-thin">
            {/* TAB 1: REMOTE ACTIONS */}
            {activeTab === "actions" && (
              <div className="space-y-4">
                <div className="p-4 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)] flex items-center space-x-2">
                    <span>⚡ Quick Remote Actions</span>
                    {selectedDevice && (
                      <span className="text-text-muted font-normal lowercase">
                        (target: {selectedDevice.name})
                      </span>
                    )}
                  </h3>
                  <p className="text-xs text-text-muted">
                    Execute instant telemetry capture, sound alerts, or hardware triggers on the active phone.
                  </p>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
                    <button
                      onClick={() => handleExecuteAction("ring")}
                      disabled={isExecuting}
                      className="p-3 rounded-lg border border-border-subtle bg-bg-card/70 hover:border-[var(--fusion-cyan)] hover:bg-[rgba(0,240,255,0.05)] transition text-left space-y-1"
                    >
                      <div className="text-base">🔔</div>
                      <div className="text-xs font-semibold text-text-primary">Ring Device</div>
                      <div className="text-[10px] text-text-muted">Sound loud locator alarm</div>
                    </button>

                    <button
                      onClick={() => handleExecuteAction("screenshot")}
                      disabled={isExecuting}
                      className="p-3 rounded-lg border border-border-subtle bg-bg-card/70 hover:border-[var(--fusion-cyan)] hover:bg-[rgba(0,240,255,0.05)] transition text-left space-y-1"
                    >
                      <div className="text-base">📸</div>
                      <div className="text-xs font-semibold text-text-primary">Screenshot</div>
                      <div className="text-[10px] text-text-muted">Capture screen buffer</div>
                    </button>

                    <button
                      onClick={() => handleExecuteAction("keyevent", { keycode: 3 })}
                      disabled={isExecuting}
                      className="p-3 rounded-lg border border-border-subtle bg-bg-card/70 hover:border-[var(--fusion-cyan)] hover:bg-[rgba(0,240,255,0.05)] transition text-left space-y-1"
                    >
                      <div className="text-base">🏠</div>
                      <div className="text-xs font-semibold text-text-primary">Home Key</div>
                      <div className="text-[10px] text-text-muted">Trigger Android Home</div>
                    </button>

                    <button
                      onClick={() => handleExecuteAction("keyevent", { keycode: 26 })}
                      disabled={isExecuting}
                      className="p-3 rounded-lg border border-border-subtle bg-bg-card/70 hover:border-[var(--fusion-cyan)] hover:bg-[rgba(0,240,255,0.05)] transition text-left space-y-1"
                    >
                      <div className="text-base">🔒</div>
                      <div className="text-xs font-semibold text-text-primary">Lock Screen</div>
                      <div className="text-[10px] text-text-muted">Toggle device power state</div>
                    </button>
                  </div>
                </div>

                {/* Send SMS Section */}
                <div className="p-4 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    💬 Remote SMS Dispatch
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <input
                      type="text"
                      value={smsRecipient}
                      onChange={(e) => setSmsRecipient(e.target.value)}
                      placeholder="Recipient Number / Contact"
                      className="fusion-search-input text-xs"
                    />
                    <input
                      type="text"
                      value={smsBody}
                      onChange={(e) => setSmsBody(e.target.value)}
                      placeholder="SMS Message Content..."
                      className="fusion-search-input text-xs sm:col-span-2"
                    />
                  </div>
                  <div className="flex justify-end">
                    <button
                      onClick={() => {
                        handleExecuteAction("send_sms", { recipient: smsRecipient, message: smsBody });
                        setSmsBody("");
                      }}
                      disabled={!smsRecipient || !smsBody || isExecuting}
                      className="fusion-btn-primary text-xs px-4 py-1.5 disabled:opacity-40"
                    >
                      Send via Phone Bridge
                    </button>
                  </div>
                </div>

                {/* Wireless ADB Connect */}
                <div className="p-4 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    📡 Wireless ADB Bridge Pairing
                  </h3>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={wirelessIp}
                      onChange={(e) => setWirelessIp(e.target.value)}
                      placeholder="192.168.1.XXX:5555"
                      className="fusion-search-input text-xs flex-1 font-mono"
                    />
                    <button
                      onClick={() => handleExecuteAction("wireless_connect", { ip_port: wirelessIp })}
                      disabled={!wirelessIp || isExecuting}
                      className="fusion-btn-secondary text-xs px-4 py-1.5"
                    >
                      Connect Wireless
                    </button>
                  </div>
                </div>

                {/* Output Log */}
                {actionOutput && (
                  <div className="p-3 rounded-lg bg-bg-card border border-[rgba(0,240,255,0.25)] text-xs font-mono text-[var(--fusion-ice-blue)]">
                    {actionOutput}
                  </div>
                )}
              </div>
            )}

            {/* TAB 2: PAIRING & QR HUB */}
            {activeTab === "pairing" && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {/* QR Code Presentation */}
                <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 flex flex-col items-center text-center space-y-4">
                  <div className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                    Camera QR Pairing
                  </div>

                  {pairingData?.qr_svg_data ? (
                    <div
                      className="p-4 bg-[var(--fusion-surface)] border border-[rgba(0,240,255,0.3)] rounded-xl shadow-[0_0_20px_rgba(0,240,255,0.15)]"
                      dangerouslySetInnerHTML={{ __html: pairingData.qr_svg_data }}
                    />
                  ) : (
                    <div className="w-44 h-44 rounded-xl border border-dashed border-border-subtle flex flex-col items-center justify-center text-text-muted space-y-2">
                      <div className="text-2xl">📷</div>
                      <div className="text-xs">No active QR session</div>
                    </div>
                  )}

                  <div className="w-full space-y-2">
                    {pairingData?.session_id && (
                      <div className="text-xs font-mono text-text-primary bg-bg-card px-3 py-2 rounded-lg border border-border-subtle">
                        Session: <span className="text-[var(--fusion-cyan)] font-bold">{pairingData.session_id}</span>
                      </div>
                    )}
                    <button
                      onClick={handleGenerateQr}
                      className="fusion-btn-primary w-full text-xs py-2"
                    >
                      Generate New QR Token
                    </button>
                  </div>

                  <p className="text-[11px] text-text-muted leading-relaxed">
                    Open FUSION Companion on your Android phone, tap &quot;Scan QR&quot;, and point your camera at this code. Both devices must be on the same local Wi-Fi.
                  </p>
                </div>

                {/* Manual Code Input & Instructions */}
                <div className="space-y-4">
                  <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                      Manual Security Code Entry
                    </h3>
                    <p className="text-xs text-text-muted">
                      If your camera is unavailable, enter the 6-character session key displayed in the mobile companion app.
                    </p>

                    <form onSubmit={handleVerifyManualCode} className="space-y-3">
                      <div>
                        <label className="text-[11px] text-text-secondary block mb-1">Companion Device Name</label>
                        <input
                          type="text"
                          value={manualDeviceName}
                          onChange={(e) => setManualDeviceName(e.target.value)}
                          placeholder="e.g. Pixel 8 Pro / Galaxy S24"
                          className="fusion-search-input text-xs w-full"
                        />
                      </div>

                      <div>
                        <label className="text-[11px] text-text-secondary block mb-1">Pairing Token (FUSION-XXXXXX)</label>
                        <input
                          type="text"
                          value={manualCode}
                          onChange={(e) => setManualCode(e.target.value)}
                          placeholder="FUSION-A1B2C3"
                          className="fusion-search-input text-xs w-full font-mono uppercase"
                        />
                      </div>

                      <button
                        type="submit"
                        disabled={!manualCode.trim()}
                        className="fusion-btn-primary w-full text-xs py-2 disabled:opacity-40"
                      >
                        Authorize & Pair Device
                      </button>
                    </form>

                    {pairingStatus && (
                      <div className="p-3 rounded-lg bg-bg-card border border-[rgba(0,240,255,0.25)] text-xs text-[var(--fusion-ice-blue)]">
                        {pairingStatus}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* TAB 3: DEVICE SYNC */}
            {activeTab === "sync" && (
              <div className="space-y-4">
                <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                        Bidirectional Vault Synchronization
                      </h3>
                      <p className="text-xs text-text-muted mt-0.5">
                        Configure which mobile data stores are mirrored into FUSION-AI&apos;s local SQLite memory.
                      </p>
                    </div>
                    <button
                      onClick={handleTriggerSync}
                      disabled={isSyncing}
                      className="fusion-btn-primary text-xs px-4 py-1.5 flex items-center space-x-1.5 disabled:opacity-50"
                    >
                      <span>🔄</span>
                      <span>{isSyncing ? "Syncing..." : "Sync Now"}</span>
                    </button>
                  </div>

                  <div className="space-y-3 pt-2">
                    <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 hover:bg-bg-card cursor-pointer">
                      <div>
                        <div className="text-xs font-semibold text-text-primary">Contact Indexing</div>
                        <div className="text-[11px] text-text-muted">Allow commander to resolve phone numbers by contact name</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={syncContacts}
                        onChange={(e) => setSyncContacts(e.target.checked)}
                        className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </label>

                    <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 hover:bg-bg-card cursor-pointer">
                      <div>
                        <div className="text-xs font-semibold text-text-primary">SMS & Messaging Queue</div>
                        <div className="text-[11px] text-text-muted">Bidirectional text message dispatch and reading</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={syncSms}
                        onChange={(e) => setSyncSms(e.target.checked)}
                        className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </label>

                    <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 hover:bg-bg-card cursor-pointer">
                      <div>
                        <div className="text-xs font-semibold text-text-primary">Live Notification Mirroring</div>
                        <div className="text-[11px] text-text-muted">Surface incoming mobile notifications in holographic cockpit</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={syncNotifications}
                        onChange={(e) => setSyncNotifications(e.target.checked)}
                        className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </label>
                  </div>

                  {syncMessage && (
                    <div className="p-3 rounded-lg bg-bg-card border border-emerald-500/30 text-xs text-emerald-400">
                      ✓ {syncMessage}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* TAB 4: ACTIVITY HISTORY */}
            {activeTab === "history" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                    Device Activity & Audit Timeline
                  </h3>
                  <span className="text-[11px] text-text-muted">
                    {telemetry?.sync_state?.events?.length || 0} Events Logged
                  </span>
                </div>

                <div className="space-y-2">
                  {(!telemetry?.sync_state?.events || telemetry.sync_state.events.length === 0) ? (
                    <div className="py-12 text-center text-xs text-text-muted">
                      No companion events recorded in the current session.
                    </div>
                  ) : (
                    telemetry.sync_state.events.map((ev: any, idx: number) => (
                      <div
                        key={idx}
                        className="p-3 rounded-lg border border-border-subtle bg-bg-card/60 flex items-center justify-between"
                      >
                        <div className="flex items-center space-x-3">
                          <span className="text-xs font-mono text-[var(--fusion-cyan)]">[{ev.time}]</span>
                          <span className="text-xs text-text-primary">{ev.event}</span>
                        </div>
                        <span className="fusion-badge text-[10px] fusion-badge-emerald">
                          {ev.status}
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
    </div>
  );
}
