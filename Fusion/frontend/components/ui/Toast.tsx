"use client";

import React, { createContext, useContext, useState, useCallback, useEffect } from "react";

export type ToastType = "success" | "error" | "warning" | "info";

export interface ToastItem {
  id: string;
  type: ToastType;
  title?: string;
  message: string;
  duration?: number;
}

interface ToastContextType {
  toast: {
    success: (message: string, title?: string, duration?: number) => void;
    error: (message: string, title?: string, duration?: number) => void;
    warning: (message: string, title?: string, duration?: number) => void;
    info: (message: string, title?: string, duration?: number) => void;
  };
  removeToast: (id: string) => void;
}

const ToastContext = createContext<ToastContextType | null>(null);

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return context.toast;
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const addToast = useCallback((type: ToastType, message: string, title?: string, duration = 4000) => {
    const id = `toast_${Date.now()}_${Math.random().toString(36).substr(2, 6)}`;
    setToasts((prev) => [...prev.slice(-4), { id, type, title, message, duration }]);
  }, []);

  const removeToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toastMethods = {
    success: (msg: string, title?: string, duration?: number) => addToast("success", msg, title, duration),
    error: (msg: string, title?: string, duration?: number) => addToast("error", msg, title, duration),
    warning: (msg: string, title?: string, duration?: number) => addToast("warning", msg, title, duration),
    info: (msg: string, title?: string, duration?: number) => addToast("info", msg, title, duration),
  };

  return (
    <ToastContext.Provider value={{ toast: toastMethods, removeToast }}>
      {children}
      {/* Toast Notification Container (Fixed Bottom-Right) */}
      <aside
        aria-live="polite"
        aria-label="Notification stack"
        className="fixed bottom-6 right-6 z-[100] flex flex-col space-y-2.5 max-w-sm w-full pointer-events-none"
      >
        {toasts.map((t) => (
          <ToastCard key={t.id} toast={t} onDismiss={() => removeToast(t.id)} />
        ))}
      </aside>
    </ToastContext.Provider>
  );
}

function ToastCard({ toast, onDismiss }: { toast: ToastItem; onDismiss: () => void }) {
  const [progress, setProgress] = useState(100);

  useEffect(() => {
    const duration = toast.duration || 4000;
    const interval = 25;
    const step = (interval / duration) * 100;
    const timer = setInterval(() => {
      setProgress((prev) => {
        if (prev <= 0) {
          clearInterval(timer);
          onDismiss();
          return 0;
        }
        return prev - step;
      });
    }, interval);

    return () => clearInterval(timer);
  }, [toast, onDismiss]);

  const styleConfig = {
    success: {
      border: "border-emerald-500/40",
      bg: "bg-[rgba(7,18,36,0.92)]",
      bar: "bg-emerald-400 shadow-[0_0_8px_#10b981]",
      icon: "✓",
      iconColor: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30",
    },
    error: {
      border: "border-rose-500/40",
      bg: "bg-[rgba(7,18,36,0.92)]",
      bar: "bg-rose-500 shadow-[0_0_8px_#ef4444]",
      icon: "✕",
      iconColor: "text-rose-400 bg-rose-500/10 border-rose-500/30",
    },
    warning: {
      border: "border-amber-500/40",
      bg: "bg-[rgba(7,18,36,0.92)]",
      bar: "bg-amber-400 shadow-[0_0_8px_#f59e0b]",
      icon: "!",
      iconColor: "text-amber-400 bg-amber-500/10 border-amber-500/30",
    },
    info: {
      border: "border-[rgba(0,240,255,0.4)]",
      bg: "bg-[rgba(7,18,36,0.92)]",
      bar: "bg-[var(--fusion-cyan)] shadow-[0_0_8px_#00f0ff]",
      icon: "✦",
      iconColor: "text-[var(--fusion-cyan)] bg-[rgba(0,240,255,0.1)] border-[rgba(0,240,255,0.3)]",
    },
  }[toast.type];

  return (
    <div
      role="status"
      className={`pointer-events-auto relative overflow-hidden rounded-xl border backdrop-blur-md shadow-2xl p-3.5 transition-all duration-200 transform translate-y-0 opacity-100 ${styleConfig.border} ${styleConfig.bg}`}
    >
      <div className="flex items-start space-x-3">
        <span
          className={`w-6 h-6 rounded-lg border flex items-center justify-center font-mono text-xs font-bold flex-shrink-0 ${styleConfig.iconColor}`}
        >
          {styleConfig.icon}
        </span>
        <div className="flex-1 min-w-0 pr-2">
          {toast.title && (
            <h4 className="text-xs font-semibold text-text-primary tracking-wide mb-0.5">
              {toast.title}
            </h4>
          )}
          <p className="text-[11px] text-text-secondary leading-snug break-words">
            {toast.message}
          </p>
        </div>
        <button
          onClick={onDismiss}
          className="text-text-muted hover:text-text-primary text-xs p-1 rounded hover:bg-white/5 transition-colors"
          title="Dismiss notification"
          aria-label="Dismiss notification"
        >
          ✕
        </button>
      </div>

      {/* Progress Track */}
      <div className="absolute bottom-0 left-0 right-0 h-[2.5px] bg-white/5">
        <div
          className={`h-full transition-all duration-75 ease-linear ${styleConfig.bar}`}
          style={{ width: `${progress}%` }}
        />
      </div>
    </div>
  );
}

