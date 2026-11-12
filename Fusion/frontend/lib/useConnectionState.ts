"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { API_BASE } from "./fusionApi";

export type ConnectionState = "CONNECTED" | "CONNECTING" | "DISCONNECTED" | "RECONNECTING" | "ERROR";

export interface ConnectionInfo {
  state: ConnectionState;
  backendUrl: string;
  latencyMs: number | null;
  reconnectAttempt: number;
  lastChecked: number | null;
  errorMessage: string | null;
  retry: () => void;
}

export function useConnectionState(): ConnectionInfo {
  const [state, setState] = useState<ConnectionState>("CONNECTING");
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [reconnectAttempt, setReconnectAttempt] = useState(0);
  const [lastChecked, setLastChecked] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const retryTimerRef = useRef<NodeJS.Timeout | null>(null);
  const isMountedRef = useRef(true);

  const checkConnection = useCallback(async (isManualRetry = false) => {
    if (isManualRetry) {
      setState("CONNECTING");
      setErrorMessage(null);
    }

    const start = performance.now();
    try {
      // Use relative endpoint if API_BASE is empty (proxied by Next.js) or direct API_BASE
      const healthUrl = API_BASE ? `${API_BASE}/health` : "/health";
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 4000);

      const res = await fetch(healthUrl, {
        cache: "no-store",
        signal: controller.signal,
      });
      clearTimeout(timeoutId);

      const elapsed = Math.round(performance.now() - start);

      if (res.ok) {
        if (isMountedRef.current) {
          setState("CONNECTED");
          setLatencyMs(elapsed);
          setReconnectAttempt(0);
          setLastChecked(Date.now());
          setErrorMessage(null);
        }
      } else {
        throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      }
    } catch (err: any) {
      if (!isMountedRef.current) return;

      const attempt = isManualRetry ? 1 : reconnectAttempt + 1;
      setReconnectAttempt(attempt);
      setLastChecked(Date.now());
      setErrorMessage(err.message || "Connection failed");

      if (attempt > 3) {
        setState("ERROR");
      } else {
        setState("RECONNECTING");
      }

      // Exponential backoff with jitter: min(30s, 1s * 2^(attempt-1)) + random jitter
      const baseDelay = Math.min(30000, 1000 * Math.pow(2, Math.min(attempt - 1, 4)));
      const jitter = Math.floor(Math.random() * 800);
      const nextDelay = baseDelay + jitter;

      if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
      retryTimerRef.current = setTimeout(() => {
        if (isMountedRef.current) {
          checkConnection(false);
        }
      }, nextDelay);
    }
  }, [reconnectAttempt]);

  useEffect(() => {
    isMountedRef.current = true;
    checkConnection(false);

    // Periodic heartbeat when connected (every 8 seconds)
    const heartbeat = setInterval(() => {
      if (state === "CONNECTED" && isMountedRef.current) {
        checkConnection(false);
      }
    }, 8000);

    return () => {
      isMountedRef.current = false;
      clearInterval(heartbeat);
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
    };
  }, [state, checkConnection]);

  const retry = useCallback(() => {
    if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
    checkConnection(true);
  }, [checkConnection]);

  const displayUrl = API_BASE || (typeof window !== "undefined" ? window.location.origin : "http://localhost:3000");

  return {
    state,
    backendUrl: displayUrl,
    latencyMs,
    reconnectAttempt,
    lastChecked,
    errorMessage,
    retry,
  };
}

