"use client";

import React, { useEffect, useState } from "react";
import { companionApi } from "@/lib/fusionApi";

export default function AndroidPanel({ onClose }: { onClose: () => void }) {
  const [devices, setDevices] = useState<any[]>([]);
  const [telemetry, setTelemetry] = useState<any>(null);
  const [pairingData, setPairingData] = useState<{ pairing_code: string; qr_svg_data: string } | null>(null);
  const [selectedDevice, setSelectedDevice] = useState<string | null>(null);
  const [actionCommand, setActionCommand] = useState("");
  const [commandOutput, setCommandOutput] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const devRes = await companionApi.getDevices();
      const telemRes = await companionApi.getTelemetry();
      setDevices(devRes.devices || []);
      setTelemetry(telemRes);
      if (devRes.devices?.length > 0 && !selectedDevice) {
        setSelectedDevice(devRes.devices[0].id);
      }
    } catch (err) {
      console.error("Failed to load Android companion status:", err);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleGenerateQr = async () => {
    try {
      const res = await companionApi.generatePairingQr();
      setPairingData(res);
    } catch (err: any) {
      alert(`QR Generation failed: ${err.message}`);
    }
  };

  const handleSendCommand = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDevice || !actionCommand.trim()) return;

    setCommandOutput("Transmitting command to device...");
    try {
      const res = await companionApi.sendCommand({
        device_id: selectedDevice,
        action: actionCommand.trim(),
      });
      setCommandOutput(`Output (${res.status}):\n${res.output || "Action acknowledged."}`);
      setActionCommand("");
    } catch (err: any) {
      setCommandOutput(`Execution Error: ${err.message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xl animate-fadeInScale">
      <div className="w-full max-w-4xl max-h-[85vh] bg-slate-950/90 backdrop-blur-2xl border border-slate-700/40 rounded-2xl p-6 flex flex-col shadow-2xl overflow-hidden font-sans">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
              <span>Android Companion & Cross-Device Deck</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Secure QR Pairing · ADB Bridge · Command Dispatch · Dual-Device Sync
            </p>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full border border-slate-700/50 text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 flex items-center justify-center transition"
          >
            ✕
          </button>
        </div>

        {/* Telemetry Status Bar */}
        {telemetry && (
          <div className="grid grid-cols-3 gap-3 my-4">
            <div className="p-3.5 rounded-xl border border-slate-800 bg-slate-900/50">
              <div className="text-[11px] text-slate-400 uppercase font-medium">ADB Bridge</div>
              <div className="text-sm font-semibold text-slate-200 mt-0.5">
                {telemetry.adb_connected ? "Connected" : "Standby / USB-WiFi"}
              </div>
            </div>
            <div className="p-3.5 rounded-xl border border-slate-800 bg-slate-900/50">
              <div className="text-[11px] text-slate-400 uppercase font-medium">Paired Devices</div>
              <div className="text-sm font-semibold text-emerald-400 mt-0.5">
                {telemetry.connected_count || devices.length}
              </div>
            </div>
            <div className="p-3.5 rounded-xl border border-slate-800 bg-slate-900/50">
              <div className="text-[11px] text-slate-400 uppercase font-medium">Ping Latency</div>
              <div className="text-sm font-semibold text-cyan-400 mt-0.5">
                {telemetry.ping_ms ? `${telemetry.ping_ms} ms` : "< 2 ms"}
              </div>
            </div>
          </div>
        )}

        {/* Content Body: Split into QR Pairing & Device Remote */}
        <div className="flex-1 overflow-y-auto grid grid-cols-1 md:grid-cols-2 gap-4 pr-1 scrollbar-thin">
          {/* Left: QR Pairing */}
          <div className="p-5 rounded-xl border border-slate-800 bg-slate-900/40 flex flex-col items-center justify-center text-center space-y-3">
            <h3 className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
              Pair New Android Device
            </h3>
            {pairingData ? (
              <div className="flex flex-col items-center space-y-2">
                <div
                  className="bg-white p-3 rounded-xl shadow-lg"
                  dangerouslySetInnerHTML={{ __html: pairingData.qr_svg_data }}
                />
                <div className="text-xs text-slate-300 mt-2">
                  Pairing Code: <span className="font-mono font-bold tracking-widest text-blue-400">{pairingData.pairing_code}</span>
                </div>
                <div className="text-[11px] text-slate-500">Scan using FUSION-AI Android Companion</div>
              </div>
            ) : (
              <div className="flex flex-col items-center space-y-3 py-6">
                <p className="text-xs text-slate-400 max-w-xs">
                  Generate a temporary cryptographic pairing token and scan from your mobile device.
                </p>
                <button
                  onClick={handleGenerateQr}
                  className="px-4 py-2 bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-400 text-xs font-medium rounded-xl transition"
                >
                  Generate Pairing QR
                </button>
              </div>
            )}
          </div>

          {/* Right: Paired Devices & Command Dispatch */}
          <div className="p-5 rounded-xl border border-slate-800 bg-slate-900/40 flex flex-col space-y-3">
            <h3 className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
              Device Command Dispatch
            </h3>
            {devices.length === 0 ? (
              <div className="text-xs text-slate-500 py-6 text-center">
                No active companion devices found. Pair a device or connect via ADB.
              </div>
            ) : (
              <div className="space-y-3">
                <div>
                  <label className="text-xs text-slate-400 block mb-1">Target Device</label>
                  <select
                    value={selectedDevice || ""}
                    onChange={(e) => setSelectedDevice(e.target.value)}
                    className="w-full bg-slate-950/80 border border-slate-700/50 rounded-xl px-3 py-2 text-xs text-slate-200 focus:outline-none focus:border-blue-500/60"
                  >
                    {devices.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name || d.id} ({d.platform} · {d.status})
                      </option>
                    ))}
                  </select>
                </div>

                <form onSubmit={handleSendCommand} className="space-y-2">
                  <label className="text-xs text-slate-400 block">Command Directive / Action</label>
                  <div className="flex space-x-2">
                    <input
                      type="text"
                      value={actionCommand}
                      onChange={(e) => setActionCommand(e.target.value)}
                      placeholder="e.g. 'lock_screen', 'ping', 'get_battery'..."
                      className="flex-1 bg-slate-950/80 border border-slate-700/50 rounded-xl px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500/60"
                    />
                    <button
                      type="submit"
                      disabled={!actionCommand.trim()}
                      className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium rounded-xl transition disabled:opacity-40"
                    >
                      Dispatch
                    </button>
                  </div>
                </form>

                {commandOutput && (
                  <div className="mt-2 p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-xs font-mono text-slate-300 whitespace-pre-wrap max-h-32 overflow-y-auto">
                    {commandOutput}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
