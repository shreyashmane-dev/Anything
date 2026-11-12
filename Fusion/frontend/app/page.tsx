"use client";

import React, { useState, useEffect, useCallback } from "react";
import FusionHolographicCore from "@/components/core/FusionHolographicCore";
import TacticalHeader from "@/components/hud/TacticalHeader";
import CockpitTelemetryWings from "@/components/hud/CockpitTelemetryWings";
import CommandTransceiver from "@/components/hud/CommandTransceiver";
import { ReminderToastOverlay } from "@/components/hud/ReminderToastOverlay";
import AnimatedGridPattern from "@/components/ui/AnimatedGridPattern";
import AuroraBackground from "@/components/ui/AuroraBackground";
import CollapsibleSidebar from "@/components/hud/CollapsibleSidebar";
import AuthenticationScreen from "@/components/auth/AuthenticationScreen";
import type { ModalType } from "@/components/hud/TacticalDock";

import ChatPanel from "@/components/ChatPanel";
import AgentStatusPanel from "@/components/AgentStatusPanel";
import VoiceAssistantPanel from "@/components/VoiceAssistantPanel";
import AutomationPanel from "@/components/AutomationPanel";
import MemoryPanel from "@/components/MemoryPanel";
import TaskHistoryPanel from "@/components/TaskHistoryPanel";
import ProductivityPanel from "@/components/ProductivityPanel";
import AndroidPanel from "@/components/AndroidPanel";
import WindowsCompanionPanel from "@/components/WindowsCompanionPanel";
import AppManagerPanel from "@/components/AppManagerPanel";
import FileManagerPanel from "@/components/FileManagerPanel";
import ResearchPanel from "@/components/ResearchPanel";
import TasksPanel from "@/components/TasksPanel";
import NotificationsPanel from "@/components/NotificationsPanel";
import SecurityPanel from "@/components/SecurityPanel";
import ProfilePanel from "@/components/ProfilePanel";
import SettingsPanel from "@/components/SettingsPanel";
import AboutPanel from "@/components/AboutPanel";
import ComparisonDashboard from "@/components/ComparisonDashboard";
import McpPanel from "@/components/McpPanel";
import SupervisorPanel from "@/components/SupervisorPanel";

import type { CoreActivity } from "@/lib/three/FusionCoreEngine";
import {
  API_BASE,
  authApi,
  settingsApi,
  devicePlatformApi,
  createWebSocketConnection,
} from "@/lib/fusionApi";

