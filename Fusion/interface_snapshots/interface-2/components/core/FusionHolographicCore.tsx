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

      {/* Atmospheric Cinematic Overlays */}
      <div className="overlay-vignette" />
      <div className="overlay-grain" />
      <div className="overlay-scanlines" />

      {/* Gesture Camera Preview (Active only during gesture tracking) */}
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

      {/* Bottom Left: Keyboard Shortcut Hints */}
      <div className="bottom-left-hints">
        <div className="shortcut-badge">
          <span className="key-cap">G</span>
          <span className="key-label">Gesture</span>
        </div>
        <div className="shortcut-badge">
          <span className="key-cap">V</span>
          <span className="key-label">Voice</span>
        </div>
      </div>

      {/* Bottom Right: Minimal Controls & Settings Shortcut */}
      <div className="bottom-right-controls">
        <button
          onClick={toggleGestures}
          title="Toggle Neural Hand Gestures (G)"
          className={`minimal-ctrl-btn ${gesturesEnabled ? "active" : ""}`}
        >
          {gesturesEnabled ? "Gestures Active" : "Gestures"}
        </button>

        <div className="minimal-ctrl-divider" />

        <button
          onClick={() => controllerRef.current?.zoomIn()}
          title="Zoom In (+)"
          className="minimal-ctrl-btn icon"
        >
          +
        </button>

        <button
          onClick={() => controllerRef.current?.zoomOut()}
          title="Zoom Out (-)"
          className="minimal-ctrl-btn icon"
        >
          -
        </button>

        <button
          onClick={() => controllerRef.current?.resetView()}
          title="Reset View (R)"
          className="minimal-ctrl-btn"
        >
          Reset
        </button>

        {onOpenSettings && (
          <>
            <div className="minimal-ctrl-divider" />
            <button
              onClick={onOpenSettings}
              title="Quick Settings"
              className="minimal-ctrl-btn icon"
            >
              <svg style={{ width: 13, height: 13 }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
              </svg>
            </button>
          </>
        )}
      </div>

      {gestureError && (
        <div className="gesture-error-badge">
          Camera Error: {gestureError}
        </div>
      )}
    </div>
  );
}
