"use client";

import React from "react";

export type AIActivityState = "idle" | "listening" | "processing" | "thinking" | "speaking" | "error";

interface DynamicStatusBadgeProps {
  status: AIActivityState | "online" | "offline";
  label?: string;
  className?: string;
  size?: "sm" | "md";
}

export function DynamicStatusBadge({
  status,
  label,
  className = "",
  size = "md",
}: DynamicStatusBadgeProps) {
  const config = {
    idle: {
      color: "text-text-muted border-white/10 bg-white/5",
      dot: "bg-slate-400",
      ping: false,
      text: label || "Idle",
    },
    listening: {
      color: "text-emerald-400 border-emerald-500/30 bg-emerald-500/10 shadow-[0_0_12px_rgba(16,185,129,0.2)]",
      dot: "bg-emerald-400",
      ping: true,
      text: label || "Listening",
    },
    processing: {
      color: "text-[var(--fusion-cyan)] border-cyan-500/30 bg-cyan-500/10 shadow-[0_0_12px_rgba(0,240,255,0.2)]",
      dot: "bg-[var(--fusion-cyan)]",
      ping: true,
      text: label || "Thinking",
    },
    thinking: {
      color: "text-[var(--fusion-cyan)] border-cyan-500/30 bg-cyan-500/10 shadow-[0_0_12px_rgba(0,240,255,0.2)]",
      dot: "bg-[var(--fusion-cyan)]",
      ping: true,
      text: label || "Thinking",
    },
    speaking: {
      color: "text-sky-400 border-sky-500/30 bg-sky-500/10 shadow-[0_0_12px_rgba(56,189,248,0.2)]",
      dot: "bg-sky-400",
      ping: true,
      text: label || "Speaking",
    },
    error: {
      color: "text-rose-400 border-rose-500/30 bg-rose-500/10 shadow-[0_0_12px_rgba(244,63,94,0.2)]",
      dot: "bg-rose-500",
      ping: false,
      text: label || "Alert",
    },
    online: {
      color: "text-emerald-400 border-emerald-500/30 bg-emerald-500/10",
      dot: "bg-emerald-400",
      ping: true,
      text: label || "Online",
    },
    offline: {
      color: "text-rose-400 border-rose-500/30 bg-rose-500/10",
      dot: "bg-rose-500",
      ping: false,
      text: label || "Offline",
    },
  }[status] || {
    color: "text-text-muted border-white/10 bg-white/5",
    dot: "bg-slate-400",
    ping: false,
    text: label || status,
  };

  const sizeClasses = size === "sm" ? "px-2 py-0.5 text-[10px]" : "px-2.5 py-1 text-[11px]";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-mono font-medium tracking-wide transition-colors ${sizeClasses} ${config.color} ${className}`}
    >
      <span className="relative flex h-2 w-2">
        {config.ping && (
          <span
            className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${config.dot}`}
          />
        )}
        <span className={`relative inline-flex rounded-full h-2 w-2 ${config.dot}`} />
      </span>
      <span>{config.text}</span>
    </span>
  );
}
export default DynamicStatusBadge;

