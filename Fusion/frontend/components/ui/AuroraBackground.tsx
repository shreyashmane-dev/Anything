"use client";

import React from "react";

interface AuroraBackgroundProps extends React.HTMLProps<HTMLDivElement> {
  children?: React.ReactNode;
  showRadialGradient?: boolean;
}

export function AuroraBackground({
  className = "",
  children,
  showRadialGradient = true,
  ...props
}: AuroraBackgroundProps) {
  return (
    <div
      className={`relative flex flex-col items-center justify-center bg-[#05060b] text-text-primary transition-bg ${className}`}
      {...props}
    >
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div
          className={`
            [--white-gradient:repeating-linear-gradient(100deg,var(--white)_0%,var(--white)_7%,var(--transparent)_10%,var(--transparent)_12%,var(--white)_16%)]
            [--dark-gradient:repeating-linear-gradient(105deg,#05060b_0%,#05060b_8%,transparent_12%,transparent_16%,#05060b_20%)]
            [--aurora:repeating-linear-gradient(108deg,#ff1e42_8%,#991b1b_14%,#00d4ff_22%,#2563eb_30%,#ff2a55_38%)]
            [background-image:var(--dark-gradient),var(--aurora)]
            [background-size:300%,_200%]
            [background-position:50%_50%,50%_50%]
            filter blur-[28px] invert-0
            after:content-[""] after:absolute after:inset-0 after:[background-image:var(--dark-gradient),var(--aurora)]
            after:[background-size:200%,_100%] 
            after:animate-aurora after:[background-attachment:fixed] after:mix-blend-difference
            pointer-events-none
            absolute -inset-[10px] opacity-35 will-change-transform
          `}
        />
        {/* Dual-Polarity Crimson Red (Left) & Electric Blue (Right) 3D Anime Rim Glows */}
        <div
          className="absolute -left-24 top-1/4 w-[460px] h-[460px] rounded-full opacity-30 blur-[115px]"
          style={{ background: "radial-gradient(circle, rgba(255,30,66,0.55) 0%, transparent 70%)" }}
        />
        <div
          className="absolute -right-24 bottom-1/4 w-[480px] h-[480px] rounded-full opacity-30 blur-[115px]"
          style={{ background: "radial-gradient(circle, rgba(0,212,255,0.52) 0%, rgba(37,99,235,0.22) 48%, transparent 74%)" }}
        />
        {showRadialGradient && (
          <div className="absolute inset-0 bg-radial-gradient from-transparent via-[rgba(5,6,11,0.72)] to-[#05060b]" />
        )}
      </div>
      {children}
    </div>
  );
}
export default AuroraBackground;

