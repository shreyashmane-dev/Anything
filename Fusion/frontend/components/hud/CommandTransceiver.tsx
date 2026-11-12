"use client";

import React, { useState, useRef, useEffect, useCallback } from "react";
import { agentsApi, voiceApi, settingsApi, tasksApi } from "@/lib/fusionApi";
import type { CoreActivity } from "@/lib/three/FusionCoreEngine";
import { audioVisualizer } from "@/lib/audio/FusionAudioVisualizer";
import { BorderBeam } from "@/components/ui/BorderBeam";
import SpokenTextOverlay from "@/components/hud/SpokenTextOverlay";
import VoiceDiagnosticsModal from "@/components/hud/VoiceDiagnosticsModal";
import { wakeWordEngine, type WakeDetectionMode } from "@/lib/audio/WakeWordEngine";
import { voiceCoordinator } from "@/lib/audio/VoiceCoordinator";

export type VoiceActivationMode = "ptt" | "continuous" | "wakeword";

export interface ExecutionStepSummary {
  step: number;
  action: string;
  success: boolean;
  verified?: boolean;
  elapsedMs?: number;
}

export interface WebSourceLink {
  title: string;
  url: string;
  snippet?: string;
  domain?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: number;
  status?: "pending" | "success" | "error";
  agent?: string;
  steps?: ExecutionStepSummary[];
  screenshotDataUrl?: string;
  activeWindow?: string;
  screenResolution?: string;
  webResults?: WebSourceLink[];
}

interface CommandTransceiverProps {
  language: "en" | "mr" | "hi";
  onActivityChange: (act: CoreActivity) => void;
  onAudioLevelChange?: (level: number) => void;
  onLanguageDetected?: (lang: "en" | "mr" | "hi") => void;
  onLanguageChange?: (lang: "en" | "mr" | "hi") => void;
}

