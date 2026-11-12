"use client";

import React from "react";

export type ModalType =
  | null
  | "chat"
  | "agents"
  | "voice"
  | "automation"
  | "memory"
  | "history"
  | "productivity"
  | "android"
  | "windows"
  | "apps"
  | "files"
  | "research"
  | "tasks"
  | "notifications"
  | "security"
  | "profile"
  | "settings"
  | "about"
  | "comparison"
  | "mcp"
  | "supervisor";

interface TacticalDockProps {
  activeModal: ModalType;
  onSelectModal: (modal: ModalType) => void;
}

export default function TacticalDock({ activeModal, onSelectModal }: TacticalDockProps) {
  return null;
}
