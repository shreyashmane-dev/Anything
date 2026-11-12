"use client";

import React from "react";

interface BlurFadeProps {
  children: React.ReactNode;
  className?: string;
  delay?: number;
  duration?: number;
  yOffset?: number;
  inView?: boolean;
}

export function BlurFade({
  children,
  className = "",
  delay = 0,
  duration = 0.35,
  yOffset = 8,
}: BlurFadeProps) {
  return (
    <div
      style={{
        animationDuration: `${duration}s`,
        animationDelay: `${delay}s`,
      }}
      className={`animate-fade-in-up will-change-transform ${className}`}
    >
      {children}
    </div>
  );
}
export default BlurFade;

