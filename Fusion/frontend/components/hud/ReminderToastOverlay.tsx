"use client";

import React, { useEffect, useRef, useState } from "react";
import { API_BASE, remindersApi, voiceApi } from "@/lib/fusionApi";
import { voiceCoordinator } from "@/lib/audio/VoiceCoordinator";

interface ActiveReminderAlert {
  notificationId: string;
  reminderId?: string;
  title: string;
  message: string;
  isMissed?: boolean;
  createdAt?: string;
}

export const ReminderToastOverlay: React.FC<{ language?: "en" | "mr" | "hi" }> = ({
  language = "en",
}) => {
  const [alerts, setAlerts] = useState<ActiveReminderAlert[]>([]);
  const seenIdsRef = useRef<Set<string>>(new Set());
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const enqueueAlert = (alert: ActiveReminderAlert) => {
    if (!alert.notificationId || seenIdsRef.current.has(alert.notificationId)) return;
    seenIdsRef.current.add(alert.notificationId);

    setAlerts((prev) => {
      if (prev.some((a) => a.notificationId === alert.notificationId)) return prev;
      return [alert, ...prev].slice(0, 4);
    });

    voiceCoordinator.playListeningChime();

    // Speak alert cleanly when microphone isn't actively recording
    const cleanTitle = alert.title.replace(/^[^\w\u0900-\u097F]*(?:Missed Reminder|Reminder):\s*/i, "").trim();
    const spoken = cleanTitle ? `Reminder: ${cleanTitle}` : alert.title;
    try {
      const token = voiceCoordinator.beginPlaybackSession();
      voiceCoordinator
        .speakChunked({
          text: spoken,
          language,
          audioEl: audioRef.current,
          token,
          synthesize: (req) => voiceApi.synthesizeSpeech(req),
        })
        .catch(() => {});
    } catch {}
  };

  useEffect(() => {
    const handleWsEvent = (evt: Event) => {
      const detail = (evt as CustomEvent).detail || {};
      if (!detail.notification_id && !detail.reminder_id) return;
      enqueueAlert({
        notificationId: String(detail.notification_id || detail.reminder_id),
        reminderId: detail.reminder_id,
        title: String(detail.raw_title || detail.title || "Reminder"),
        message: String(detail.message || "Scheduled reminder is due."),
        isMissed: Boolean(detail.is_missed),
        createdAt: detail.created_at,
      });
    };

    window.addEventListener("fusion:reminder-due", handleWsEvent);

    const pollUnreadReminders = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/notifications?unread_only=true&limit=10`, {
          credentials: "include",
        });
        if (!res.ok) return;
        const data = await res.json();
        const items = Array.isArray(data?.notifications) ? data.notifications : [];
        for (const n of items) {
          if (n?.type !== "reminder") continue;
          const meta = n?.metadata || {};
          enqueueAlert({
            notificationId: String(n.id),
            reminderId: meta.reminder_id,
            title: String(n.title || "Reminder"),
            message: String(n.message || "Scheduled reminder is due."),
            isMissed: Boolean(meta.is_missed),
            createdAt: n.created_at,
          });
        }
      } catch {}
    };

    pollUnreadReminders();
    const timer = setInterval(pollUnreadReminders, 8000);

    return () => {
      window.removeEventListener("fusion:reminder-due", handleWsEvent);
      clearInterval(timer);
    };
  }, [language]);

  const markRead = async (notificationId: string) => {
    setAlerts((prev) => prev.filter((a) => a.notificationId !== notificationId));
    try {
      await fetch(`${API_BASE}/api/notifications/${notificationId}/read`, {
        method: "POST",
        credentials: "include",
      });
    } catch {}
  };

  const handleAcknowledge = async (alert: ActiveReminderAlert) => {
    await markRead(alert.notificationId);
    if (alert.reminderId) {
      try {
        await remindersApi.acknowledge(alert.reminderId);
      } catch {}
    }
  };

  const handleSnooze = async (alert: ActiveReminderAlert, minutes = 5) => {
    await markRead(alert.notificationId);
    if (alert.reminderId) {
      try {
        await remindersApi.snooze(alert.reminderId, minutes);
      } catch {}
    }
  };

  if (alerts.length === 0) {
    return <audio ref={audioRef} className="hidden" />;
  }

  return (
    <>
      <audio ref={audioRef} className="hidden" />
      <div
        style={{
          position: "fixed",
          top: 72,
          right: 20,
          zIndex: 60,
          display: "flex",
          flexDirection: "column",
          gap: "10px",
          maxWidth: "340px",
          width: "calc(100vw - 40px)",
        }}
      >
        {alerts.map((alert) => (
          <div
            key={alert.notificationId}
            className="rounded-xl border border-cyan-400/50 bg-[#051018]/92 backdrop-blur-xl p-3.5 shadow-[0_0_25px_rgba(6,182,212,0.28)] text-text-primary"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="text-[11px] font-mono uppercase tracking-wider text-cyan-300">
                  {alert.isMissed ? "Missed Reminder" : "Reminder Due"}
                </div>
                <div className="text-sm font-semibold text-white mt-0.5 break-words">
                  {alert.title}
                </div>
                {alert.message && (
                  <div className="text-xs text-text-secondary mt-1 break-words">
                    {alert.message}
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => markRead(alert.notificationId)}
                className="text-xs text-text-muted hover:text-white px-1.5 py-0.5"
                aria-label="Dismiss reminder alert"
              >
                ✕
              </button>
            </div>

            <div className="flex items-center gap-2 mt-3">
              <button
                type="button"
                onClick={() => handleAcknowledge(alert)}
                className="text-xs px-2.5 py-1 rounded-md bg-cyan-500/20 border border-cyan-400/50 text-cyan-200 hover:bg-cyan-500/30 transition"
              >
                Done
              </button>
              {alert.reminderId && (
                <button
                  type="button"
                  onClick={() => handleSnooze(alert, 5)}
                  className="text-xs px-2.5 py-1 rounded-md bg-white/5 border border-white/15 text-text-secondary hover:text-white transition"
                >
                  Snooze 5m
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </>
  );
};