export default function CommandTransceiver({
  language,
  onActivityChange,
  onAudioLevelChange,
  onLanguageDetected,
  onLanguageChange,
}: CommandTransceiverProps) {
  // Input & Transcription state
  const [inputText, setInputText] = useState("");
  const [isInterim, setIsInterim] = useState(false);
  const [interimSpokenText, setInterimSpokenText] = useState("");
  const [finalSpokenText, setFinalSpokenText] = useState("");
  const [showDiagnostics, setShowDiagnostics] = useState(false);
  const baseTextRef = useRef("");

  // Communication & Activity state
  const [isProcessing, setIsProcessing] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [isPlayingSpeech, setIsPlayingSpeech] = useState(false);
  const [voiceMode, setVoiceMode] = useState<VoiceActivationMode>("wakeword");
  const [wakeDetectionMode, setWakeDetectionMode] = useState<WakeDetectionMode>("unavailable");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [pendingConfirmation, setPendingConfirmation] = useState<{
    taskId: string;
    stepNumber: number;
    action: string;
    parameters: Record<string, any>;
    prompt: string;
  } | null>(null);

  // Audio & Hardware refs
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const activeMediaStreamRef = useRef<MediaStream | null>(null);
  const speechTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const silenceCommitTimerRef = useRef<NodeJS.Timeout | null>(null);
  const latestInterimRef = useRef<string>("");
  const recognitionLocaleRef = useRef<string>("");
  const recognitionRef = useRef<any>(null);
  const sessionCounterRef = useRef(0);
  const isExplicitStopRef = useRef(false);
  const continuousSessionRef = useRef(false);
  const voiceModeRef = useRef<VoiceActivationMode>("wakeword");
  const isProcessingRef = useRef(false);
  const startListeningRef = useRef<() => Promise<void> | void>(() => {});
  const dispatchInstructionRef = useRef<(instructionText: string) => Promise<void> | void>(() => {});
  const conversationIdRef = useRef<string | undefined>(undefined);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    voiceModeRef.current = voiceMode;
  }, [voiceMode]);

  useEffect(() => {
    isProcessingRef.current = isProcessing;
  }, [isProcessing]);

  // Auto-scroll chat history when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isProcessing]);

  // Adjust textarea height dynamically
  const adjustTextareaHeight = useCallback(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      const newHeight = Math.min(textareaRef.current.scrollHeight, 120);
      textareaRef.current.style.height = `${Math.max(newHeight, 38)}px`;
    }
  }, []);

  useEffect(() => {
    adjustTextareaHeight();
  }, [inputText, adjustTextareaHeight]);

  // Sync initial settings on mount & listen for settings panel changes
  useEffect(() => {
    try {
      const savedConv = localStorage.getItem("fusion_active_conversation_id");
      if (savedConv) conversationIdRef.current = savedConv;
      const localMode = localStorage.getItem("fusion_voice_mode");
      if (localMode === "ptt" || localMode === "continuous" || localMode === "wakeword") {
        setVoiceMode(localMode);
      }
    } catch {}

    const syncVoiceSettings = () => {
      settingsApi
        .get()
        .then((res) => {
          const settingsObj = res?.settings;
          if (!settingsObj) return;
          if (typeof settingsObj.wake_phrase === "string" && settingsObj.wake_phrase.trim()) {
            wakeWordEngine.setWakePhrase(settingsObj.wake_phrase);
          } else {
            wakeWordEngine.setWakePhrase("Fusion");
          }
          if (typeof settingsObj.voice_recognition_locale === "string" && settingsObj.voice_recognition_locale.trim()) {
            recognitionLocaleRef.current = settingsObj.voice_recognition_locale.trim();
            wakeWordEngine.setConfig({ locale: recognitionLocaleRef.current });
          }

          const rawMode = settingsObj.voice_activation_mode;
          if (!rawMode) return;
          const normalized = rawMode === "wake_word" ? "wakeword" : rawMode;
          if (normalized === "wakeword" || normalized === "continuous") {
            setVoiceMode(normalized);
            try {
              localStorage.setItem("fusion_voice_mode", normalized);
            } catch {}
          } else if (normalized === "ptt") {
            // Only honor "ptt" from DB if user explicitly saved it locally; otherwise keep hands-free "wakeword" ('Fusion') active
            let explicitLocal: string | null = null;
            try {
              explicitLocal = localStorage.getItem("fusion_voice_mode");
            } catch {}
            if (explicitLocal === "ptt") {
              setVoiceMode("ptt");
            }
          }
        })
        .catch(() => {});
    };
    syncVoiceSettings();
    window.addEventListener("fusion:settings-updated", syncVoiceSettings);
    return () => window.removeEventListener("fusion:settings-updated", syncVoiceSettings);
  }, []);

  const clearSilenceCommitTimer = useCallback(() => {
    if (silenceCommitTimerRef.current) {
      clearTimeout(silenceCommitTimerRef.current);
      silenceCommitTimerRef.current = null;
    }
    latestInterimRef.current = "";
  }, []);

  const pauseRecognitionForSpeech = useCallback(() => {
    // Pause STT temporarily while TTS speaks so FUSION never hears its own voice echo
    sessionCounterRef.current += 1;
    clearSilenceCommitTimer();
    setIsListening(false);
    setIsInterim(false);
    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch {}
      recognitionRef.current = null;
    }
    voiceCoordinator.releaseMic("command-transceiver");
  }, [clearSilenceCommitTimer]);

  const stopAudioPlayback = useCallback(() => {
    if (speechTimeoutRef.current) {
      clearTimeout(speechTimeoutRef.current);
      speechTimeoutRef.current = null;
    }
    voiceCoordinator.stopAllAudio();
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current.src = "";
    }
    setIsPlayingSpeech(false);
    onActivityChange("idle");
    onAudioLevelChange?.(0.0);
  }, [onActivityChange, onAudioLevelChange]);

  const stopListening = useCallback(() => {
    isExplicitStopRef.current = true;
    continuousSessionRef.current = false;
    clearSilenceCommitTimer();
    setIsListening(false);
    setIsInterim(false);

    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch {}
      recognitionRef.current = null;
    }

    if (activeMediaStreamRef.current) {
      activeMediaStreamRef.current.getTracks().forEach((t) => t.stop());
      activeMediaStreamRef.current = null;
    }
    audioVisualizer?.detachMediaStream();
    voiceCoordinator.releaseMic("command-transceiver");
    onActivityChange("idle");
    if (voiceModeRef.current === "wakeword") {
      setTimeout(() => wakeWordEngine.resumeListening(), 150);
    }
  }, [onActivityChange]);

  const speakReplyText = useCallback(
    async (replyText: string) => {
      if (!replyText) return;
      pauseRecognitionForSpeech();
      const token = voiceCoordinator.beginPlaybackSession();
      onActivityChange("speaking");
      setIsPlayingSpeech(true);

      const finishSpeech = () => {
        if (!voiceCoordinator.isCurrentPlaybackToken(token)) return;
        if (speechTimeoutRef.current) {
          clearTimeout(speechTimeoutRef.current);
          speechTimeoutRef.current = null;
        }
        setIsPlayingSpeech(false);
        onActivityChange("idle");
        if (!isExplicitStopRef.current && (continuousSessionRef.current || voiceModeRef.current === "continuous")) {
          setTimeout(() => {
            if (!isExplicitStopRef.current && (continuousSessionRef.current || voiceModeRef.current === "continuous")) {
              startListeningRef.current();
            }
          }, 140);
        } else if (voiceModeRef.current === "wakeword" && !isExplicitStopRef.current) {
          wakeWordEngine.resumeListening();
        }
      };

      // Safety fallback so continuous/wakeword listening never stays stuck waiting on blocked browser audio
      if (speechTimeoutRef.current) clearTimeout(speechTimeoutRef.current);
      speechTimeoutRef.current = setTimeout(finishSpeech, 45000);

      await voiceCoordinator.speakChunked({
        text: replyText,
        language,
        audioEl: audioRef.current,
        token,
        synthesize: (req) => voiceApi.synthesizeSpeech(req),
        onEnd: finishSpeech,
      });
    },
    [language, onActivityChange, pauseRecognitionForSpeech]
  );

  const dispatchInstruction = useCallback(
    async (instructionText: string) => {
      const trimmed = instructionText.trim();
      if (!trimmed || isProcessingRef.current) return;

      isProcessingRef.current = true;
      stopAudioPlayback();
      setPendingConfirmation(null);
      if (voiceModeRef.current === "wakeword") {
        wakeWordEngine.notifyProcessing();
      }
      setIsProcessing(true);
      onActivityChange("thinking");

      // Append user message
      const userMsg: ChatMessage = {
        id: `user-${Date.now()}`,
        role: "user",
        text: trimmed,
        timestamp: Date.now(),
      };
      setMessages((prev) => [...prev, userMsg]);

      // Clear input and base text
      setInputText("");
      baseTextRef.current = "";
      setIsInterim(false);

      try {
        // Send directive to multi-agent commander with persistent conversation memory
        const response = await agentsApi.sendCommand({
          instruction: trimmed,
          language,
          conversation_id: conversationIdRef.current,
        });

        if (response.conversation_id) {
          conversationIdRef.current = response.conversation_id;
          try {
            localStorage.setItem("fusion_active_conversation_id", response.conversation_id);
          } catch {}
        }

        const replyText =
          response.response_text ||
          "Directive executed successfully.";

        if (response.requires_confirmation && response.pending_step && response.task_id) {
          setPendingConfirmation({
            taskId: response.task_id,
            stepNumber: response.pending_step.step_number ?? 1,
            action: response.pending_step.action || "",
            parameters: response.pending_step.parameters || {},
            prompt: response.confirmation_prompt || replyText,
          });
        }

        const rawSteps: any[] = Array.isArray((response as any).step_results) ? (response as any).step_results : [];
        const parsedSteps: ExecutionStepSummary[] = rawSteps
          .filter((s) => s?.specialist !== "QualityVerificationSpecialist")
          .map((s, idx) => ({
            step: Number(s?.step ?? idx + 1),
            action: String(s?.action || "action"),
            success: Boolean(s?.success),
            verified: s?.verification_status === "VERIFIED",
            elapsedMs:
              typeof s?.data?.elapsed_ms === "number"
                ? Math.round(s.data.elapsed_ms)
                : typeof s?.execution_time_ms === "number"
                ? Math.round(s.execution_time_ms)
                : undefined,
          }));

        const screenStep = rawSteps.find((s) => typeof s?.data?.screenshot_data_url === "string" && s.data.screenshot_data_url);
        const screenData = screenStep?.data || null;
        const webStep = rawSteps.find((s) => Array.isArray(s?.data?.results) && s.data.results.length > 0);
        const webResults: WebSourceLink[] | undefined = webStep?.data?.results
          ? webStep.data.results.slice(0, 5).map((r: any) => ({
              title: String(r?.title || r?.url || "Source"),
              url: String(r?.url || ""),
              snippet: r?.snippet ? String(r.snippet) : undefined,
              domain: r?.domain ? String(r.domain) : undefined,
            }))
          : undefined;

        const assistantMsg: ChatMessage = {
          id: `assistant-${Date.now()}`,
          role: "assistant",
          text: replyText,
          timestamp: Date.now(),
          agent: response.primary_specialist,
          status: response.status === "failed" ? "error" : "success",
          steps: parsedSteps.length > 0 ? parsedSteps : undefined,
          screenshotDataUrl: screenData?.screenshot_data_url || undefined,
          activeWindow: screenData?.active_window || undefined,
          screenResolution: screenData?.width ? `${screenData.width}x${screenData.height}` : undefined,
          webResults,
        };
        setMessages((prev) => [...prev, assistantMsg]);

        if (voiceModeRef.current === "wakeword") {
          wakeWordEngine.notifyResponding();
        }
        isProcessingRef.current = false;
        setIsProcessing(false);
        await speakReplyText(replyText);
      } catch (err: any) {
        const errMsgText = `Unable to complete directive: ${err.message || err}`;
        const errorMsg: ChatMessage = {
          id: `error-${Date.now()}`,
          role: "assistant",
          text: errMsgText,
          timestamp: Date.now(),
          status: "error",
        };
        setMessages((prev) => [...prev, errorMsg]);
        isProcessingRef.current = false;
        setIsProcessing(false);
        onActivityChange("error");
        await speakReplyText(errMsgText);
      }
    },
    [language, onActivityChange, stopAudioPlayback, speakReplyText]
  );

  const handleConfirmAction = useCallback(
    async (confirmed: boolean) => {
      if (!pendingConfirmation || isProcessing) return;
      const pending = pendingConfirmation;
      setPendingConfirmation(null);
      setIsProcessing(true);
      onActivityChange("thinking");
      try {
        const res = await tasksApi.confirmStep(
          pending.taskId,
          pending.stepNumber,
          confirmed,
          pending.action,
          pending.parameters
        );
        const text =
          res?.response ||
          (confirmed ? `Confirmed action '${pending.action}'.` : `Cancelled action '${pending.action}'.`);
        setMessages((prev) => [
          ...prev,
          {
            id: `confirm-${Date.now()}`,
            role: "assistant",
            text,
            timestamp: Date.now(),
            status: res?.status === "failed" ? "error" : "success",
          },
        ]);
        await speakReplyText(text);
      } catch (err: any) {
        setErrorMessage(err?.message || "Failed to submit action confirmation.");
        onActivityChange("idle");
      } finally {
        setIsProcessing(false);
      }
    },
    [pendingConfirmation, isProcessing, onActivityChange, speakReplyText]
  );

  const startListening = useCallback(async () => {
    // Acquire exclusive microphone ownership (automatically pauses wake-word or diagnostics listeners)
    voiceCoordinator.acquireMic("command-transceiver", () => {
      stopListening();
    });

    // If assistant is currently speaking, barge in immediately
    stopAudioPlayback();
    clearSilenceCommitTimer();
    isExplicitStopRef.current = false;
    baseTextRef.current = "";
    setInputText("");
    sessionCounterRef.current += 1;
    const currentSession = sessionCounterRef.current;
    setInterimSpokenText("");

    if (typeof window !== "undefined" && ("webkitSpeechRecognition" in window || "SpeechRecognition" in window)) {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {}
        recognitionRef.current = null;
      }

      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      const rec = new SpeechRecognition();
      recognitionRef.current = rec;

      const isActiveContinuous = voiceModeRef.current === "continuous" || continuousSessionRef.current;
      const resolvedLocale =
        language === "mr"
          ? "mr-IN"
          : language === "hi"
          ? "hi-IN"
          : recognitionLocaleRef.current || "en-IN";
      rec.lang = resolvedLocale;
      rec.continuous = isActiveContinuous;
      rec.interimResults = true; // Stream interim text into composer
      rec.maxAlternatives = 1;

      const stripWakeWords = (text: string) =>
        text
          .replace(
            /^(?:hey\s+rise|arise|rise|hey\s+fusion|hello\s+fusion|ok(?:ay)?\s+fusion|fusion|राइज|राइज़|हॅलो\s+फ्युजन|हे\s+फ्युजन|फ्युजन|हेलो\s+फ्यूजन|हे\s+फ्यूजन|फ्यूजन)[\s,!?:.\-]*/i,
            ""
          )
          .trim();

      const commitSpokenText = (rawText: string) => {
        const cleanFinal = rawText.trim();
        if (!cleanFinal) return;
        clearSilenceCommitTimer();
        setInterimSpokenText("");
        setFinalSpokenText(cleanFinal);
        setIsInterim(false);

        const strippedCmd = stripWakeWords(cleanFinal);
        if (voiceModeRef.current === "continuous" || continuousSessionRef.current) {
          baseTextRef.current = "";
          setInputText("");

          const lowerCmd = strippedCmd.toLowerCase();
          if (/^(?:stop listening|go to sleep|sleep mode|standby|mute mic|cancel listening)$/i.test(lowerCmd)) {
            continuousSessionRef.current = false;
            stopListening();
            speakReplyText(
              voiceModeRef.current === "wakeword"
                ? "Standing by. Say 'fusion' whenever you need me."
                : "Stopped continuous listening."
            );
            return;
          }

          if (strippedCmd.length >= 2 && !isProcessingRef.current) {
            pauseRecognitionForSpeech();
            dispatchInstructionRef.current(strippedCmd);
          }
        } else {
          const currentBase = baseTextRef.current;
          const updated = currentBase ? `${currentBase.trim()} ${cleanFinal}` : cleanFinal;
          baseTextRef.current = updated;
          setInputText(updated);
        }
      };

      rec.onstart = () => {
        if (sessionCounterRef.current !== currentSession) return;
        setIsListening(true);
        setErrorMessage(null);
        onActivityChange("listening");
        voiceCoordinator.playListeningChime();
      };

      // Note: STT is paused during TTS in speakReplyText so speaker echo never cancels replies.
      rec.onspeechstart = () => {};
      rec.onsoundstart = () => {};

      rec.onresult = (evt: any) => {
        if (sessionCounterRef.current !== currentSession) return;

        let interimTranscript = "";
        let finalTranscript = "";

        for (let i = evt.resultIndex; i < evt.results.length; ++i) {
          const item = evt.results[i];
          if (item.isFinal) {
            finalTranscript += item[0].transcript;
          } else {
            interimTranscript += item[0].transcript;
          }
        }

        if (finalTranscript) {
          commitSpokenText(finalTranscript);
        } else if (interimTranscript) {
          const cleanInterim = interimTranscript.trim();
          setInterimSpokenText(interimTranscript);
          setIsInterim(true);
          const currentBase = baseTextRef.current;
          const preview = currentBase
            ? `${currentBase.trim()} ${cleanInterim}`
            : cleanInterim;
          setInputText(preview);

          // Fast silence-commit: don't wait 3-5 seconds for Chrome Web Speech isFinal
          latestInterimRef.current = cleanInterim;
          if (silenceCommitTimerRef.current) clearTimeout(silenceCommitTimerRef.current);
          const strippedLen = stripWakeWords(cleanInterim).length;
          if (strippedLen >= 2) {
            silenceCommitTimerRef.current = setTimeout(() => {
              if (sessionCounterRef.current !== currentSession) return;
              const pending = latestInterimRef.current;
              if (!pending || isProcessingRef.current) return;
              const isHandsFree = voiceModeRef.current === "continuous" || continuousSessionRef.current;
              commitSpokenText(pending);
              if (!isHandsFree) {
                stopListening();
              }
            }, 850);
          }
        }
      };

      rec.onerror = (evt: any) => {
        if (sessionCounterRef.current !== currentSession) return;
        const errType = evt?.error || "unknown";
        if (errType === "aborted") return;

        if (errType === "not-allowed" || errType === "permission-denied") {
          setErrorMessage("Microphone permission denied. Please allow microphone access in your browser.");
          stopListening();
        } else if (errType !== "no-speech") {
          setErrorMessage(`Voice recognition: ${errType}`);
          stopListening();
        }
      };

      rec.onend = () => {
        if (sessionCounterRef.current !== currentSession) return;
        clearSilenceCommitTimer();
        setIsListening(false);
        setIsInterim(false);
        voiceCoordinator.releaseMic("command-transceiver");
        if (!isExplicitStopRef.current && (continuousSessionRef.current || voiceModeRef.current === "continuous") && !isProcessingRef.current) {
          // Keep continuous session alive cleanly across browser silence timeouts
          setTimeout(() => {
            if (!isExplicitStopRef.current && (continuousSessionRef.current || voiceModeRef.current === "continuous") && !isProcessingRef.current) {
              startListeningRef.current();
            }
          }, 120);
          return;
        }
        onActivityChange("idle");
        if (voiceModeRef.current === "wakeword" && !isExplicitStopRef.current && !isProcessingRef.current && !isPlayingSpeech) {
          wakeWordEngine.resumeListening();
        }
      };

      // Start SpeechRecognition immediately without stalling on getUserMedia hardware re-open
      try {
        rec.start();
      } catch (err: any) {
        console.warn("Speech recognition start failed:", err);
      }

      // Attach visualizer mic stream asynchronously in background
      if (!activeMediaStreamRef.current && typeof navigator !== "undefined" && navigator.mediaDevices?.getUserMedia) {
        navigator.mediaDevices
          .getUserMedia({ audio: true })
          .then((stream) => {
            if (sessionCounterRef.current !== currentSession) {
              stream.getTracks().forEach((t) => t.stop());
              return;
            }
            activeMediaStreamRef.current = stream;
            audioVisualizer?.attachMediaStream(stream);
          })
          .catch((err: any) => {
            console.warn("Hardware microphone stream unavailable for visualizer:", err);
          });
      }
    } else {
      voiceCoordinator.releaseMic("command-transceiver");
      setErrorMessage("Web Speech Recognition is unavailable in this browser. Type a command or open Voice Diagnostics for VAD fallback status.");
    }
  }, [language, onActivityChange, stopAudioPlayback, stopListening, pauseRecognitionForSpeech, clearSilenceCommitTimer, speakReplyText, isPlayingSpeech]);

  useEffect(() => {
    startListeningRef.current = startListening;
  }, [startListening]);

  useEffect(() => {
    dispatchInstructionRef.current = dispatchInstruction;
  }, [dispatchInstruction]);

  const toggleMic = useCallback(() => {
    if (isPlayingSpeech) {
      stopAudioPlayback();
      if (voiceModeRef.current === "continuous" || voiceModeRef.current === "wakeword") {
        continuousSessionRef.current = true;
      }
      startListening();
      return;
    }
    if (isListening || continuousSessionRef.current) {
      stopListening();
    } else {
      if (voiceModeRef.current === "continuous" || voiceModeRef.current === "wakeword") {
        continuousSessionRef.current = true;
      }
      startListening();
    }
  }, [isPlayingSpeech, isListening, startListening, stopListening, stopAudioPlayback]);

  // Sovereign Wake-Word Engine Lifecycle
  useEffect(() => {
    const unsub = wakeWordEngine.subscribe((_state, _detail, mode) => {
      if (mode) setWakeDetectionMode(mode);
    });

    if (voiceMode === "wakeword") {
      wakeWordEngine.setLanguage(language);
      wakeWordEngine.onWake((kw, inlineCmd) => {
        console.log("Sovereign wake-word triggered:", kw, inlineCmd || "");
        continuousSessionRef.current = true;
        isExplicitStopRef.current = false;
        baseTextRef.current = "";
        setInputText("");
        if (inlineCmd && inlineCmd.trim()) {
          dispatchInstructionRef.current(inlineCmd.trim());
        } else {
          startListeningRef.current();
        }
      });
      if (!continuousSessionRef.current) {
        wakeWordEngine.start().catch(() => {});
      }
    } else {
      wakeWordEngine.stop();
      setWakeDetectionMode("unavailable");
    }
    return () => {
      unsub();
      wakeWordEngine.stop();
    };
  }, [voiceMode, language]);

  // Bind to Holographic Core Click via custom event "fusion:toggle-mic"
  useEffect(() => {
    const handleCoreToggle = () => {
      toggleMic();
    };
    window.addEventListener("fusion:toggle-mic", handleCoreToggle);
    return () => {
      window.removeEventListener("fusion:toggle-mic", handleCoreToggle);
    };
  }, [toggleMic]);

  // Keyboard shortcut: Press V to toggle mic, Escape to stop
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const activeTag = (document.activeElement?.tagName || "").toLowerCase();
      const isInputFocused = activeTag === "input" || activeTag === "textarea";

      if (e.key.toLowerCase() === "v" && !isInputFocused && !e.ctrlKey && !e.altKey && !e.metaKey) {
        e.preventDefault();
        toggleMic();
      } else if (e.key === "Escape") {
        if (isPlayingSpeech) stopAudioPlayback();
        if (isListening) stopListening();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [toggleMic, isPlayingSpeech, isListening, stopAudioPlayback, stopListening]);

  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const val = e.target.value;
    setInputText(val);
    baseTextRef.current = val;
    setIsInterim(false);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isListening) stopListening();
    dispatchInstruction(inputText);
  };

  const handleTextareaKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (isListening) stopListening();
      dispatchInstruction(inputText);
    }
  };

  const starterPrompts = [
    { label: "Look at my screen", cmd: "What is on my screen?" },
    { label: "Play YouTube", cmd: "Play lofi beats on youtube" },
    { label: "Search the web", cmd: "Search web for latest AI breakthroughs" },
    { label: "List windows", cmd: "List open windows" },
    { label: "Read clipboard", cmd: "What is in my clipboard?" },
    { label: "Notepad + Paint", cmd: "Open notepad and write a poem then open paint and draw a house" },
  ];

  return (
    <div
      style={{
        position: "fixed",
        bottom: 24,
        left: "50%",
        transform: "translateX(-50%)",
        width: "100%",
        maxWidth: "768px",
        zIndex: 40,
        padding: "0 16px",
        display: "flex",
        flexDirection: "column",
        gap: "12px",
        pointerEvents: "auto",
      }}
    >
      <audio ref={audioRef} style={{ display: "none" }} />

      {/* ── CONVERSATION HISTORY AREA ── */}
      {messages.length > 0 && (
        <div
          style={{
            maxHeight: "38vh",
            overflowY: "auto",
            display: "flex",
            flexDirection: "column",
            gap: "10px",
            padding: "14px 18px",
            background: "rgba(7, 18, 36, 0.88)",
            border: "1px solid rgba(0, 240, 255, 0.22)",
            borderRadius: "16px",
            backdropFilter: "blur(16px)",
            boxShadow: "0 8px 32px rgba(3, 7, 18, 0.8)",
          }}
          className="scrollbar-thin"
        >
          {messages.map((msg) => (
            <div
              key={msg.id}
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: msg.role === "user" ? "flex-end" : "flex-start",
              }}
            >
              <div
                style={{
                  maxWidth: "85%",
                  padding: "10px 14px",
                  borderRadius: msg.role === "user" ? "14px 14px 2px 14px" : "14px 14px 14px 2px",
                  background:
                    msg.role === "user"
                      ? "linear-gradient(135deg, rgba(2, 132, 199, 0.28) 0%, rgba(0, 240, 255, 0.15) 100%)"
                      : "rgba(11, 23, 44, 0.9)",
                  border:
                    msg.role === "user"
                      ? "1px solid rgba(0, 240, 255, 0.35)"
                      : "1px solid rgba(0, 240, 255, 0.18)",
                  color: msg.role === "user" ? "#f0f6fc" : "#e2e8f0",
                  fontSize: "13px",
                  lineHeight: "1.5",
                  boxShadow: "0 2px 8px rgba(0, 0, 0, 0.3)",
                }}
              >
                {msg.role === "assistant" && (
                  <div
                    style={{
                      fontSize: "10.5px",
                      fontFamily: "monospace",
                      color: "var(--fusion-cyan)",
                      marginBottom: "4px",
                      display: "flex",
                      alignItems: "center",
                      gap: "6px",
                    }}
                  >
                    <span
                      style={{
                        width: 6,
                        height: 6,
                        borderRadius: "50%",
                        background: "var(--fusion-cyan)",
                        boxShadow: "0 0 6px var(--fusion-cyan)",
                      }}
                    />
                    <span>{msg.agent ? `${msg.agent.toUpperCase()} SPECIALIST` : "FUSION-AI COMMANDER"}</span>
                  </div>
                )}
                <div>{msg.text}</div>

                {/* Screen Vision Live Preview Card */}
                {msg.screenshotDataUrl && (
                  <div
                    style={{
                      marginTop: "10px",
                      borderRadius: "10px",
                      overflow: "hidden",
                      border: "1px solid rgba(0, 240, 255, 0.3)",
                      background: "rgba(3, 7, 18, 0.85)",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        padding: "5px 9px",
                        fontSize: "10px",
                        fontFamily: "monospace",
                        color: "var(--fusion-cyan)",
                        borderBottom: "1px solid rgba(0, 240, 255, 0.16)",
                      }}
                    >
                      <span>SCREEN VISION · {msg.activeWindow || "Desktop"}</span>
                      {msg.screenResolution && <span style={{ color: "#94a3b8" }}>{msg.screenResolution}</span>}
                    </div>
                    <img
                      src={msg.screenshotDataUrl}
                      alt="Captured desktop screen"
                      style={{ width: "100%", maxHeight: "200px", objectFit: "cover", display: "block" }}
                    />
                  </div>
                )}

                {/* Clickable Web / YouTube Source Links */}
                {msg.webResults && msg.webResults.length > 0 && (
                  <div
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: "5px",
                      marginTop: "8px",
                    }}
                  >
                    {msg.webResults.map((src, wIdx) => (
                      <a
                        key={`${msg.id}-web-${wIdx}`}
                        href={src.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{
                          display: "flex",
                          flexDirection: "column",
                          gap: "2px",
                          padding: "6px 9px",
                          borderRadius: "8px",
                          background: "rgba(0, 240, 255, 0.06)",
                          border: "1px solid rgba(0, 240, 255, 0.22)",
                          textDecoration: "none",
                          color: "#e2e8f0",
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
                          <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--fusion-cyan)" }}>
                            {src.title}
                          </span>
                          {src.domain && (
                            <span style={{ fontSize: "9px", fontFamily: "monospace", color: "#94a3b8" }}>
                              {src.domain}
                            </span>
                          )}
                        </div>
                        {src.snippet && (
                          <span style={{ fontSize: "10.5px", color: "#cbd5e1", lineHeight: 1.35 }}>
                            {src.snippet.slice(0, 140)}
                          </span>
                        )}
                      </a>
                    ))}
                  </div>
                )}

                {/* Live Execution Timeline Step Strip */}
                {msg.steps && msg.steps.length > 0 && (
                  <div
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      gap: "6px",
                      marginTop: "8px",
                      paddingTop: "8px",
                      borderTop: "1px solid rgba(0, 240, 255, 0.14)",
                    }}
                  >
                    {msg.steps.map((st, sIdx) => {
                      const actionLabel = st.action
                        .replace("type_in_app", "NOTEPAD WRITE")
                        .replace("draw_in_paint", "PAINT DRAW")
                        .replace("inspect_screen", "SCREEN VISION")
                        .replace("media_control", "MEDIA CONTROL")
                        .replace("window_control", "WINDOW CONTROL")
                        .replace("clipboard_control", "CLIPBOARD")
                        .replace("play_youtube", "YOUTUBE PLAY")
                        .replace("web_search", "WEB SEARCH")
                        .replace("open_app", "OPEN APP")
                        .replace("open_url", "BROWSER URL")
                        .replace(/_/g, " ")
                        .toUpperCase();
                      return (
                        <span
                          key={`${msg.id}-stp-${sIdx}`}
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: "5px",
                            fontSize: "10px",
                            fontFamily: "monospace",
                            padding: "2px 7px",
                            borderRadius: "6px",
                            background: st.success ? "rgba(16, 185, 129, 0.12)" : "rgba(239, 68, 68, 0.12)",
                            border: st.success
                              ? "1px solid rgba(16, 185, 129, 0.35)"
                              : "1px solid rgba(239, 68, 68, 0.35)",
                            color: st.success ? "#6ee7b7" : "#fca5a5",
                          }}
                        >
                          <span>{st.success ? "✓" : "✕"}</span>
                          <span>{actionLabel}</span>
                          {st.verified && <span style={{ color: "#34d399" }}>· VERIFIED</span>}
                          {typeof st.elapsedMs === "number" && (
                            <span style={{ color: "#94a3b8" }}>{st.elapsedMs}ms</span>
                          )}
                        </span>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ))}

          {isProcessing && (
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "10px",
                padding: "8px 12px",
                borderRadius: "10px",
                background: "rgba(0, 240, 255, 0.06)",
                border: "1px solid rgba(0, 240, 255, 0.2)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                <div className="w-4 h-4 rounded-full border-2 border-[var(--fusion-cyan)] border-t-transparent animate-spin" />
                <span style={{ fontSize: "12px", color: "var(--fusion-cyan)", fontWeight: 500 }}>
                  Executing live pipeline...
                </span>
              </div>
              <div style={{ display: "flex", gap: "6px", fontSize: "10px", fontFamily: "monospace", color: "#94a3b8" }}>
                <span style={{ color: "#34d399" }}>● INTENT</span>
                <span>→</span>
                <span style={{ color: "var(--fusion-cyan)" }}>◐ ACTION</span>
                <span>→</span>
                <span>○ VERIFY</span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      )}

      {/* ── WELCOME & STARTER CHIPS (WHEN EMPTY) ── */}
      {messages.length === 0 && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "center",
            gap: "8px",
            marginBottom: "4px",
          }}
        >
          {starterPrompts.map((p, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => {
                setInputText(p.cmd);
                baseTextRef.current = p.cmd;
                dispatchInstruction(p.cmd);
              }}
              style={{
                fontSize: "11px",
                padding: "6px 12px",
                borderRadius: "20px",
                background: "rgba(7, 18, 36, 0.75)",
                border: "1px solid rgba(0, 240, 255, 0.2)",
                color: "#8ba2c4",
                cursor: "pointer",
                transition: "all 0.15s ease",
                backdropFilter: "blur(8px)",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = "var(--fusion-cyan)";
                e.currentTarget.style.color = "#f0f6fc";
                e.currentTarget.style.boxShadow = "0 0 10px rgba(0, 240, 255, 0.25)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = "rgba(0, 240, 255, 0.2)";
                e.currentTarget.style.color = "#8ba2c4";
                e.currentTarget.style.boxShadow = "none";
              }}
            >
              {p.label}
            </button>
          ))}
        </div>
      )}

      {/* Operator Confirmation Gate */}
      {pendingConfirmation && (
        <div className="p-2.5 rounded-lg border border-amber-400/50 bg-amber-950/75 text-xs text-amber-100 flex items-center justify-between gap-3">
          <div className="flex flex-col gap-0.5">
            <span className="font-semibold text-amber-300">
              Confirmation Required ({pendingConfirmation.action})
            </span>
            <span className="text-amber-100/90">{pendingConfirmation.prompt}</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => handleConfirmAction(true)}
              className="px-2.5 py-1 rounded bg-emerald-500/80 hover:bg-emerald-500 text-slate-950 font-semibold"
            >
              Approve
            </button>
            <button
              type="button"
              onClick={() => handleConfirmAction(false)}
              className="px-2.5 py-1 rounded bg-slate-700/80 hover:bg-slate-600 text-slate-100"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Error Alert */}
      {errorMessage && (
        <div className="p-2.5 rounded-lg border border-red-500/40 bg-red-950/80 text-xs text-red-300 flex items-center justify-between">
          <span>{errorMessage}</span>
          <button onClick={() => setErrorMessage(null)} className="text-text-muted hover:text-text-primary ml-2">
            ✕
          </button>
        </div>
      )}

      {/* ── TRANSPARENT SPOKEN-TEXT OVERLAY ── */}
      <SpokenTextOverlay
        interimText={interimSpokenText}
        finalText={finalSpokenText}
        isListening={isListening}
        language={language}
        onFadeComplete={() => {
          setFinalSpokenText("");
          setInterimSpokenText("");
        }}
      />

      {/* ── MODERN CENTERED BOTTOM COMPOSER ── */}
      <form
        onSubmit={handleSubmit}
        className="relative overflow-hidden"
        style={{
          display: "flex",
          alignItems: "flex-end",
          gap: "10px",
          padding: "8px 12px",
          background: "rgba(7, 18, 36, 0.94)",
          border: isListening
            ? "1.5px solid var(--fusion-cyan)"
            : "1px solid rgba(0, 240, 255, 0.25)",
          borderRadius: "18px",
          backdropFilter: "blur(20px)",
          boxShadow: isListening
            ? "0 0 24px rgba(0, 240, 255, 0.4), 0 8px 32px rgba(3, 7, 18, 0.9)"
            : "0 8px 32px rgba(3, 7, 18, 0.8)",
          transition: "all 0.25s ease",
        }}
      >
        <BorderBeam
          size={220}
          duration={isListening ? 4 : isProcessing ? 6 : 16}
          borderWidth={1.5}
          colorFrom={isListening ? "#10b981" : "#00f0ff"}
          colorTo="#0284c7"
        />
        {/* Voice Mode & Mic Button */}
        <button
          type="button"
          onClick={toggleMic}
          title={
            isListening
              ? "Click to stop listening"
              : isPlayingSpeech
              ? "Assistant speaking — click to interrupt & talk"
              : "Click or press V to talk"
          }
          style={{
            width: "36px",
            height: "36px",
            borderRadius: "50%",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            cursor: "pointer",
            flexShrink: 0,
            border: isListening
              ? "2px solid var(--fusion-cyan)"
              : isPlayingSpeech
              ? "2px solid #f59e0b"
              : "1px solid rgba(0, 240, 255, 0.3)",
            background: isListening
              ? "rgba(0, 240, 255, 0.25)"
              : isPlayingSpeech
              ? "rgba(245, 158, 11, 0.25)"
              : "rgba(0, 240, 255, 0.08)",
            color: isListening ? "var(--fusion-cyan)" : isPlayingSpeech ? "#f59e0b" : "#8ba2c4",
            boxShadow: isListening ? "0 0 16px var(--fusion-cyan)" : "none",
            transition: "all 0.2s ease",
          }}
          className={isListening ? "animate-pulse" : ""}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
            <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            <line x1="12" y1="19" x2="12" y2="23" />
            <line x1="8" y1="23" x2="16" y2="23" />
          </svg>
        </button>

        {/* Textarea Composer */}
        <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "center" }}>
          <textarea
            ref={textareaRef}
            rows={1}
            value={inputText}
            onChange={handleInputChange}
            onKeyDown={handleTextareaKeyDown}
            placeholder={
              isListening
                ? language === "mr"
                  ? "ऐकत आहे... बोला..."
                  : language === "hi"
                  ? "सुन रहे हैं... बोलिए..."
                  : "Listening to your voice..."
                : language === "mr"
                ? "मला काहीही विचारा किंवा आज्ञा द्या..."
                : language === "hi"
                ? "मुझसे कुछ भी पूछिए या निर्देश दीजिए..."
                : "Ask FUSION-AI or give a voice directive..."
            }
            style={{
              width: "100%",
              background: "transparent",
              border: "none",
              outline: "none",
              color: isInterim ? "var(--fusion-ice-blue)" : "#f0f6fc",
              fontStyle: isInterim ? "italic" : "normal",
              fontSize: "13.5px",
              lineHeight: "1.4",
              resize: "none",
              padding: "6px 0",
              fontFamily: "inherit",
            }}
          />
        </div>

        {/* Clear Button (When text present) */}
        {inputText && (
          <button
            type="button"
            onClick={() => {
              setInputText("");
              baseTextRef.current = "";
              setIsInterim(false);
            }}
            title="Clear text"
            style={{
              padding: "6px",
              color: "#8ba2c4",
              cursor: "pointer",
              fontSize: "12px",
            }}
          >
            ✕
          </button>
        )}

        {/* Voice Diagnostics Trigger */}
        <button
          type="button"
          onClick={() => setShowDiagnostics(true)}
          title="Voice & Wake-Word Hardware Diagnostics"
          style={{
            width: "30px",
            height: "30px",
            borderRadius: "6px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            background: "rgba(0, 240, 255, 0.08)",
            border: "1px solid rgba(0, 240, 255, 0.25)",
            color: "#8ba2c4",
            cursor: "pointer",
            flexShrink: 0,
            marginBottom: "2px",
            transition: "all 0.15s ease",
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.borderColor = "var(--fusion-cyan)";
            e.currentTarget.style.color = "var(--fusion-cyan)";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.borderColor = "rgba(0, 240, 255, 0.25)";
            e.currentTarget.style.color = "#8ba2c4";
          }}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M12 20v-6M6 20V10M18 20V4" />
          </svg>
        </button>

        {/* Voice Activation Mode Pill */}
        <button
          type="button"
          onClick={() => {
            const nextMode: VoiceActivationMode =
              voiceMode === "wakeword" ? "continuous" : voiceMode === "continuous" ? "ptt" : "wakeword";
            setVoiceMode(nextMode);
            try {
              localStorage.setItem("fusion_voice_mode", nextMode);
            } catch {}
            if (nextMode === "ptt") {
              continuousSessionRef.current = false;
            }
            const backendMode = nextMode === "wakeword" ? "wake_word" : nextMode;
            settingsApi.update({ voice_activation_mode: backendMode as any }).catch(() => {});
          }}
          title={
            voiceMode === "wakeword"
              ? "Wake-word active ('Fusion'): say 'Fusion' to start listening. Click to switch."
              : voiceMode === "continuous"
              ? "Continuous listening active. Click to switch."
              : "Push-to-Talk active. Click to switch to Wake Word ('Fusion')."
          }
          style={{
            fontSize: "10.5px",
            fontFamily: "monospace",
            padding: "4px 8px",
            borderRadius: "6px",
            background:
              voiceMode === "wakeword"
                ? "rgba(16, 185, 129, 0.14)"
                : voiceMode === "continuous"
                ? "rgba(0, 240, 255, 0.14)"
                : "rgba(148, 163, 184, 0.12)",
            border:
              voiceMode === "wakeword"
                ? "1px solid rgba(16, 185, 129, 0.45)"
                : voiceMode === "continuous"
                ? "1px solid rgba(0, 240, 255, 0.4)"
                : "1px solid rgba(148, 163, 184, 0.3)",
            color:
              voiceMode === "wakeword"
                ? "#34d399"
                : voiceMode === "continuous"
                ? "var(--fusion-cyan)"
                : "#94a3b8",
            cursor: "pointer",
            flexShrink: 0,
            marginBottom: "2px",
          }}
        >
          {voiceMode === "wakeword" ? "WAKE: FUSION" : voiceMode === "continuous" ? "CONT" : "PTT"}
        </button>

        {/* Language Badge Switcher */}
        <button
          type="button"
          onClick={() => {
            const nextLang = language === "en" ? "mr" : language === "mr" ? "hi" : "en";
            onLanguageChange?.(nextLang);
          }}
          title={`Active Language: ${language.toUpperCase()}. Click to switch.`}
          style={{
            fontSize: "11px",
            fontFamily: "monospace",
            padding: "4px 8px",
            borderRadius: "6px",
            background: "rgba(0, 240, 255, 0.1)",
            border: "1px solid rgba(0, 240, 255, 0.3)",
            color: "var(--fusion-cyan)",
            cursor: "pointer",
            flexShrink: 0,
            marginBottom: "2px",
          }}
        >
          {language === "en" ? "EN" : language === "mr" ? "MR" : "HI"}
        </button>

        {/* Send Action Button */}
        <button
          type="submit"
          disabled={!inputText.trim() || isProcessing}
          title="Send Command (Enter)"
          style={{
            width: "36px",
            height: "36px",
            borderRadius: "50%",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            cursor: inputText.trim() && !isProcessing ? "pointer" : "default",
            flexShrink: 0,
            border: "none",
            background:
              inputText.trim() && !isProcessing
                ? "linear-gradient(135deg, var(--fusion-cyan) 0%, var(--fusion-electric-blue) 100%)"
                : "rgba(255, 255, 255, 0.06)",
            color: inputText.trim() && !isProcessing ? "#030712" : "rgba(255, 255, 255, 0.25)",
            boxShadow:
              inputText.trim() && !isProcessing ? "0 2px 10px rgba(0, 240, 255, 0.4)" : "none",
            transition: "all 0.2s ease",
          }}
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
            <line x1="22" y1="2" x2="11" y2="13" />
            <polygon points="22 2 15 22 11 13 2 9 22 2" />
          </svg>
        </button>
      </form>

      {/* Voice & Hardware Diagnostics Modal */}
      <VoiceDiagnosticsModal
        isOpen={showDiagnostics}
        onClose={() => setShowDiagnostics(false)}
        language={language}
        onLanguageChange={(newLang) => onLanguageChange?.(newLang)}
      />
    </div>
  );
}