export default function FusionCockpitPage() {
  // Truthful authentication state: Start unauthenticated until verified by backend
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [currentUser, setCurrentUser] = useState<any | null>(null);
  const [isTransitioning, setIsTransitioning] = useState(false);

  const [activity, setActivity] = useState<CoreActivity>("standby");
  const [language, setLanguage] = useState<"en" | "mr" | "hi">("en");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeModal, setActiveModal] = useState<ModalType>(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);

  // Synchronize language change with database settings
  const handleLanguageChange = useCallback(async (newLang: "en" | "mr" | "hi") => {
    setLanguage(newLang);
    try {
      await settingsApi.update({
        language: newLang,
        output_language: newLang,
        voice_recognition_locale: newLang === "mr" ? "mr-IN" : newLang === "hi" ? "hi-IN" : "en-IN",
      });
    } catch {}
  }, []);

  // 1. Background Session Synchronization & Cross-Device Registration
  useEffect(() => {
    let isMounted = true;

    // Load persisted settings on startup once session is verified
    const loadStartupSettings = async () => {
      try {
        const data = await settingsApi.get();
        if (isMounted && data?.settings) {
          const s = data.settings;
          const outLang = s.output_language;
          const savedLang =
            outLang === "mr" || outLang === "hi" || outLang === "en" ? outLang : s.language;
          if (savedLang === "mr" || savedLang === "hi" || savedLang === "en") {
            setLanguage(savedLang);
          }
        }
      } catch {}
    };

    const registerClientDevice = async () => {
      try {
        if (typeof window === "undefined") return;
        const width = window.innerWidth;
        const deviceType = width < 768 ? "mobile" : width < 1024 ? "tablet" : "browser";
        const hasTouch = "maxTouchPoints" in navigator && navigator.maxTouchPoints > 0;
        const platformName = navigator.userAgent.includes("Android")
          ? "android"
          : navigator.userAgent.includes("iPhone") || navigator.userAgent.includes("iPad")
          ? "ios"
          : "web";

        await devicePlatformApi.register({
          device_name: `Web Cockpit (${deviceType})`,
          device_type: deviceType,
          platform_name: platformName,
          capabilities: [
            "has_notifications",
            "has_audio_input",
            "has_clipboard",
            ...(hasTouch ? ["has_touch"] : []),
          ],
          client_version: "4.0.0",
          user_agent: navigator.userAgent.slice(0, 200),
        });
      } catch {}
    };

    const checkSession = async () => {
      try {
        const data = await authApi.status();
        if (isMounted) {
          if (data.authenticated && data.user) {
            setCurrentUser(data.user);
            setIsAuthenticated(true);
            loadStartupSettings();
            registerClientDevice();
          } else {
            setIsAuthenticated(false);
            setCurrentUser(null);
          }
        }
      } catch {
        if (isMounted) {
          setIsAuthenticated(false);
          setCurrentUser(null);
        }
      }
    };

    checkSession();

    // Global listener for session expiry
    const handleAuthExpired = () => {
      if (isMounted) {
        setIsAuthenticated(false);
        setCurrentUser(null);
        setActiveModal(null);
      }
    };
    window.addEventListener("fusion:auth_expired", handleAuthExpired);

    return () => {
      isMounted = false;
      window.removeEventListener("fusion:auth_expired", handleAuthExpired);
    };
  }, []);

  // 2. Monitor Core Health & WebSocket Handshake (Authenticated Only)
  useEffect(() => {
    let isMounted = true;

    const checkCoreHealth = async () => {
      try {
        const res = await fetch(`${API_BASE}/health`, { cache: "no-store" });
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

    let ws: WebSocket | null = null;
    if (isAuthenticated) {
      try {
        ws = createWebSocketConnection((msg) => {
          if (msg.type === "agent_status") {
            // Dynamic status sync
          } else if (msg.type === "reminder_due" && typeof window !== "undefined") {
            window.dispatchEvent(new CustomEvent("fusion:reminder-due", { detail: msg.payload }));
          }
        });
        ws.onopen = () => {
          if (isMounted) setWsConnected(true);
        };
        ws.onclose = () => {
          if (isMounted) setWsConnected(false);
        };
      } catch {}
    } else {
      setWsConnected(false);
    }

    return () => {
      isMounted = false;
      clearInterval(timer);
      ws?.close();
    };
  }, [isAuthenticated]);

  // 3. Smooth Authentication-to-Cockpit Transition
  const handleAuthenticated = (user: any) => {
    setCurrentUser(user);
    setIsTransitioning(true);
    setTimeout(() => {
      setIsAuthenticated(true);
      setIsTransitioning(false);
    }, 550);
  };

  // 4. Secure Session Logout
  const handleLogout = async () => {
    try {
      await authApi.logout();
    } catch {}
    setIsAuthenticated(false);
    setCurrentUser(null);
    setActiveModal(null);
    setSidebarOpen(false);
  };

  // Click-to-talk handler for the central holographic core (memoized to prevent WebGL re-inits)
  const handleCoreClick = useCallback(() => {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("fusion:toggle-mic"));
    }
  }, []);

  return (
    <main
      style={{
        position: "relative",
        width: "100vw",
        height: "100vh",
        overflow: "hidden",
        backgroundColor: "#000000",
        userSelect: "none",
      }}
    >
      {/* ── 1. AUTHENTICATION FIRST SCREEN (WHEN LOGGED OUT) ── */}
      {(!isAuthenticated || isTransitioning) && (
        <AuthenticationScreen
          onAuthenticated={handleAuthenticated}
          isTransitioning={isTransitioning}
        />
      )}

      {/* Cinematic Horizontal Cyan Light Beam during session unlock */}
      {isTransitioning && <div className="auth-transition-beam" />}

      {/* ── 2. MAIN FUSION-AI COCKPIT COMMAND CENTER ── */}
      {isAuthenticated && (
        <div style={{ width: "100%", height: "100%", position: "relative" }}>
          {/* Cybernetic Aurora Ambient Glow with Crisp Vector Grid */}
          <AuroraBackground className="w-full h-full absolute inset-0 z-0">
            <AnimatedGridPattern
              width={44}
              height={44}
              maxOpacity={0.18}
              className="z-0 pointer-events-none stroke-sky-400/20"
            />
          </AuroraBackground>

          {/* Siri-Inspired 3D Anime Mecha Dual-Polarity Core (Click to Talk) */}
          <FusionHolographicCore
            activity={activity}
            audioLevel={audioLevel}
            onOpenSettings={() => setActiveModal("settings")}
            onCoreClick={handleCoreClick}
          />

          {/* Left & Right 3D Anime Mecha Cockpit Wings */}
          <CockpitTelemetryWings
            activity={activity}
            backendOnline={backendOnline}
            onSelectModal={(m) => setActiveModal(m)}
          />

          {/* Left Collapsible Dock Rail & Drawer (Image 1) */}
          <CollapsibleSidebar
            isOpen={sidebarOpen}
            onOpen={() => setSidebarOpen(true)}
            onClose={() => setSidebarOpen(false)}
            onSelectModal={(m) => setActiveModal(m)}
            activeModal={activeModal}
            onLogout={handleLogout}
            currentUser={currentUser}
          />

          {/* Top Header: Branding with 4-Point Star & Status Pill (Image 1) */}
          <TacticalHeader
            activity={activity}
            language={language}
            onLanguageChange={handleLanguageChange}
            backendOnline={backendOnline}
            onOpenSettings={() => setActiveModal("settings")}
            onOpenAutomation={() => setActiveModal("automation")}
          />

          {/* Bottom Center: Minimal Wide Rounded Glass Transceiver Bar (Image 1) */}
          <CommandTransceiver
            language={language}
            onActivityChange={setActivity}
            onAudioLevelChange={setAudioLevel}
            onLanguageChange={handleLanguageChange}
          />

          {/* Live Due Reminder Toast Overlay */}
          <ReminderToastOverlay language={language} />


          {/* Subsystem Modal Overlays for Complete Functionality */}
          {activeModal === "chat" && (
            <ChatPanel language={language} onClose={() => setActiveModal(null)} />
          )}
          {activeModal === "agents" && <AgentStatusPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "voice" && (
            <VoiceAssistantPanel
              language={language}
              onLanguageChange={handleLanguageChange}
              onClose={() => setActiveModal(null)}
            />
          )}
          {activeModal === "automation" && <AutomationPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "memory" && <MemoryPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "history" && <TaskHistoryPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "productivity" && (
            <ProductivityPanel language={language} onClose={() => setActiveModal(null)} />
          )}
          {activeModal === "android" && <AndroidPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "windows" && <WindowsCompanionPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "apps" && <AppManagerPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "files" && <FileManagerPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "research" && <ResearchPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "tasks" && <TasksPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "notifications" && <NotificationsPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "security" && <SecurityPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "profile" && <ProfilePanel onClose={() => setActiveModal(null)} />}
          {activeModal === "settings" && <SettingsPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "about" && <AboutPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "comparison" && (
            <ComparisonDashboard onClose={() => setActiveModal(null)} />
          )}
          {activeModal === "mcp" && <McpPanel onClose={() => setActiveModal(null)} />}
          {activeModal === "supervisor" && <SupervisorPanel onClose={() => setActiveModal(null)} />}
        </div>
      )}
    </main>
  );
}
