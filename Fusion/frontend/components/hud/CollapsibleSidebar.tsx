"use client";

import React, { useEffect, useState } from "react";
import type { ModalType } from "@/components/hud/TacticalDock";

interface CollapsibleSidebarProps {
  isOpen: boolean;
  onClose: () => void;
  onOpen: () => void;
  onSelectModal: (modal: ModalType) => void;
  activeModal: ModalType;
  onLogout?: () => void;
  currentUser?: any;
}

interface MenuItem {
  id: string;
  label: string;
  modal: ModalType;
  icon: React.ReactNode;
}

interface MenuSection {
  title: string;
  items: MenuItem[];
}

export default function CollapsibleSidebar({
  isOpen,
  onClose,
  onOpen,
  onSelectModal,
  activeModal,
  onLogout,
  currentUser,
}: CollapsibleSidebarProps) {
  // Close on Escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  const sections: MenuSection[] = [
    {
      title: "PERSONAL",
      items: [
        {
          id: "profile",
          label: "Profile",
          modal: "profile",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
            </svg>
          ),
        },
        {
          id: "memory",
          label: "Memory",
          modal: "memory",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
            </svg>
          ),
        },
        {
          id: "chat_history",
          label: "Chat History",
          modal: "history",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
            </svg>
          ),
        },
      ],
    },
    {
      title: "INTELLIGENCE",
      items: [
        {
          id: "ai_agents",
          label: "AI Agents",
          modal: "agents",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
            </svg>
          ),
        },
        {
          id: "research",
          label: "Research",
          modal: "research",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
          ),
        },
        {
          id: "documents",
          label: "Documents",
          modal: "files",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
          ),
        },
      ],
    },
    {
      title: "PRODUCTIVITY",
      items: [
        {
          id: "tasks",
          label: "Tasks",
          modal: "tasks",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
            </svg>
          ),
        },
        {
          id: "reminders",
          label: "Reminders",
          modal: "productivity",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
            </svg>
          ),
        },
        {
          id: "automations",
          label: "Automations",
          modal: "automation",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
          ),
        },
      ],
    },
    {
      title: "DEVICES & COMPANIONS",
      items: [
        {
          id: "android",
          label: "Android Device Link",
          modal: "android",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <rect x="5" y="2" width="14" height="20" rx="3" strokeWidth={1.7} />
              <line x1="12" y1="18" x2="12" y2="18.01" strokeWidth={2.5} strokeLinecap="round" />
            </svg>
          ),
        },
        {
          id: "windows",
          label: "Windows Desktop Control",
          modal: "windows",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <rect x="2" y="3" width="20" height="14" rx="2" strokeWidth={1.7} />
              <line x1="8" y1="21" x2="16" y2="21" strokeWidth={1.7} />
              <line x1="12" y1="17" x2="12" y2="21" strokeWidth={1.7} />
            </svg>
          ),
        },
        {
          id: "apps",
          label: "Application Manager & Launch",
          modal: "apps",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <rect x="3" y="3" width="7" height="7" rx="1.5" strokeWidth={1.7} />
              <rect x="14" y="3" width="7" height="7" rx="1.5" strokeWidth={1.7} />
              <rect x="14" y="14" width="7" height="7" rx="1.5" strokeWidth={1.7} />
              <rect x="3" y="14" width="7" height="7" rx="1.5" strokeWidth={1.7} />
            </svg>
          ),
        },
      ],
    },
    {
      title: "SYSTEM & SECURITY",
      items: [
        {
          id: "security",
          label: "Security Center",
          modal: "security",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            </svg>
          ),
        },
        {
          id: "mcp",
          label: "MCP Integrations",
          modal: "mcp",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M11 4a2 2 0 114 0v1a1 1 0 001 1h3a1 1 0 011 1v3a1 1 0 01-1 1h-1a2 2 0 100 4h1a1 1 0 011 1v3a1 1 0 01-1 1h-3a1 1 0 01-1-1v-1a2 2 0 10-4 0v1a1 1 0 01-1 1H7a1 1 0 01-1-1v-3a1 1 0 00-1-1H4a2 2 0 110-4h1a1 1 0 001-1V7a1 1 0 011-1h3a1 1 0 001-1V4z" />
            </svg>
          ),
        },
        {
          id: "supervisor",
          label: "Workflow Supervisor",
          modal: "supervisor",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7m0 10a2 2 0 002 2h2a2 2 0 002-2V7a2 2 0 00-2-2h-2a2 2 0 00-2 2" />
            </svg>
          ),
        },
        {
          id: "settings",
          label: "Settings",
          modal: "settings",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <circle cx="12" cy="12" r="3" strokeWidth={1.7} />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-2 2 2 2 0 01-2-2v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83 0 2 2 0 010-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 01-2-2 2 2 0 012-2h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 010-2.83 2 2 0 012.83 0l.06.06a1.65 1.65 0 001.82.33H9a1.65 1.65 0 001-1.51V3a2 2 0 012-2 2 2 0 012 2v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 0 2 2 0 010 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9a1.65 1.65 0 001.51 1H21a2 2 0 012 2 2 2 0 01-2 2h-.09a1.65 1.65 0 00-1.51 1z" />
            </svg>
          ),
        },
        {
          id: "about",
          label: "About FUSION-AI",
          modal: "about",
          icon: (
            <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <circle cx="12" cy="12" r="10" strokeWidth={1.7} />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M12 16v-4M12 8h.01" />
            </svg>
          ),
        },
      ],
    },
  ];

  return (
    <>
      {/* Slim Hamburger Rail Trigger (Top Left) */}
      {!isOpen && (
        <button
          onClick={onOpen}
          className="sidebar-rail-trigger"
          title="Open Command Navigation"
        >
          <svg className="trigger-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
      )}

      {/* Dim Backdrop (Click to close expanded drawer) */}
      {isOpen && (
        <div
          onClick={onClose}
          className="sidebar-backdrop"
        />
      )}

      {/* ── Sliding Glass Drawer ── */}
      <aside className={`collapsible-sidebar ${isOpen ? "open" : ""}`}>
        {/* Sidebar Header */}
        <div className="sidebar-header">
          <div className="sidebar-title-group">
            <span className="sidebar-brand-dot" />
            <span className="sidebar-brand-name">FUSION</span>
            <span className="sidebar-brand-sub">COMMAND</span>
          </div>
          <button
            onClick={onClose}
            className="sidebar-close-btn"
            title="Collapse Sidebar (Esc)"
          >
            <svg style={{ width: 15, height: 15 }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Scrollable Navigation Sections */}
        <div className="sidebar-nav-scroll">
          {sections.map((sec) => (
            <div key={sec.title} className="sidebar-section">
              <div className="sidebar-section-title">{sec.title}</div>
              <div className="sidebar-section-items">
                {sec.items.map((item) => {
                  const isActive = activeModal === item.modal;
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        onSelectModal(item.modal);
                        onClose();
                      }}
                      className={`sidebar-menu-btn ${isActive ? "active" : ""}`}
                    >
                      <span className="sidebar-menu-icon">{item.icon}</span>
                      <span className="sidebar-menu-label">{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}

          {/* User Signout Option if Authenticated */}
          {currentUser && onLogout && (
            <div className="sidebar-section" style={{ borderTop: "1px solid rgba(101, 191, 255, 0.1)", paddingTop: "12px", marginTop: "12px" }}>
              <button
                onClick={() => {
                  onLogout();
                  onClose();
                }}
                className="sidebar-menu-btn"
                style={{ color: "#ef4444" }}
              >
                <span className="sidebar-menu-icon">
                  <svg className="menu-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
                  </svg>
                </span>
                <span className="sidebar-menu-label">Lock & Sign Out</span>
              </button>
            </div>
          )}
        </div>

        {/* Sidebar Footer */}
        <div className="sidebar-footer" style={{ borderTopColor: "rgba(255, 30, 66, 0.22)" }}>
          <div className="sidebar-footer-status">
            <span
              className="sidebar-pulse-dot"
              style={{
                background: "linear-gradient(135deg, #ff1e42 0%, #00d4ff 100%)",
                boxShadow: "0 0 10px rgba(255, 30, 66, 0.75), 0 0 14px rgba(0, 212, 255, 0.65)",
              }}
            />
            <span>Red-Blue 3D Core Online</span>
          </div>
        </div>
      </aside>
    </>
  );
}
