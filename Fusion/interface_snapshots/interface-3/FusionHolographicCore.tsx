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
  onOpenSettings?: () => void;
}

export default function FusionHolographicCore({
  activity,
  audioLevel = 0,
  onOpenSettings,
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

      {/* Atmospheric Space Nebula & Curved Horizon Backdrop */}
      <div className="reference-planet-horizon" />
      <div className="overlay-vignette" />
      <div className="overlay-grain" />
      <div className="overlay-scanlines" />

      {/* Gesture Camera Tracking Preview */}
      {gesturesEnabled && (
        <div className="gesture-camera-preview">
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
          <div className="gesture-camera-status">
            <span style={{ textTransform: "capitalize" }}>{gestureStatus.mode}</span>
            <span>{gestureStatus.hands} hand{gestureStatus.hands !== 1 ? "s" : ""}</span>
          </div>
        </div>
      )}

      {/* Bottom Left: Reference Keyboard Hints (Press [G] for Gesture • [V] for Voice) */}
      <div className="reference-bottom-left-pill">
        <span className="reference-hint-text">Press</span>
        <button
          onClick={toggleGestures}
          className={`reference-keycap ${gesturesEnabled ? "active" : ""}`}
          title="Toggle Neural Hand Gestures (G)"
        >
          G
        </button>
        <span className="reference-hint-text">for Gesture</span>
        <span className="reference-hint-bullet">•</span>
        <span className="reference-keycap">V</span>
        <span className="reference-hint-text">for Voice</span>
      </div>

      {/* Bottom Right: Reference Theme / Quick Control Button */}
      <div className="reference-bottom-right-box">
        <button
          onClick={onOpenSettings}
          className="reference-theme-btn"
          title="Theme & Quick Settings"
        >
          <svg style={{ width: 17, height: 17 }} fill="none" stroke="currentColor" strokeWidth={1.8} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
          </svg>
        </button>
      </div>

      {gestureError && (
        <div className="gesture-error-badge">
          Camera Error: {gestureError}
        </div>
      )}
    </div>
  );
}
