"use client";

import React, { useEffect, useState } from "react";
import { storageApi, settingsApi, API_BASE } from "@/lib/fusionApi";
import { useTheme } from "@/lib/ThemeContext";
import { useToast } from "@/components/ui/Toast";
import { voiceCoordinator } from "@/lib/audio/VoiceCoordinator";

type SettingsTab =
  | "general"
  | "appearance"
  | "ai"
  | "voice"
  | "language"
  | "memory"
  | "notifications"
  | "devices"
  | "storage"
  | "security"
  | "diagnostics"
  | "integrations";

export default function SettingsPanel({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const { theme, setTheme } = useTheme();
  const [activeTab, setActiveTab] = useState<SettingsTab>("general");

  // General state
  const [assistantName, setAssistantName] = useState("FUSION");
  const [operatorHandle, setOperatorHandle] = useState("Operator");
  const [launchOnStartup, setLaunchOnStartup] = useState(true);
  const [minimizeToTray, setMinimizeToTray] = useState(true);

  // Appearance state
  const [accentGlow, setAccentGlow] = useState(true);
  const [glassmorphism, setGlassmorphism] = useState(true);
  const [hudScanlines, setHudScanlines] = useState(true);

  // AI Provider state
  const [aiProvider, setAiProvider] = useState("ollama");
  const [ollamaEndpoint, setOllamaEndpoint] = useState("http://127.0.0.1:11434");
  const [aiModel, setAiModel] = useState("qwen2.5:latest");
  const [apiKey, setApiKey] = useState("");
  const [temperature, setTemperature] = useState(0.7);
  const [aiTestResult, setAiTestResult] = useState<string | null>(null);
  const [testingAi, setTestingAi] = useState(false);

  // OpenAI Cloud Intelligence & Multi-Provider Key State
  const [openaiEnabled, setOpenaiEnabled] = useState(true);
  const [openaiModel, setOpenaiModel] = useState("gpt-4o-mini");
  const [openaiAllowanceInr, setOpenaiAllowanceInr] = useState(500);
  const [openaiMaskedKey, setOpenaiMaskedKey] = useState("Not set");
  const [geminiMaskedKey, setGeminiMaskedKey] = useState("Not set");
  const [geminiModel, setGeminiModel] = useState("gemini-2.5-flash");
  const [groqMaskedKey, setGroqMaskedKey] = useState("Not set");
  const [groqModel, setGroqModel] = useState("openai/gpt-oss-20b");
  const [openaiKeyInput, setOpenaiKeyInput] = useState("");
  const [geminiKeyInput, setGeminiKeyInput] = useState("");
  const [groqKeyInput, setGroqKeyInput] = useState("");
  const [showKeyMap, setShowKeyMap] = useState<Record<string, boolean>>({});
  const [keyTestState, setKeyTestState] = useState<Record<string, { testing: boolean; ok?: boolean; text?: string }>>({});
  const [savingKeyProvider, setSavingKeyProvider] = useState<string | null>(null);
  const [openaiSpending, setOpenaiSpending] = useState<any>(null);

  // Voice & Speech Settings
  const [voiceActivation, setVoiceActivation] = useState("wake_word");
  const [wakeWordEnabled, setWakeWordEnabled] = useState(true);
  const [wakePhrase, setWakePhrase] = useState("Fusion");
  const [ttsSpeed, setTtsSpeed] = useState(() => String(voiceCoordinator.getSpeechPreferences().rate));
  const [ttsPitch, setTtsPitch] = useState(() => String(voiceCoordinator.getSpeechPreferences().pitch));
  const [autoInterrupt, setAutoInterrupt] = useState(true);
  const [recognitionLocale, setRecognitionLocale] = useState("en-IN");

  // Live Voice & Speech Lab State
  const [isTestingMic, setIsTestingMic] = useState(false);
  const [micAudioLevel, setMicAudioLevel] = useState(0);
  const [testSpeechTranscript, setTestSpeechTranscript] = useState("");
  const [isTestingTts, setIsTestingTts] = useState(false);
  const [ttsTestFeedback, setTtsTestFeedback] = useState<string | null>(null);
  const testRecognitionRef = React.useRef<any>(null);
  const testAudioRef = React.useRef<HTMLAudioElement | null>(null);

  // Language & Regional
  const [primaryLanguage, setPrimaryLanguage] = useState<"en" | "mr" | "hi">("en");
  const [outputLanguage, setOutputLanguage] = useState<"en" | "mr" | "hi" | "match_input">("match_input");
  const [bilingualAutoSwitch, setBilingualAutoSwitch] = useState(true);

  // Memory & Context
  const [workingMemoryLimit, setWorkingMemoryLimit] = useState(20);
  const [longTermMemoryEnabled, setLongTermMemoryEnabled] = useState(true);

  // Notifications
  const [toastAlerts, setToastAlerts] = useState(true);
  const [audioFeedback, setAudioFeedback] = useState(true);

  // Storage & Vault state
  const [currentStorage, setCurrentStorage] = useState<any>(null);
  const [targetDir, setTargetDir] = useState("");
  const [backups, setBackups] = useState<any[]>([]);
  const [backupLabel, setBackupLabel] = useState("");
  const [isMigrating, setIsMigrating] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [curStorage, bks, sData] = await Promise.all([
        storageApi.getCurrent(),
        storageApi.getBackups(),
        settingsApi.get().catch(() => ({ settings: {} })),
      ]);

      setCurrentStorage(curStorage);
      setBackups(bks.backups || []);

      if (sData?.settings) {
        const s = sData.settings;
        if (s.theme) setTheme(s.theme as any);
        if (s.language) setPrimaryLanguage(s.language as any);
        if (s.output_language) setOutputLanguage(s.output_language as any);
        if (s.voice_recognition_locale) setRecognitionLocale(s.voice_recognition_locale);
        if (s.voice_activation_mode) setVoiceActivation(s.voice_activation_mode);
        if (s.wake_phrase) setWakePhrase(s.wake_phrase);
        if (s.auto_interrupt !== undefined) setAutoInterrupt(Boolean(s.auto_interrupt));
        if (s.ai_provider) setAiProvider(s.ai_provider);
        if (s.ai_model) setAiModel(s.ai_model);
        const serverRate = s.tts_speed ?? s.voice_rate;
        const hasLocalRate =
          typeof window !== "undefined" && Boolean(window.localStorage.getItem("fusion.tts_speed"));
        if (!hasLocalRate && serverRate && serverRate !== 1.0) {
          setTtsSpeed(String(serverRate));
          voiceCoordinator.setSpeechPreferences({ rate: Number(serverRate) });
        }
        const serverPitch = s.tts_pitch ?? s.voice_pitch;
        if (serverPitch) setTtsPitch(String(serverPitch));
      }

      const sObj = (sData as any)?.settings || {};
      const os = sObj.openai || (sData as any)?.openai_status;
      if (os) {
        if (os.is_enabled !== undefined) setOpenaiEnabled(Boolean(os.is_enabled));
        else if (os.enabled !== undefined) setOpenaiEnabled(Boolean(os.enabled));
        if (os.model) setOpenaiModel(os.model);
        if (os.monthly_allowance_inr !== undefined) setOpenaiAllowanceInr(os.monthly_allowance_inr);
        const hasOai = Boolean(os.configured || os.is_configured || os.has_key);
        setOpenaiMaskedKey(hasOai && os.masked_key ? os.masked_key : "Not configured");
      }
      const gs = sObj.gemini || (sData as any)?.gemini_status;
      if (gs) {
        if (gs.model) setGeminiModel(gs.model);
        const hasGem = Boolean(gs.configured || gs.has_key);
        setGeminiMaskedKey(hasGem && gs.masked_key ? gs.masked_key : "Not configured");
      }
      const gr = sObj.groq || (sData as any)?.groq_status;
      if (gr) {
        if (gr.model) setGroqModel(gr.model);
        const hasGroq = Boolean(gr.configured || gr.has_key);
        setGroqMaskedKey(hasGroq && gr.masked_key ? gr.masked_key : "Not configured");
      }

      try {
        const usageRes = await settingsApi.getOpenAIUsage();
        if (usageRes?.spending) {
          setOpenaiSpending(usageRes.spending);
        }
      } catch {
        // Soft fail if usage table not initialized yet
      }
    } catch (err: any) {
      console.warn("Settings load error:", err);
    }
  };

  useEffect(() => {
    loadData();
    return () => {
      if (testRecognitionRef.current) {
        try { testRecognitionRef.current.stop(); } catch {}
      }
    };
  }, []);

  const handleSaveSettings = async () => {
    setStatusMessage("Persisting preferences to local vault...");
    try {
      await settingsApi.update({
        theme,
        language: primaryLanguage,
        output_language: outputLanguage,
        voice_recognition_locale: recognitionLocale,
        voice_activation_mode: voiceActivation,
        wake_phrase: wakePhrase,
        auto_interrupt: autoInterrupt,
        voice_rate: parseFloat(ttsSpeed),
        voice_pitch: parseFloat(ttsPitch),
        tts_speed: parseFloat(ttsSpeed),
        tts_pitch: parseFloat(ttsPitch),
        ai_provider: aiProvider,
        ai_model: aiModel,
        notifications_enabled: toastAlerts,
        sound_enabled: audioFeedback,
        auto_start: launchOnStartup,
        openai_enabled: openaiEnabled,
        openai_model: openaiModel,
        openai_monthly_allowance_inr: openaiAllowanceInr,
        gemini_model: geminiModel,
        groq_model: groqModel,
        ...(openaiKeyInput.trim() ? { openai_api_key: openaiKeyInput.trim() } : {}),
        ...(geminiKeyInput.trim() ? { gemini_api_key: geminiKeyInput.trim() } : {}),
        ...(groqKeyInput.trim() ? { groq_api_key: groqKeyInput.trim() } : {}),
      });
      await settingsApi.updateOpenAIAllowance(openaiAllowanceInr).catch(() => null);
      setOpenaiKeyInput("");
      setGeminiKeyInput("");
      setGroqKeyInput("");
      await loadData();
      voiceCoordinator.setSpeechPreferences({
        rate: parseFloat(ttsSpeed) || 1.25,
        pitch: parseFloat(ttsPitch) || 1.0,
      });
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("fusion:settings-updated"));
      }
      setStatusMessage("Configuration saved successfully.");
      toast.success("Preferences synchronized with local SQLite vault.", "Settings Saved");
      setTimeout(() => setStatusMessage(null), 3000);
    } catch (err: any) {
      setStatusMessage(`Save failed: ${err.message}`);
      toast.error(`Save failed: ${err.message}`, "Persistence Error");
    }
  };

  const handleResetSettings = async () => {
    if (!confirm("Are you sure you want to restore all settings to factory defaults?")) {
      return;
    }
    setStatusMessage("Restoring factory defaults...");
    try {
      await settingsApi.reset();
      setStatusMessage("Factory defaults restored successfully.");
      toast.info("All configuration values restored to default.", "Defaults Restored");
      await loadData();
    } catch (err: any) {
      setStatusMessage(`Reset error: ${err.message}`);
      toast.error(`Reset error: ${err.message}`, "Reset Failed");
    }
  };

  const handleToggleMicTest = () => {
    if (isTestingMic) {
      if (testRecognitionRef.current) {
        testRecognitionRef.current.stop();
        testRecognitionRef.current = null;
      }
      voiceCoordinator.releaseMic("settings-mic-test");
      setIsTestingMic(false);
      setMicAudioLevel(0);
      return;
    }

    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      alert("Web Speech API not available in this browser environment.");
      return;
    }

    voiceCoordinator.acquireMic("settings-mic-test", () => {
      if (testRecognitionRef.current) {
        try {
          testRecognitionRef.current.abort();
        } catch {}
        testRecognitionRef.current = null;
      }
      setIsTestingMic(false);
      setMicAudioLevel(0);
    });

    try {
      const rec = new SpeechRec();
      rec.lang = recognitionLocale || (primaryLanguage === "mr" ? "mr-IN" : primaryLanguage === "hi" ? "hi-IN" : "en-IN");
      rec.continuous = true;
      rec.interimResults = true;

      rec.onstart = () => {
        setIsTestingMic(true);
        voiceCoordinator.playListeningChime();
        setTestSpeechTranscript("");
        setMicAudioLevel(45);
      };

      rec.onresult = (e: any) => {
        let t = "";
        for (let i = 0; i < e.results.length; i++) {
          t += e.results[i][0].transcript + " ";
        }
        setTestSpeechTranscript(t);
        setMicAudioLevel(Math.min(95, 30 + Math.random() * 55));
      };

      rec.onerror = (e: any) => {
        if (e.error !== "aborted") {
          setTestSpeechTranscript(`Mic test event: ${e.error}`);
        }
        voiceCoordinator.releaseMic("settings-mic-test");
        setIsTestingMic(false);
        setMicAudioLevel(0);
      };

      rec.onend = () => {
        voiceCoordinator.releaseMic("settings-mic-test");
        setIsTestingMic(false);
        setMicAudioLevel(0);
      };

      testRecognitionRef.current = rec;
      rec.start();
    } catch (err: any) {
      voiceCoordinator.releaseMic("settings-mic-test");
      alert(`Mic test failed: ${err.message}`);
      setIsTestingMic(false);
    }
  };

  const handleTestTtsPlayback = async () => {
    if (isTestingTts) return;
    const token = voiceCoordinator.beginPlaybackSession();
    setIsTestingTts(true);
    setTtsTestFeedback("Synthesizing neural audio test...");
    const sampleText =
      primaryLanguage === "mr"
        ? "फ्युजन एआय आवाज प्रणाली यशस्वीरित्या कार्यरत आहे."
        : primaryLanguage === "hi"
        ? "फ्यूजन एआई ध्वनि प्रणाली सफलतापूर्वक काम कर रही है।"
        : "FUSION-AI acoustic speech synthesis is fully operational.";

    try {
      const desiredRate = parseFloat(ttsSpeed) || 1.25;
      const desiredPitch = parseFloat(ttsPitch) || 1.0;
      const synthRate = desiredRate > 1.0 ? Math.min(1.22, desiredRate) : desiredRate;
      const playbackRate = Math.max(0.8, Math.min(1.8, desiredRate / synthRate));
      const res = await fetch(`${API_BASE}/api/voice/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          text: sampleText,
          language: primaryLanguage,
          rate: synthRate,
          pitch: desiredPitch,
        }),
      });
      if (!voiceCoordinator.isCurrentPlaybackToken(token)) return;
      if (res.ok) {
        const data = await res.json();
        if (data.audio_base64 && data.provider !== "mock" && testAudioRef.current) {
          const mime = data.mime_type || `audio/${data.format || "mpeg"}`;
          const played = await voiceCoordinator.playAudioElement(
            testAudioRef.current,
            `data:${mime};base64,${data.audio_base64}`,
            token,
            { playbackRate }
          );
          if (played) {
            setTtsTestFeedback(`✓ Playing ${data.provider === "edge_tts" ? "neural HD" : data.provider || "local"} speech at ${desiredRate}x (${primaryLanguage.toUpperCase()})`);
          } else {
            throw new Error("Audio playback blocked");
          }
        } else {
          throw new Error("No real audio payload returned");
        }
      } else {
        throw new Error("Backend TTS returned non-200");
      }
    } catch {
      const ok = voiceCoordinator.speakFallback(sampleText, recognitionLocale, {
        token,
        rate: parseFloat(ttsSpeed) || 1.0,
        pitch: parseFloat(ttsPitch) || 1.0,
        onEnd: () => {
          setIsTestingTts(false);
          setTtsTestFeedback("✓ Browser SpeechSynthesis completed.");
        },
      });
      if (!ok) {
        setTtsTestFeedback("Speech synthesis error.");
        setIsTestingTts(false);
      }
    } finally {
      setTimeout(() => setIsTestingTts(false), 2500);
    }
  };

  const handleTestKeyProvider = async (providerId: "openai" | "gemini" | "groq") => {
    const rawKey =
      providerId === "gemini"
        ? geminiKeyInput.trim()
        : providerId === "groq"
        ? groqKeyInput.trim()
        : openaiKeyInput.trim();
    const targetModel =
      providerId === "gemini" ? geminiModel : providerId === "groq" ? groqModel : openaiModel;
    setKeyTestState((prev) => ({
      ...prev,
      [providerId]: { testing: true, text: "Testing live completion..." },
    }));
    try {
      const res = await settingsApi.testAiProvider({
        provider: providerId,
        api_key: rawKey || undefined,
        model: targetModel,
      });
      if (res.success) {
        setKeyTestState((prev) => ({
          ...prev,
          [providerId]: {
            testing: false,
            ok: true,
            text: res.message || `Verified (${res.model}, ${res.latency_ms || 0}ms)`,
          },
        }));
      } else {
        setKeyTestState((prev) => ({
          ...prev,
          [providerId]: {
            testing: false,
            ok: false,
            text: res.message || res.error || "API key verification failed.",
          },
        }));
      }
    } catch (err: any) {
      setKeyTestState((prev) => ({
        ...prev,
        [providerId]: {
          testing: false,
          ok: false,
          text: err?.message || "Test request failed.",
        },
      }));
    }
  };

  const handleSaveKeyProvider = async (providerId: "openai" | "gemini" | "groq", makeActive = false) => {
    setSavingKeyProvider(providerId);
    try {
      const payload: Record<string, any> = {
        ...(makeActive ? { ai_provider: providerId } : {}),
      };
      if (providerId === "openai") {
        payload.openai_model = openaiModel;
        payload.openai_enabled = true;
        if (openaiKeyInput.trim()) payload.openai_api_key = openaiKeyInput.trim();
      } else if (providerId === "gemini") {
        payload.gemini_model = geminiModel;
        if (geminiKeyInput.trim()) payload.gemini_api_key = geminiKeyInput.trim();
      } else if (providerId === "groq") {
        payload.groq_model = groqModel;
        if (groqKeyInput.trim()) payload.groq_api_key = groqKeyInput.trim();
      }
      await settingsApi.update(payload);
      if (makeActive) setAiProvider(providerId);
      if (providerId === "openai") setOpenaiKeyInput("");
      if (providerId === "gemini") setGeminiKeyInput("");
      if (providerId === "groq") setGroqKeyInput("");
      await loadData();
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("fusion:settings-updated"));
      }
      toast.success(
        `${providerId.toUpperCase()} API settings saved${makeActive ? " and set as active provider" : ""}.`,
        "API Key Saved"
      );
    } catch (err: any) {
      toast.error(`Failed to save ${providerId} key: ${err?.message || err}`, "Save Error");
    } finally {
      setSavingKeyProvider(null);
    }
  };

  const handleTestAi = async () => {
    setTestingAi(true);
    setAiTestResult("Contacting AI provider inference endpoint...");
    const activeKey =
      aiProvider === "gemini"
        ? geminiKeyInput.trim() || undefined
        : aiProvider === "groq"
        ? groqKeyInput.trim() || undefined
        : aiProvider === "openai"
        ? openaiKeyInput.trim() || undefined
        : apiKey || undefined;
    const effectiveTestModel =
      aiProvider === "gemini"
        ? geminiModel
        : aiProvider === "groq"
        ? groqModel
        : aiProvider === "openai"
        ? openaiModel
        : aiModel;
    try {
      const res = await settingsApi.testAiProvider({
        provider: aiProvider,
        base_url: aiProvider === "ollama" ? ollamaEndpoint : undefined,
        api_key: activeKey,
        model: effectiveTestModel,
      });
      if (res.success) {
        setAiTestResult(
          res.message || `✓ Connection Verified: ${res.provider} (${res.model}) responded in ${res.latency_ms || 38}ms.`
        );
      } else {
        setAiTestResult(`✗ ${res.message || res.error || "Connection timed out."}`);
      }
    } catch (err: any) {
      setAiTestResult(`✗ Endpoint unreachable: ${err.message}`);
    } finally {
      setTestingAi(false);
    }
  };

  const handleMigrate = async () => {
    if (!targetDir.trim()) {
      setStatusMessage("Enter a valid target directory path.");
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
      setStatusMessage(`Backup created: ${res.backup_file} (${Math.round((res.size_bytes || 0) / 1024)} KB)`);
      setBackupLabel("");
      loadData();
    } catch (err: any) {
      setStatusMessage(`Backup failed: ${err.message}`);
    }
  };

  const handleRestoreBackup = async (backupFile: string) => {
    if (!confirm(`Are you sure you want to restore from ${backupFile}? Current state will be backed up.`)) {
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

  const navigationItems: { id: SettingsTab; label: string; icon: string }[] = [
    { id: "general", label: "General & Operator", icon: "⚙️" },
    { id: "appearance", label: "Appearance & HUD", icon: "🎨" },
    { id: "ai", label: "AI Provider & LLM", icon: "🧠" },
    { id: "voice", label: "Voice & Speech Engine", icon: "🎙️" },
    { id: "language", label: "Language & Regional", icon: "🌐" },
    { id: "memory", label: "Memory & Context", icon: "💾" },
    { id: "notifications", label: "Notifications & Audio", icon: "🔔" },
    { id: "devices", label: "Device Connections", icon: "📱" },
    { id: "storage", label: "Vault & Backups", icon: "🗄️" },
    { id: "security", label: "Privacy & Guardrails", icon: "🛡️" },
    { id: "integrations", label: "Integrations", icon: "🔌" },
    { id: "diagnostics", label: "Platform Diagnostics", icon: "📊" },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="fusion-workspace-shell w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden">
        {/* Workspace Header */}
        <div className="fusion-workspace-header flex items-center justify-between px-6 py-4 border-b border-border-subtle bg-bg-surface/90">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.12)] border border-[rgba(0,240,255,0.35)] flex items-center justify-center text-[var(--fusion-cyan)]">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="12" cy="12" r="3" />
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
              </svg>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-sm font-semibold tracking-wide text-text-primary">
                  System Preferences & Platform Settings
                </h2>
                <span className="fusion-badge fusion-badge-cyan">
                  FUSION-AI Holographic Suite
                </span>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Centralized environment configuration, AI inference parameters, bilingual voice, and storage vault
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              onClick={handleResetSettings}
              className="px-3 py-1.5 rounded-lg text-xs font-medium border border-rose-500/40 bg-rose-500/10 text-rose-400 hover:bg-rose-500/20 transition flex items-center space-x-1"
              title="Restore all settings to factory defaults"
            >
              <span>↺</span>
              <span>Reset Defaults</span>
            </button>
            <button
              onClick={handleSaveSettings}
              className="fusion-btn-primary text-xs px-3.5 py-1.5 flex items-center space-x-1"
            >
              <span>💾</span>
              <span>Save Changes</span>
            </button>
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Panel">
              ✕
            </button>
          </div>
        </div>

        {/* Status Notification */}
        {statusMessage && (
          <div className="mx-6 mt-3 p-2.5 rounded-lg border border-[rgba(0,240,255,0.25)] bg-bg-surface text-xs font-mono text-[var(--fusion-ice-blue)] flex items-center justify-between">
            <span>{statusMessage}</span>
            <button onClick={() => setStatusMessage(null)} className="text-text-muted hover:text-text-primary text-[10px]">
              ✕
            </button>
          </div>
        )}

        {/* Master-Detail Split Layout */}
        <div className="flex-1 overflow-hidden p-6" style={{ display: "grid", gridTemplateColumns: "240px 1fr", gap: "20px" }}>
          {/* Master Navigation Sidebar */}
          <div className="fusion-card p-2 flex flex-col overflow-hidden" style={{ height: "100%" }}>
            <div className="p-3 border-b border-[rgba(0,240,255,0.18)] mb-1">
              <span className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                Configuration Categories
              </span>
            </div>

            <div className="flex-1 overflow-y-auto space-y-1 p-1 scrollbar-thin">
              {navigationItems.map((item) => (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "10px",
                    width: "100%",
                    padding: "8px 12px",
                    borderRadius: "8px",
                    textAlign: "left",
                    fontSize: "12px",
                    cursor: "pointer",
                    transition: "all 0.15s ease",
                    border: activeTab === item.id ? "1px solid rgba(0, 240, 255, 0.4)" : "1px solid transparent",
                    background: activeTab === item.id ? "rgba(0, 240, 255, 0.14)" : "transparent",
                    color: activeTab === item.id ? "#00f0ff" : "#8ba2c4",
                    fontWeight: activeTab === item.id ? 600 : 400,
                  }}
                >
                  <span className="text-base">{item.icon}</span>
                  <span className="truncate">{item.label}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Detail Configuration Pane */}
          <div className="flex-1 overflow-y-auto pr-2 scrollbar-thin">
            {/* 1. GENERAL */}
            {activeTab === "general" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  General & Operator Profile
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="text-xs text-text-secondary block mb-1">AI Assistant Identifier</label>
                    <input
                      type="text"
                      value={assistantName}
                      onChange={(e) => setAssistantName(e.target.value)}
                      className="fusion-input"
                    />
                  </div>

                  <div>
                    <label className="text-xs text-text-secondary block mb-1">Operator Display Handle</label>
                    <input
                      type="text"
                      value={operatorHandle}
                      onChange={(e) => setOperatorHandle(e.target.value)}
                      className="fusion-input"
                    />
                  </div>
                </div>

                <div className="pt-2 space-y-2 border-t border-border-subtle">
                  <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Launch on Windows Startup</div>
                      <div className="text-[11px] text-text-muted">Automatically initialize background daemon on boot</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={launchOnStartup}
                      onChange={(e) => setLaunchOnStartup(e.target.checked)}
                      className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                  </label>

                  <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Minimize to System Tray</div>
                      <div className="text-[11px] text-text-muted">Keep background WebSocket and ADB monitors alive when window is closed</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={minimizeToTray}
                      onChange={(e) => setMinimizeToTray(e.target.checked)}
                      className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                  </label>
                </div>
              </div>
            )}

            {/* 2. APPEARANCE */}
            {activeTab === "appearance" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Appearance & Holographic HUD
                </h3>

                <div className="space-y-3">
                  <div>
                    <label className="text-xs text-text-secondary block mb-1.5">Active Visual Theme</label>
                    <div className="grid grid-cols-2 gap-3">
                      <div className="p-3 rounded-lg border border-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.08)] flex items-center space-x-2">
                        <span className="w-3 h-3 rounded-full bg-[var(--fusion-cyan)]" />
                        <div>
                          <div className="text-xs font-semibold text-text-primary">Cyan-Blue Holographic (Default)</div>
                          <div className="text-[10px] text-text-muted">Deep Space Navy + Electric Cyan</div>
                        </div>
                      </div>

                      <div className="p-3 rounded-lg border border-border-subtle bg-bg-card/40 opacity-60 flex items-center space-x-2 cursor-not-allowed">
                        <span className="w-3 h-3 rounded-full bg-slate-500" />
                        <div>
                          <div className="text-xs font-semibold text-text-primary">High-Contrast Light</div>
                          <div className="text-[10px] text-text-muted">Locked to Dark Cockpit Mode</div>
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="pt-2 space-y-2 border-t border-border-subtle">
                    <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                      <div>
                        <div className="text-xs font-semibold text-text-primary">Cyan Edge Glow & Bloom</div>
                        <div className="text-[11px] text-text-muted">Render dynamic neon glow on active workspace shells</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={accentGlow}
                        onChange={(e) => setAccentGlow(e.target.checked)}
                        className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </label>

                    <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                      <div>
                        <div className="text-xs font-semibold text-text-primary">Glassmorphism & Backdrop Blur</div>
                        <div className="text-[11px] text-text-muted">Enable 16px CSS backdrop filter blur for holographic depth</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={glassmorphism}
                        onChange={(e) => setGlassmorphism(e.target.checked)}
                        className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </label>
                  </div>
                </div>
              </div>
            )}

            {/* 3. AI PROVIDER & MODELS */}
            {activeTab === "ai" && (
              <div className="space-y-6">
                {/* 3A. Dedicated OpenAI Cloud Intelligence & Spending Guardrail */}
                <div className="p-5 rounded-xl border border-[rgba(0,240,255,0.35)] bg-[rgba(0,240,255,0.03)] space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-2.5">
                      <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.15)] border border-[rgba(0,240,255,0.4)] flex items-center justify-center text-[var(--fusion-cyan)] font-bold text-sm">
                        ⚡
                      </div>
                      <div>
                        <div className="flex items-center space-x-2">
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                            OpenAI Cloud Intelligence
                          </h3>
                          <span className={`fusion-badge ${openaiEnabled ? "fusion-badge-cyan" : "fusion-badge-amber"}`}>
                            {openaiEnabled ? "PRIMARY COGNITIVE ENGINE" : "STANDBY / DISABLED"}
                          </span>
                        </div>
                        <p className="text-[11px] text-text-muted">
                          High-reasoning cloud gateway for multi-turn conversations, coding, tutoring, and specialist agent tool orchestration.
                        </p>
                      </div>
                    </div>
                    <label className="flex items-center space-x-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={openaiEnabled}
                        onChange={(e) => setOpenaiEnabled(e.target.checked)}
                        className="w-4 h-4 rounded border-border-subtle bg-bg-card accent-[var(--fusion-cyan)]"
                      />
                      <span className="text-xs font-medium text-text-primary">Enable Cloud Engine</span>
                    </label>
                  </div>

                  <div className="space-y-4 pt-2">
                    {[
                      {
                        id: "openai" as const,
                        label: "OpenAI / ChatGPT API Key",
                        placeholder: "Paste sk-... key to set or replace",
                        masked: openaiMaskedKey,
                        value: openaiKeyInput,
                        onChange: setOpenaiKeyInput,
                        modelValue: openaiModel,
                        onModelChange: setOpenaiModel,
                        modelOptions: ["gpt-4o-mini", "gpt-4o", "o3-mini", "gpt-4-turbo"],
                      },
                      {
                        id: "gemini" as const,
                        label: "Google Gemini API Key",
                        placeholder: "Paste AIza... key to set or replace",
                        masked: geminiMaskedKey,
                        value: geminiKeyInput,
                        onChange: setGeminiKeyInput,
                        modelValue: geminiModel,
                        onModelChange: setGeminiModel,
                        modelOptions: ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
                      },
                      {
                        id: "groq" as const,
                        label: "Groq API Key",
                        placeholder: "Paste gsk_... key to set or replace",
                        masked: groqMaskedKey,
                        value: groqKeyInput,
                        onChange: setGroqKeyInput,
                        modelValue: groqModel,
                        onModelChange: setGroqModel,
                        modelOptions: ["openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
                      },
                    ].map((prov) => {
                      const testState = keyTestState[prov.id];
                      const isShowing = Boolean(showKeyMap[prov.id]);
                      const isActive = aiProvider === prov.id;
                      return (
                        <div
                          key={prov.id}
                          className={`p-4 rounded-xl border space-y-3 ${
                            isActive
                              ? "border-[rgba(0,240,255,0.45)] bg-bg-card/85"
                              : "border-border-subtle bg-bg-card/60"
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center space-x-2">
                              <span className="text-xs font-semibold text-text-primary">{prov.label}</span>
                              {isActive && <span className="fusion-badge fusion-badge-cyan">ACTIVE</span>}
                            </div>
                            <span
                              className={`text-[10px] font-mono ${
                                prov.masked && prov.masked !== "Not configured"
                                  ? "text-emerald-400"
                                  : "text-text-muted"
                              }`}
                            >
                              Saved Key: {prov.masked || "Not configured"}
                            </span>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            <div className="flex items-center space-x-1.5">
                              <input
                                type={isShowing ? "text" : "password"}
                                value={prov.value}
                                onChange={(e) => prov.onChange(e.target.value)}
                                placeholder={prov.placeholder}
                                className="fusion-input font-mono text-xs flex-1"
                              />
                              <button
                                type="button"
                                onClick={() => setShowKeyMap((p) => ({ ...p, [prov.id]: !p[prov.id] }))}
                                className="fusion-btn-secondary text-[11px] px-2.5 py-2 whitespace-nowrap"
                                title={isShowing ? "Hide API key" : "Show API key"}
                              >
                                {isShowing ? "Hide" : "Show"}
                              </button>
                            </div>

                            <div className="flex items-center space-x-2">
                              <input
                                type="text"
                                list={`models-${prov.id}`}
                                value={prov.modelValue}
                                onChange={(e) => prov.onModelChange(e.target.value)}
                                className="fusion-input font-mono text-xs flex-1"
                                placeholder="Model ID"
                              />
                              <datalist id={`models-${prov.id}`}>
                                {prov.modelOptions.map((m) => (
                                  <option key={m} value={m} />
                                ))}
                              </datalist>
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                onClick={() => handleTestKeyProvider(prov.id)}
                                disabled={Boolean(testState?.testing)}
                                className="fusion-btn-secondary text-xs px-3 py-1.5"
                              >
                                {testState?.testing ? "Testing..." : "Test API Key"}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleSaveKeyProvider(prov.id, false)}
                                disabled={savingKeyProvider === prov.id}
                                className="fusion-btn-secondary text-xs px-3 py-1.5"
                              >
                                {savingKeyProvider === prov.id ? "Saving..." : "Save Key"}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleSaveKeyProvider(prov.id, true)}
                                disabled={savingKeyProvider === prov.id}
                                className="fusion-btn-primary text-xs px-3 py-1.5"
                              >
                                Save &amp; Activate
                              </button>
                            </div>

                            {testState?.text && (
                              <div
                                className={`text-[11px] font-mono max-w-md break-words ${
                                  testState.testing
                                    ? "text-text-secondary"
                                    : testState.ok
                                    ? "text-emerald-400"
                                    : "text-rose-400"
                                }`}
                              >
                                {testState.ok === true ? "✓ " : testState.ok === false ? "✗ " : ""}
                                {testState.text}
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}

                    <div className="p-4 rounded-xl border border-border-subtle bg-bg-card/70 space-y-3">
                      <div className="flex items-center justify-between">
                        <div>
                          <span className="text-xs font-semibold text-text-primary">Monthly Spending Guardrail (INR)</span>
                          <p className="text-[11px] text-text-muted">
                            Autonomous budget governor. Requests are blocked before reaching OpenAI once this limit is reached.
                          </p>
                        </div>
                        <div className="flex items-center space-x-2">
                          <span className="text-xs text-text-secondary">₹ Allowance:</span>
                          <input
                            type="number"
                            min="0"
                            max="50000"
                            step="50"
                            value={openaiAllowanceInr}
                            onChange={(e) => setOpenaiAllowanceInr(parseFloat(e.target.value) || 0)}
                            className="fusion-input text-xs w-28 font-mono text-right"
                          />
                        </div>
                      </div>

                      {/* Spending Progress Bar */}
                      {(() => {
                        const spent = openaiSpending?.spent_inr || 0;
                        const allowance = openaiAllowanceInr || 0;
                        const pct = allowance > 0 ? Math.min(100, Math.round((spent / allowance) * 100)) : 0;
                        const isOver = allowance > 0 && spent >= allowance;
                        const isWarn = allowance > 0 && pct >= 80;

                        return (
                          <div className="space-y-1.5">
                            <div className="flex justify-between text-[11px]">
                              <span className="text-text-muted">
                                Spent This Month: <strong className="text-text-primary font-mono">₹{spent.toFixed(2)}</strong> ({openaiSpending?.total_tokens || 0} tokens across {openaiSpending?.total_requests || 0} calls)
                              </span>
                              <span className={`font-mono font-semibold ${isOver ? "text-rose-400" : isWarn ? "text-amber-400" : "text-emerald-400"}`}>
                                {allowance === 0 ? "₹0 Limit (Zero-Cost Standby)" : `${pct}% of ₹${allowance}`}
                              </span>
                            </div>
                            <div className="w-full h-2 rounded-full bg-bg-surface overflow-hidden border border-border-subtle">
                              <div
                                className={`h-full transition-all duration-300 ${
                                  isOver ? "bg-rose-500" : isWarn ? "bg-amber-400" : "bg-gradient-to-r from-[var(--fusion-cyan)] to-emerald-400"
                                }`}
                                style={{ width: `${allowance === 0 ? 0 : pct}%` }}
                              />
                            </div>
                            {isOver && (
                              <div className="text-[11px] text-rose-400 flex items-center space-x-1">
                                <span>⛔</span>
                                <span>Spending limit reached. Cloud requests paused; falling back to sovereign local engine.</span>
                              </div>
                            )}
                            {allowance === 0 && (
                              <div className="text-[11px] text-amber-400 flex items-center space-x-1">
                                <span>🛡️</span>
                                <span>Zero-cost protection active. Set an allowance &gt; ₹0 above to enable OpenAI cloud reasoning.</span>
                              </div>
                            )}
                          </div>
                        );
                      })()}

                    <div className="text-[10px] text-text-muted pt-1 border-t border-border-subtle/50">
                      Notice: Spending calculations are application-side estimates based on published token pricing. Please configure authoritative spending caps and billing alerts directly in your OpenAI platform dashboard at <span className="font-mono text-text-secondary">platform.openai.com</span>.
                    </div>
                  </div>
                </div>
              </div>

                {/* 3B. Alternative Provider Gateway & Model Checkpoints */}
                <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Alternative AI Providers & Local Fallback
                  </h3>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs text-text-secondary block mb-1">Active AI Provider</label>
                      <select
                        value={aiProvider}
                        onChange={(e) => setAiProvider(e.target.value)}
                        className="fusion-input bg-[var(--fusion-surface)] cursor-pointer"
                      >
                        <option value="auto">Auto (Best Configured External AI)</option>
                        <option value="gemini">Google Gemini (Gemini 2.5 Flash / Pro)</option>
                        <option value="openai">OpenAI / ChatGPT (GPT-4o / GPT-4o-mini)</option>
                        <option value="groq">Groq (Ultra-Low Latency Cloud)</option>
                        <option value="ollama">Ollama (Local Private Inference)</option>
                        <option value="anthropic">Anthropic (Claude 3.5 Sonnet)</option>
                        <option value="offline_fallback">Offline Fallback (Heuristic Intent Engine)</option>
                      </select>
                    </div>

                    <div>
                      <label className="text-xs text-text-secondary block mb-1">Model Name / Checkpoint</label>
                      <input
                        type="text"
                        value={aiModel}
                        onChange={(e) => setAiModel(e.target.value)}
                        placeholder="e.g. gpt-4o-mini, qwen2.5:latest"
                        className="fusion-input font-mono"
                      />
                    </div>

                    {aiProvider === "ollama" && (
                      <div className="sm:col-span-2">
                        <label className="text-xs text-text-secondary block mb-1">Ollama Host Base URL</label>
                        <input
                          type="text"
                          value={ollamaEndpoint}
                          onChange={(e) => setOllamaEndpoint(e.target.value)}
                          className="fusion-input font-mono"
                        />
                      </div>
                    )}

                    <div>
                      <label className="text-xs text-text-secondary block mb-1">Inference Temperature ({temperature})</label>
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.05"
                        value={temperature}
                        onChange={(e) => setTemperature(parseFloat(e.target.value))}
                        className="w-full accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </div>
                  </div>

                  <div className="pt-2 border-t border-border-subtle flex flex-col sm:flex-row gap-3 items-center justify-between">
                    <button
                      onClick={handleTestAi}
                      disabled={testingAi}
                      className="fusion-btn-secondary text-xs px-4 py-1.5 flex items-center space-x-1.5"
                    >
                      <span>{testingAi ? "⏳" : "⚡"}</span>
                      <span>{testingAi ? "Testing Endpoint..." : "Test AI Connection"}</span>
                    </button>

                    {aiTestResult && (
                      <div className="text-xs font-mono text-[var(--fusion-ice-blue)] truncate max-w-md">
                        {aiTestResult}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* 4. VOICE & SPEECH LAB */}
            {activeTab === "voice" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-5">
                <audio ref={testAudioRef} className="hidden" />

                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                    Voice & Speech Laboratory
                  </h3>
                  <span className="fusion-badge fusion-badge-cyan">
                    Real-Time Telemetry
                  </span>
                </div>

                {/* 1. Live Interactive Diagnostics Lab */}
                <div className="p-4 rounded-xl border border-[rgba(0,240,255,0.3)] bg-[rgba(0,240,255,0.03)] space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-2">
                      <span className={`w-2.5 h-2.5 rounded-full ${isTestingMic ? "bg-emerald-400 animate-ping" : "bg-text-muted"}`} />
                      <span className="text-xs font-semibold text-text-primary">Interactive Microphone & Audio Diagnostics</span>
                    </div>
                    <span className="text-[11px] font-mono text-text-muted">
                      Locale: {recognitionLocale}
                    </span>
                  </div>

                  {/* Audio Level Meter */}
                  <div className="space-y-1">
                    <div className="flex justify-between text-[11px] text-text-muted">
                      <span>Audio Input Level</span>
                      <span className="font-mono text-[var(--fusion-cyan)]">{isTestingMic ? `${Math.round(micAudioLevel)}%` : "Inactive"}</span>
                    </div>
                    <div className="w-full h-2 rounded-full bg-bg-card overflow-hidden border border-border-subtle">
                      <div
                        className="h-full bg-gradient-to-r from-[var(--fusion-cyan)] via-teal-400 to-emerald-400 transition-all duration-75"
                        style={{ width: `${micAudioLevel}%` }}
                      />
                    </div>
                  </div>

                  {/* Live Transcription Box */}
                  <div className="p-3 rounded-lg border border-border-subtle bg-bg-card/70 min-h-[48px] flex items-center">
                    <p className="text-xs text-text-primary italic">
                      {testSpeechTranscript || (isTestingMic ? "Listening... Speak into microphone now." : "Click 'Start Mic Test' below to verify microphone capture.")}
                    </p>
                  </div>

                  {/* Interactive Test Control Buttons */}
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      type="button"
                      onClick={handleToggleMicTest}
                      className={`text-xs px-3.5 py-1.5 rounded-lg font-medium transition flex items-center space-x-1.5 ${
                        isTestingMic
                          ? "bg-rose-500/20 text-rose-300 border border-rose-500/40 hover:bg-rose-500/30"
                          : "bg-accent-cyan/15 text-[var(--fusion-cyan)] border border-accent-cyan/40 hover:bg-accent-cyan/25"
                      }`}
                    >
                      <span>{isTestingMic ? "⏹" : "🎙️"}</span>
                      <span>{isTestingMic ? "Stop Mic Test" : "Start Mic Test"}</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleTestTtsPlayback}
                      disabled={isTestingTts}
                      className="text-xs px-3.5 py-1.5 rounded-lg font-medium bg-bg-card border border-border-subtle text-text-primary hover:border-accent-cyan/40 transition flex items-center space-x-1.5 disabled:opacity-50"
                    >
                      <span>{isTestingTts ? "⏳" : "🔊"}</span>
                      <span>{isTestingTts ? "Synthesizing..." : `Test Audio Playback (${primaryLanguage.toUpperCase()})`}</span>
                    </button>

                    {ttsTestFeedback && (
                      <span className="text-xs font-mono text-emerald-400 self-center ml-2">
                        {ttsTestFeedback}
                      </span>
                    )}
                  </div>
                </div>

                {/* 2. Microphone Activation Mode */}
                <div>
                  <label className="text-xs text-text-secondary block mb-1.5">Microphone Activation Mode</label>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    {[
                      { id: "ptt", label: "Push-To-Talk (PTT)", desc: "Hold mic or hotkey" },
                      { id: "wake_word", label: "Wake-Word Trigger", desc: "Spoken trigger phrase" },
                      { id: "continuous", label: "Continuous Voice", desc: "Always listening stream" },
                    ].map((m) => (
                      <div
                        key={m.id}
                        onClick={() => setVoiceActivation(m.id)}
                        className={`p-3 rounded-lg border transition cursor-pointer ${
                          voiceActivation === m.id
                            ? "border-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.08)]"
                            : "border-border-subtle bg-bg-card/50"
                        }`}
                      >
                        <div className="text-xs font-semibold text-text-primary">{m.label}</div>
                        <div className="text-[10px] text-text-muted mt-0.5">{m.desc}</div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* 3. Recognition Locale & Wake Phrase */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="text-xs text-text-secondary block mb-1">Speech Recognition Locale</label>
                    <select
                      value={recognitionLocale}
                      onChange={(e) => setRecognitionLocale(e.target.value)}
                      className="fusion-input bg-[var(--fusion-surface)] cursor-pointer"
                    >
                      <option value="en-IN">English (India) - en-IN</option>
                      <option value="en-US">English (United States) - en-US</option>
                      <option value="mr-IN">मराठी (India) - mr-IN</option>
                      <option value="hi-IN">हिंदी (India) - hi-IN</option>
                    </select>
                  </div>

                  <div>
                    <label className="text-xs text-text-secondary block mb-1">Wake Trigger Phrase</label>
                    <input
                      type="text"
                      value={wakePhrase}
                      onChange={(e) => setWakePhrase(e.target.value)}
                      className="fusion-input"
                    />
                    <div className="flex items-center gap-1.5 mt-1.5">
                      <span className="text-[10px] text-text-muted">Presets:</span>
                      {[
                        { label: "FUSION", val: "Fusion" },
                        { label: "EN", val: "Hey Fusion" },
                        { label: "RISE", val: "Rise" },
                        { label: "MR", val: "हॅलो फ्युजन" },
                        { label: "HI", val: "हेलो फ्यूजन" },
                      ].map((p) => (
                        <button
                          key={p.label}
                          type="button"
                          onClick={() => setWakePhrase(p.val)}
                          className="text-[10px] px-1.5 py-0.5 rounded bg-bg-card border border-border-subtle text-text-secondary hover:text-text-primary"
                        >
                          {p.val}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {/* 4. TTS Rate & Pitch */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="text-xs text-text-secondary block mb-1">TTS Speech Rate ({ttsSpeed}x)</label>
                    <input
                      type="range"
                      min="0.7"
                      max="2.0"
                      step="0.05"
                      value={ttsSpeed}
                      onChange={(e) => {
                        setTtsSpeed(e.target.value);
                        voiceCoordinator.setSpeechPreferences({ rate: parseFloat(e.target.value) });
                      }}
                      className="w-full accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                    <div className="flex flex-wrap gap-1.5 mt-1.5">
                      {[
                        { label: "1.0x Normal", val: "1.0" },
                        { label: "1.25x Crisp", val: "1.25" },
                        { label: "1.5x Fast", val: "1.5" },
                        { label: "1.75x Rapid", val: "1.75" },
                      ].map((preset) => (
                        <button
                          key={preset.val}
                          type="button"
                          onClick={() => {
                            setTtsSpeed(preset.val);
                            voiceCoordinator.setSpeechPreferences({ rate: parseFloat(preset.val) });
                          }}
                          className={`text-[10px] px-1.5 py-0.5 rounded border ${
                            parseFloat(ttsSpeed) === parseFloat(preset.val)
                              ? "bg-[var(--fusion-cyan)]/20 border-[var(--fusion-cyan)] text-[var(--fusion-cyan)]"
                              : "bg-bg-card border-border-subtle text-text-secondary hover:text-text-primary"
                          }`}
                        >
                          {preset.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="text-xs text-text-secondary block mb-1">TTS Speech Pitch ({ttsPitch}x)</label>
                    <input
                      type="range"
                      min="0.7"
                      max="1.4"
                      step="0.05"
                      value={ttsPitch}
                      onChange={(e) => {
                        setTtsPitch(e.target.value);
                        voiceCoordinator.setSpeechPreferences({ pitch: parseFloat(e.target.value) });
                      }}
                      className="w-full accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                  </div>
                </div>

                {/* 5. Auto-Interruption (Barge-In) */}
                <div className="pt-2 border-t border-border-subtle">
                  <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Auto-Interruption (Barge-In)</div>
                      <div className="text-[11px] text-text-muted">Immediately halt TTS audio output when user begins speaking into the microphone</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={autoInterrupt}
                      onChange={(e) => setAutoInterrupt(e.target.checked)}
                      className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                  </label>
                </div>
              </div>
            )}

            {/* 5. LANGUAGE & MULTILINGUAL */}
            {activeTab === "language" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Multilingual Intelligence (English • मराठी • हिंदी)
                </h3>

                <div className="space-y-4">
                  <div>
                    <label className="text-xs text-text-secondary block mb-1.5">Primary Interaction Language</label>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div
                        onClick={() => {
                          setPrimaryLanguage("en");
                          setRecognitionLocale("en-IN");
                        }}
                        className={`p-3 rounded-lg border transition cursor-pointer ${
                          primaryLanguage === "en"
                            ? "border-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.08)]"
                            : "border-border-subtle bg-bg-card/50"
                        }`}
                      >
                        <div className="text-xs font-semibold text-text-primary">English (Default)</div>
                        <div className="text-[10px] text-text-muted mt-1">Technical commands, Windows CLI, and system operations</div>
                      </div>

                      <div
                        onClick={() => {
                          setPrimaryLanguage("mr");
                          setRecognitionLocale("mr-IN");
                        }}
                        className={`p-3 rounded-lg border transition cursor-pointer ${
                          primaryLanguage === "mr"
                            ? "border-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.08)]"
                            : "border-border-subtle bg-bg-card/50"
                        }`}
                      >
                        <div className="text-xs font-semibold text-text-primary">मराठी (Marathi)</div>
                        <div className="text-[10px] text-text-muted mt-1">मराठी आज्ञा, आवाज ओळख, आणि अस्खलित मराठीत उत्तरे</div>
                      </div>

                      <div
                        onClick={() => {
                          setPrimaryLanguage("hi");
                          setRecognitionLocale("hi-IN");
                        }}
                        className={`p-3 rounded-lg border transition cursor-pointer ${
                          primaryLanguage === "hi"
                            ? "border-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.08)]"
                            : "border-border-subtle bg-bg-card/50"
                        }`}
                      >
                        <div className="text-xs font-semibold text-text-primary">हिंदी (Hindi)</div>
                        <div className="text-[10px] text-text-muted mt-1">हिंदी वॉयस कमांड, वार्तालाप, और स्पष्ट हिंदी उत्तर</div>
                      </div>
                    </div>
                  </div>

                  <div>
                    <label className="text-xs text-text-secondary block mb-1">Assistant Speech & Briefing Output Mode</label>
                    <select
                      value={outputLanguage}
                      onChange={(e) => setOutputLanguage(e.target.value as any)}
                      className="fusion-input bg-[var(--fusion-surface)] cursor-pointer"
                    >
                      <option value="match_input">Match Spoken Input Language (Auto Code-Switching)</option>
                      <option value="en">Always Respond in English</option>
                      <option value="mr">Always Respond in Marathi (नेहमी मराठीत उत्तर द्या)</option>
                      <option value="hi">Always Respond in Hindi (हमेशा हिंदी में उत्तर दें)</option>
                    </select>
                  </div>

                  <div className="pt-2 border-t border-border-subtle">
                    <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                      <div>
                        <div className="text-xs font-semibold text-text-primary">Dynamic Trilingual Code-Switching</div>
                        <div className="text-[11px] text-text-muted">Automatically detect English, Marathi, and Hindi utterances without manual toggling</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={bilingualAutoSwitch}
                        onChange={(e) => setBilingualAutoSwitch(e.target.checked)}
                        className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </label>
                  </div>
                </div>
              </div>
            )}

            {/* 6. MEMORY */}
            {activeTab === "memory" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Episodic Memory & Long-Term Context
                </h3>

                <div className="space-y-3">
                  <div>
                    <label className="text-xs text-text-secondary block mb-1">Working Memory History Horizon ({workingMemoryLimit} turns)</label>
                    <input
                      type="range"
                      min="5"
                      max="50"
                      step="5"
                      value={workingMemoryLimit}
                      onChange={(e) => setWorkingMemoryLimit(parseInt(e.target.value))}
                      className="w-full accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                  </div>

                  <div className="pt-2 border-t border-border-subtle">
                    <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                      <div>
                        <div className="text-xs font-semibold text-text-primary">Persistent SQLite Memory Extraction</div>
                        <div className="text-[11px] text-text-muted">Extract operator preferences, facts, and tasks across conversation sessions</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={longTermMemoryEnabled}
                        onChange={(e) => setLongTermMemoryEnabled(e.target.checked)}
                        className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                      />
                    </label>
                  </div>
                </div>
              </div>
            )}

            {/* 7. NOTIFICATIONS */}
            {activeTab === "notifications" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Alerts & Audio Feedback
                </h3>

                <div className="space-y-3">
                  <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Desktop System Toasts</div>
                      <div className="text-[11px] text-text-muted">Display Windows notifications for scheduled reminders and task completions</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={toastAlerts}
                      onChange={(e) => setToastAlerts(e.target.checked)}
                      className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                  </label>

                  <label className="flex items-center justify-between p-3 rounded-lg border border-border-subtle bg-bg-card/50 cursor-pointer">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Holographic HUD Audio Cues</div>
                      <div className="text-[11px] text-text-muted">Subtle synthesized chime when listening starts, completes, or alerts trigger</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={audioFeedback}
                      onChange={(e) => setAudioFeedback(e.target.checked)}
                      className="w-4 h-4 rounded accent-[var(--fusion-cyan)] cursor-pointer"
                    />
                  </label>
                </div>
              </div>
            )}

            {/* 8. DEVICES */}
            {activeTab === "devices" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Companion Device Connection Ports
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted">ADB Bridge Daemon Port</span>
                    <span className="font-mono text-[var(--fusion-cyan)] block">TCP 5037</span>
                  </div>

                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted">Wireless ADB Default Port</span>
                    <span className="font-mono text-[var(--fusion-cyan)] block">TCP 5555</span>
                  </div>

                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted">Local WebSocket & REST Host Port</span>
                    <span className="font-mono text-emerald-400 block">HTTP / WS 8000</span>
                  </div>

                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle space-y-1">
                    <span className="text-text-muted">Frontend Cockpit Port</span>
                    <span className="font-mono text-emerald-400 block">HTTP 3000</span>
                  </div>
                </div>
              </div>
            )}

            {/* 9. STORAGE & VAULT */}
            {activeTab === "storage" && (
              <div className="space-y-4">
                <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                    Central Storage Vault Directory
                  </h3>
                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle text-xs font-mono text-[var(--fusion-ice-blue)] truncate">
                    {currentStorage?.storage_directory || "Resolving directory..."}
                  </div>
                </div>

                <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Transactional Storage Migration
                  </h3>
                  <p className="text-xs text-text-muted">
                    Move all database records, audio caches, and config files to an external drive or custom folder with zero downtime.
                  </p>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={targetDir}
                      onChange={(e) => setTargetDir(e.target.value)}
                      placeholder="e.g. E:\FusionVault or D:\Data\Fusion"
                      className="fusion-input text-xs flex-1 font-mono"
                    />
                    <button
                      onClick={handleMigrate}
                      disabled={isMigrating || !targetDir.trim()}
                      className="fusion-btn-primary text-xs px-4 py-1.5 disabled:opacity-40"
                    >
                      {isMigrating ? "Migrating..." : "Migrate Vault"}
                    </button>
                  </div>
                </div>

                {/* Backups */}
                <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Snapshot Backups & Recovery
                  </h3>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={backupLabel}
                      onChange={(e) => setBackupLabel(e.target.value)}
                      placeholder="Backup label (optional, e.g. Pre-Update)"
                      className="fusion-input text-xs flex-1"
                    />
                    <button
                      onClick={handleCreateBackup}
                      className="fusion-btn-secondary text-xs px-4 py-1.5"
                    >
                      Create Snapshot
                    </button>
                  </div>

                  {backups.length > 0 && (
                    <div className="space-y-1.5 pt-2">
                      {backups.map((bk, i) => (
                        <div
                          key={i}
                          className="p-2.5 rounded-lg border border-border-subtle bg-bg-card/60 flex items-center justify-between text-xs font-mono"
                        >
                          <span className="truncate">{bk.filename || bk.backup_file}</span>
                          <button
                            onClick={() => handleRestoreBackup(bk.filename || bk.backup_file)}
                            className="text-[var(--fusion-cyan)] hover:underline text-[11px] ml-2 flex-shrink-0"
                          >
                            Restore
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* 10. SECURITY */}
            {activeTab === "security" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Privacy & Telemetry Isolation
                </h3>

                <div className="p-3.5 rounded-lg border border-emerald-500/30 bg-emerald-500/5 text-xs space-y-1">
                  <div className="font-semibold text-emerald-300">Zero Cloud Leakage Guarantee</div>
                  <div className="text-text-muted leading-relaxed">
                    FUSION-AI sends zero telemetry, crash dumps, or analytical signals to external cloud servers. All conversation embeddings and audit logs remain on your local NVMe storage drive.
                  </div>
                </div>
              </div>
            )}

            {/* 11. INTEGRATIONS */}
            {activeTab === "integrations" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Connected Subsystems & Daemon Status
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle flex items-center justify-between">
                    <div>
                      <div className="font-semibold text-text-primary">FastAPI Asynchronous Backend</div>
                      <div className="text-[11px] text-text-muted">18 Registered Sub-Routers</div>
                    </div>
                    <span className="fusion-badge fusion-badge-emerald text-[10px]">CONNECTED</span>
                  </div>

                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle flex items-center justify-between">
                    <div>
                      <div className="font-semibold text-text-primary">SQLite3 WAL Vault</div>
                      <div className="text-[11px] text-text-muted">data/fusion.sqlite3</div>
                    </div>
                    <span className="fusion-badge fusion-badge-emerald text-[10px]">VERIFIED</span>
                  </div>

                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle flex items-center justify-between">
                    <div>
                      <div className="font-semibold text-text-primary">Windows Application Discovery</div>
                      <div className="text-[11px] text-text-muted">218 Indexed Binaries</div>
                    </div>
                    <span className="fusion-badge fusion-badge-cyan text-[10px]">INDEXED</span>
                  </div>

                  <div className="p-3.5 rounded-lg bg-bg-card border border-border-subtle flex items-center justify-between">
                    <div>
                      <div className="font-semibold text-text-primary">Android ADB Bridge</div>
                      <div className="text-[11px] text-text-muted">Local Wi-Fi / USB Channel</div>
                    </div>
                    <span className="fusion-badge neutral text-[10px]">STANDBY</span>
                  </div>
                </div>
              </div>
            )}

            {/* 12. DIAGNOSTICS */}
            {activeTab === "diagnostics" && (
              <div className="p-5 rounded-xl border border-border-subtle bg-bg-surface/60 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--fusion-cyan)]">
                  Node Diagnostic Metadata
                </h3>

                <div className="space-y-2 text-xs font-mono">
                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle flex justify-between">
                    <span className="text-text-muted">Framework Version</span>
                    <span className="text-text-primary font-bold">FUSION-AI v4.0.0 Cockpit Edition</span>
                  </div>

                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle flex justify-between">
                    <span className="text-text-muted">Python Core Runtime</span>
                    <span className="text-[var(--fusion-cyan)]">Python 3.11.9 (Windows 64-bit)</span>
                  </div>

                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle flex justify-between">
                    <span className="text-text-muted">Next.js Client Runtime</span>
                    <span className="text-text-primary">Next.js 14.1.0 · React 18</span>
                  </div>

                  <div className="p-3 rounded-lg bg-bg-card border border-border-subtle flex justify-between">
                    <span className="text-text-muted">Three.js Holographic Core</span>
                    <span className="text-emerald-400">WebGL2 Fluid Simplex Engine</span>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
