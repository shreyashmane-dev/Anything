"use client";

import React, { useEffect, useRef, useState, useCallback } from "react";
import {
  initFusionCoreEngine,
  type CoreActivity,
  type FusionCoreController,
} from "@/lib/three/FusionCoreEngine";
import {
  FusionGestureController,
  type GestureStatus,
} from "@/lib/gestures/FusionGestureController";

interface FusionHolographicCoreProps {
  activity: CoreActivity;
  audioLevel?: number;
}

const MODERN_STATE_LABELS: Record<CoreActivity, { label: string; dotColor: string }> = {
  standby: { label: "Idle", dotColor: "#64748b" },
  wake: { label: "Initializing", dotColor: "#60a5fa" },
  listening: { label: "Listening", dotColor: "#10b981" },
  thinking: { label: "Processing", dotColor: "#3b82f6" },
  planning: { label: "Planning", dotColor: "#8b5cf6" },
  executing: { label: "Executing", dotColor: "#38bdf8" },
  speaking: { label: "Speaking", dotColor: "#06b6d4" },
  verifying: { label: "Verifying", dotColor: "#8b5cf6" },
  success: { label: "Completed", dotColor: "#10b981" },
  error: { label: "Subsystem Alert", dotColor: "#f43f5e" },
  emergency_stop: { label: "Interlock Engaged", dotColor: "#ef4444" },
};

export default function FusionHolographicCore({
  activity,
  audioLevel = 0,
}: FusionHolographicCoreProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const controllerRef = useRef<FusionCoreController | null>(null);
  const gestureCtrlRef = useRef<FusionGestureController | null>(null);

  const videoRef = useRef<HTMLVideoElement>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement>(null);

  const [gesturesEnabled, setGesturesEnabled] = useState(false);
  const [gestureStatus, setGestureStatus] = useState<GestureStatus>({
    hands: 0,
    mode: "idle",
    active: false,
  });
  const [gestureError, setGestureError] = useState<string | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    let ctrl: FusionCoreController | null = null;
    try {
      ctrl = initFusionCoreEngine(el);
      controllerRef.current = ctrl;
    } catch (err) {
      console.error("Core initialization failure:", err);
    }

    return () => {
      ctrl?.dispose();
      controllerRef.current = null;
    };
  }, []);

  useEffect(() => {
    controllerRef.current?.setActivity(activity);
  }, [activity]);

  useEffect(() => {
    controllerRef.current?.setAudioLevel(audioLevel);
  }, [audioLevel]);

  const toggleGestures = useCallback(async () => {
    if (gesturesEnabled) {
      gestureCtrlRef.current?.stop();
      gestureCtrlRef.current = null;
      setGesturesEnabled(false);
      setGestureStatus({ hands: 0, mode: "idle", active: false });
      setGestureError(null);
    } else {
      if (!videoRef.current || !overlayCanvasRef.current) return;
      setGestureError(null);
      const gc = new FusionGestureController(
        videoRef.current,
        overlayCanvasRef.current,
        {
          onRotate: (dTheta, dPhi) => controllerRef.current?.rotateBy(dTheta, dPhi),
          onZoom: (factor) => controllerRef.current?.zoomBy(factor),
          onStatus: (st) => setGestureStatus(st),
          onError: (err) => {
            setGestureError(err);
            setGesturesEnabled(false);
          },
        }
      );
      gestureCtrlRef.current = gc;
      setGesturesEnabled(true);
      await gc.start();
    }
  }, [gesturesEnabled]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === "g" || e.key === "G") {
        toggleGestures();
      } else if (e.key === "r" || e.key === "R") {
        controllerRef.current?.resetView();
      } else if (e.key === "+" || e.key === "=") {
        controllerRef.current?.zoomIn();
      } else if (e.key === "-" || e.key === "_") {
        controllerRef.current?.zoomOut();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [toggleGestures]);

  const stateInfo = MODERN_STATE_LABELS[activity] || MODERN_STATE_LABELS.standby;

  return (
    <div style={{ position: "fixed", inset: 0, width: "100vw", height: "100vh", overflow: "hidden", userSelect: "none" }}>
      {/* 3D Holographic Canvas */}
      <div
        ref={containerRef}
        style={{
          position: "fixed",
          top: 0,
          left: 0,
          width: "100vw",
          height: "100vh",
          zIndex: 0,
          pointerEvents: "auto",
        }}
      />

      {/* Atmospheric Overlays */}
      <div className="overlay-vignette" />
      <div className="overlay-grain" />
      <div className="overlay-scanlines" />

      {/* Top-Center Modern Status Capsule */}
      <div className="fusion-status-capsule">
        <span
          className="fusion-status-dot"
          style={{ backgroundColor: stateInfo.dotColor }}
        />
        <span className="fusion-status-label">
          {stateInfo.label}
        </span>
      </div>

      {/* Gesture Camera Preview */}
      {gesturesEnabled && (
        <div
          style={{
            position: "fixed",
            top: 72,
            right: 24,
            zIndex: 35,
            width: 140,
            height: 105,
            borderRadius: 12,
            overflow: "hidden",
            border: "1px solid rgba(148, 163, 184, 0.3)",
            background: "rgba(11, 15, 25, 0.9)",
            boxShadow: "0 10px 25px rgba(0,0,0,0.5)",
          }}
        >
          <video
            ref={videoRef}
            playsInline
            muted
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", transform: "scaleX(-1)" }}
          />
          <canvas
            ref={overlayCanvasRef}
            width={140}
            height={105}
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
          />
          <div
            style={{
              position: "absolute",
              bottom: 0,
              left: 0,
              right: 0,
              padding: "2px 6px",
              background: "rgba(0,0,0,0.75)",
              fontSize: 10,
              color: "#cbd5e1",
              display: "flex",
              justifyContent: "space-between",
            }}
          >
            <span style={{ textTransform: "capitalize" }}>{gestureStatus.mode}</span>
            <span>{gestureStatus.hands} hand{gestureStatus.hands !== 1 ? "s" : ""}</span>
          </div>
        </div>
      )}

      {/* Bottom-Right Floating Modern Controls Pill */}
      <div className="fusion-controls-pill">
        <button
          onClick={toggleGestures}
          title="Toggle Gesture Control (G)"
          className={`fusion-ctrl-btn ${gesturesEnabled ? "active" : ""}`}
        >
          {gesturesEnabled ? "Gestures Active" : "Gestures"}
        </button>

        <div className="fusion-ctrl-divider" />

        <button
          onClick={() => controllerRef.current?.zoomIn()}
          title="Zoom In (+)"
          className="fusion-ctrl-btn"
          style={{ width: 28, height: 28, padding: 0 }}
        >
          +
        </button>

        <button
          onClick={() => controllerRef.current?.zoomOut()}
          title="Zoom Out (-)"
          className="fusion-ctrl-btn"
          style={{ width: 28, height: 28, padding: 0 }}
        >
          -
        </button>

        <button
          onClick={() => controllerRef.current?.resetView()}
          title="Reset Camera (R)"
          className="fusion-ctrl-btn"
        >
          Reset
        </button>
      </div>

      {gestureError && (
        <div
          style={{
            position: "fixed",
            bottom: 70,
            right: 24,
            zIndex: 35,
            padding: "8px 14px",
            borderRadius: 12,
            background: "rgba(127, 29, 29, 0.9)",
            border: "1px solid rgba(239, 68, 68, 0.4)",
            fontSize: 12,
            color: "#fecaca",
          }}
        >
          Camera Error: {gestureError}
        </div>
      )}
    </div>
  );
}
