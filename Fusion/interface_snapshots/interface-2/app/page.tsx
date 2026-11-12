"use client";

import React, { useState, useEffect } from "react";
import FusionHolographicCore from "@/components/core/FusionHolographicCore";
import TacticalHeader from "@/components/hud/TacticalHeader";
import CommandTransceiver from "@/components/hud/CommandTransceiver";
import CollapsibleSidebar from "@/components/hud/CollapsibleSidebar";
import type { ModalType } from "@/components/hud/TacticalDock";

import AgentStatusPanel from "@/components/AgentStatusPanel";
import AutomationPanel from "@/components/AutomationPanel";
import AndroidPanel from "@/components/AndroidPanel";
import TaskHistoryPanel from "@/components/TaskHistoryPanel";
import SecurityPanel from "@/components/SecurityPanel";
import SettingsPanel from "@/components/SettingsPanel";
import ProductivityPanel from "@/components/ProductivityPanel";
import ComparisonDashboard from "@/components/ComparisonDashboard";

import type { CoreActivity } from "@/lib/three/FusionCoreEngine";
import { createWebSocketConnection } from "@/lib/fusionApi";

export default function FusionCockpitPage() {
  const [activity, setActivity] = useState<CoreActivity>("standby");
  const [language, setLanguage] = useState<"en" | "mr">("en");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeModal, setActiveModal] = useState<ModalType>(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);

  // Monitor Core Health & WebSocket Handshake
  useEffect(() => {
    let isMounted = true;

    const checkCoreHealth = async () => {
      try {
        const host = typeof window !== "undefined" ? window.location.hostname : "127.0.0.1";
        const res = await fetch(`http://${host}:8000/health`, { cache: "no-store" });
        if (res.ok && isMounted) {
          setBackendOnline(true);
        } else if (isMounted) {
          setBackendOnline(false);
        }
      } catch {
        if (isMounted) setBackendOnline(false);
      }
    };

    checkCoreHealth();
    const timer = setInterval(checkCoreHealth, 3500);

    // WebSocket real-time telemetry stream
    let ws: WebSocket | null = null;
    try {
      ws = createWebSocketConnection((msg) => {
        if (msg.type === "agent_status") {
          // dynamic event handler
        }
      });
      ws.onopen = () => {
        if (isMounted) setWsConnected(true);
      };
      ws.onclose = () => {
        if (isMounted) setWsConnected(false);
      };
    } catch {
      // WS fallback
    }

    return () => {
      isMounted = false;
      clearInterval(timer);
      ws?.close();
    };
  }, []);

  return (
    <main style={{ position: "relative", width: "100vw", height: "100vh", overflow: "hidden", backgroundColor: "#050810", userSelect: "none" }}>
      {/* 3D Holographic Core Background (Preserved Authentic Ultron Core) */}
      <FusionHolographicCore
        activity={activity}
        audioLevel={audioLevel}
        onOpenSettings={() => setActiveModal("settings")}
      />

      {/* Modern Collapsible Left Sidebar */}
      <CollapsibleSidebar
        isOpen={sidebarOpen}
        onOpen={() => setSidebarOpen(true)}
        onClose={() => setSidebarOpen(false)}
        onSelectModal={(m) => setActiveModal(m)}
        activeModal={activeModal}
      />

      {/* Top Header: Branding (Top-Left) & System Status Indicator (Top-Right) */}
      <TacticalHeader
        activity={activity}
        language={language}
        onLanguageChange={setLanguage}
        backendOnline={backendOnline}
        onOpenSettings={() => setActiveModal("settings")}
      />

      {/* Bottom Center: Wide Elegant Rounded Glass Command Bar */}
      <CommandTransceiver
        language={language}
        onActivityChange={setActivity}
        onAudioLevelChange={setAudioLevel}
      />

      {/* Slide-Over Subsystem Modals */}
      {activeModal === "agents" && <AgentStatusPanel onClose={() => setActiveModal(null)} />}
      {activeModal === "automation" && <AutomationPanel onClose={() => setActiveModal(null)} />}
      {activeModal === "companion" && <AndroidPanel onClose={() => setActiveModal(null)} />}
      {activeModal === "memory" && <TaskHistoryPanel onClose={() => setActiveModal(null)} />}
      {activeModal === "security" && <SecurityPanel onClose={() => setActiveModal(null)} />}
      {activeModal === "settings" && <SettingsPanel onClose={() => setActiveModal(null)} />}
      {activeModal === "productivity" && (
        <ProductivityPanel language={language} onClose={() => setActiveModal(null)} />
      )}
      {activeModal === "comparison" && <ComparisonDashboard onClose={() => setActiveModal(null)} />}
    </main>
  );
}
