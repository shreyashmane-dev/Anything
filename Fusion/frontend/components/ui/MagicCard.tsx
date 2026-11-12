"use client";

import React, { useRef, useState, useCallback } from "react";

interface MagicCardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  className?: string;
  gradientSize?: number;
  gradientColor?: string;
  gradientOpacity?: number;
  hoverBorderColor?: string;
}

export function MagicCard({
  children,
  className = "",
  gradientSize = 250,
  gradientColor = "rgba(0, 240, 255, 0.12)",
  gradientOpacity = 0.8,
  hoverBorderColor = "rgba(0, 240, 255, 0.45)",
  ...props
}: MagicCardProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [mousePosition, setMousePosition] = useState<{ x: number; y: number }>({ x: -1000, y: -1000 });
  const [isHovered, setIsHovered] = useState(false);

  const handleMouseMove = useCallback((e: React.MouseEvent<HTMLDivElement>) => {
    if (!cardRef.current) return;
    const rect = cardRef.current.getBoundingClientRect();
    setMousePosition({
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
    });
  }, []);

  const handleMouseEnter = useCallback(() => setIsHovered(true), []);
  const handleMouseLeave = useCallback(() => {
    setIsHovered(false);
    setMousePosition({ x: -1000, y: -1000 });
  }, []);

  return (
    <div
      ref={cardRef}
      onMouseMove={handleMouseMove}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      className={`relative overflow-hidden rounded-xl border border-[rgba(0,240,255,0.18)] bg-[rgba(11,23,44,0.72)] p-4 transition-all duration-200 hover:border-[rgba(0,240,255,0.4)] ${className}`}
      style={{
        borderColor: isHovered ? hoverBorderColor : undefined,
      }}
      {...props}
    >
      {/* Glare spotlight following mouse cursor */}
      <div
        className="pointer-events-none absolute -inset-px transition-opacity duration-300"
        style={{
          opacity: isHovered ? gradientOpacity : 0,
          background: `radial-gradient(${gradientSize}px circle at ${mousePosition.x}px ${mousePosition.y}px, ${gradientColor}, transparent 80%)`,
        }}
      />
      {children}
    </div>
  );
}
export default MagicCard;

