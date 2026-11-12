"use client";

import React, { useState, useEffect, useRef } from "react";
import { conversationsApi, voiceApi } from "@/lib/fusionApi";
import { voiceCoordinator } from "@/lib/audio/VoiceCoordinator";

interface Message {
  id: string;
  sender: "user" | "assistant" | "system";
  content: string;
  created_at: string;
}

interface Conversation {
  id: string;
  title: string;
  message_count: number;
  last_message?: string;
  updated_at: string;
}

interface ChatPanelProps {
  onClose: () => void;
  language: "en" | "mr" | "hi";
}

export default function ChatPanel({ onClose, language }: ChatPanelProps) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputText, setInputText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  // Fetch list of conversations
  const loadConversations = async () => {
    setIsLoading(true);
    try {
      const data = await conversationsApi.list();
      const list = data.conversations || [];
      setConversations(list);
      if (list.length > 0 && !activeConvId) {
        selectConversation(list[0].id);
      }
    } catch {
      setErrorMsg("Failed to connect to conversations endpoint.");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending]);

  const selectConversation = async (convId: string) => {
    setActiveConvId(convId);
    setErrorMsg(null);
    try {
      const data = await conversationsApi.get(convId);
      setMessages(data.messages || []);
    } catch {
      setErrorMsg("Could not load conversation messages.");
    }
  };

  const createNewConversation = async () => {
    try {
      const data = await conversationsApi.create("New Conversation Thread");
      const newConv = data.conversation;
      setConversations((prev) => [
        { id: newConv.id, title: newConv.title, message_count: 0, updated_at: new Date().toISOString() },
        ...prev,
      ]);
      setActiveConvId(newConv.id);
      setMessages([]);
    } catch {
      setErrorMsg("Failed to initialize new conversation.");
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    try {
      await conversationsApi.delete(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        const remaining = conversations.filter((c) => c.id !== convId);
        if (remaining.length > 0) {
          selectConversation(remaining[0].id);
        } else {
          setActiveConvId(null);
          setMessages([]);
        }
      }
      setConfirmDeleteId(null);
    } catch {
      setErrorMsg("Failed to delete conversation.");
    }
  };

  const handleSendMessage = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!inputText.trim() || isSending) return;

    let targetConvId = activeConvId;
    if (!targetConvId) {
      try {
        const d = await conversationsApi.create(inputText.slice(0, 24));
        targetConvId = d.conversation.id;
        setActiveConvId(targetConvId);
        loadConversations();
      } catch {
        setErrorMsg("Failed to start conversation thread.");
        return;
      }
    }

    const promptText = inputText.trim();
    setInputText("");
    setIsSending(true);

    const tempUserMsg: Message = {
      id: `tmp_${Date.now()}`,
      sender: "user",
      content: promptText,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    try {
      const data = await conversationsApi.sendMessage(targetConvId, promptText, language);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUserMsg.id),
        { ...tempUserMsg, id: data.user_message.id },
        {
          id: data.assistant_message.id,
          sender: "assistant",
          content: data.assistant_message.content,
          created_at: new Date().toISOString(),
        },
      ]);
      loadConversations();
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          sender: "system",
          content: `Execution Notice: ${err.message || "Failed to reach AI Commander."}`,
          created_at: new Date().toISOString(),
        },
      ]);
    } finally {
      setIsSending(false);
    }
  };

  const copyToClipboard = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const speakMessage = async (text: string) => {
    const token = voiceCoordinator.beginPlaybackSession();
    await voiceCoordinator.speakChunked({
      text,
      language,
      audioEl: audioRef.current,
      token,
      synthesize: (req) => voiceApi.synthesizeSpeech(req),
    });
  };

  const filteredConversations = conversations.filter((c) =>
    c.title.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // Render markdown code blocks and format text cleanly
  const renderFormattedContent = (content: string) => {
    const parts = content.split(/(```[\s\S]*?```)/g);
    return parts.map((part, idx) => {
      if (part.startsWith("```") && part.endsWith("```")) {
        const lines = part.slice(3, -3).trim().split("\n");
        const lang = lines[0].match(/^[a-z]+/i) ? lines[0] : "";
        const code = lang ? lines.slice(1).join("\n") : lines.join("\n");
        return (
          <div key={idx} style={{ margin: "10px 0", borderRadius: 8, overflow: "hidden", background: "#020408", border: "1px solid var(--border-subtle)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "6px 12px", background: "rgba(255, 255, 255, 0.04)", fontSize: 11, color: "var(--text-secondary)" }}>
              <span>{lang || "Code"}</span>
              <button
                onClick={() => copyToClipboard(code, `code_${idx}`)}
                className="fusion-btn-secondary"
                style={{ padding: "2px 8px", fontSize: 10 }}
              >
                {copiedId === `code_${idx}` ? "Copied" : "Copy"}
              </button>
            </div>
            <pre style={{ margin: 0, padding: 12, overflowX: "auto", fontSize: 12, fontFamily: "monospace", color: "#65BFFF" }}>
              <code>{code}</code>
            </pre>
          </div>
        );
      }
      return <span key={idx} style={{ whiteSpace: "pre-wrap" }}>{part}</span>;
    });
  };

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 960, height: "88vh" }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#00D9FF" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
              </svg>
              <span>AI Assistant & Chat Intelligence</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Multi-turn conversational environment with real-time reasoning and code synthesis
            </p>
          </div>
          <div className="fusion-workspace-actions">
            <span className="fusion-badge cyan">
              {language === "mr" ? "मराठी (MR)" : "English (EN)"}
            </span>
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {/* Split View: Left Thread Drawer + Right Chat Arena */}
        <div className="fusion-split-view">
          {/* Left Master List: Conversations */}
          <div className="fusion-split-master">
            <div style={{ display: "flex", gap: 6, marginBottom: 8 }}>
              <div className="fusion-search-bar" style={{ flex: 1, padding: "4px 8px" }}>
                <input
                  type="text"
                  placeholder="Search threads..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="fusion-search-input"
                />
              </div>
              <button
                onClick={createNewConversation}
                className="fusion-btn-primary"
                style={{ padding: "4px 10px" }}
                title="Create New Thread"
              >
                + New
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 4, overflowY: "auto", flex: 1 }}>
              {filteredConversations.length === 0 ? (
                <div style={{ fontSize: 12, color: "var(--text-muted)", textAlign: "center", padding: "20px 0" }}>
                  No threads found
                </div>
              ) : (
                filteredConversations.map((c) => {
                  const isActive = c.id === activeConvId;
                  return (
                    <div
                      key={c.id}
                      onClick={() => selectConversation(c.id)}
                      style={{
                        padding: "8px 10px",
                        borderRadius: 8,
                        background: isActive ? "rgba(0, 217, 255, 0.12)" : "rgba(255, 255, 255, 0.02)",
                        border: `1px solid ${isActive ? "rgba(0, 217, 255, 0.4)" : "transparent"}`,
                        cursor: "pointer",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        transition: "all 0.15s ease",
                      }}
                    >
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 12.5, fontWeight: isActive ? 600 : 500, color: isActive ? "#F4F7FC" : "var(--text-secondary)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {c.title}
                        </div>
                        <div style={{ fontSize: 10, color: "var(--text-muted)", marginTop: 2 }}>
                          {new Date(c.updated_at).toLocaleDateString()} • {c.message_count} msgs
                        </div>
                      </div>

                      {confirmDeleteId === c.id ? (
                        <div style={{ display: "flex", gap: 4 }}>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteConversation(c.id);
                            }}
                            className="fusion-badge danger"
                            style={{ padding: "2px 5px", fontSize: 10 }}
                          >
                            Del
                          </button>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              setConfirmDeleteId(null);
                            }}
                            className="fusion-badge neutral"
                            style={{ padding: "2px 5px", fontSize: 10 }}
                          >
                            ✕
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setConfirmDeleteId(c.id);
                          }}
                          style={{ color: "var(--text-muted)", opacity: 0.6, background: "transparent", border: "none" }}
                          title="Delete thread"
                        >
                          ✕
                        </button>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Right Detail: Message Stream & Composer */}
          <div className="fusion-split-detail">
            {errorMsg && (
              <div style={{ padding: "8px 12px", borderRadius: 8, background: "rgba(244, 63, 94, 0.12)", border: "1px solid rgba(244, 63, 94, 0.3)", color: "#f43f5e", fontSize: 12, marginBottom: 10 }}>
                {errorMsg}
              </div>
            )}

            {/* Messages Scroll Area */}
            <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 14, paddingRight: 6 }}>
              {messages.length === 0 ? (
                <div className="fusion-empty-state">
                  <div className="fusion-empty-icon">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                    </svg>
                  </div>
                  <div className="fusion-empty-title">Ready for Directives</div>
                  <div className="fusion-empty-desc">
                    Ask a technical question, trigger multi-agent research, execute automation, or orchestrate tools.
                  </div>
                </div>
              ) : (
                messages.map((m) => {
                  const isUser = m.sender === "user";
                  const isSys = m.sender === "system";
                  return (
                    <div
                      key={m.id}
                      style={{
                        display: "flex",
                        flexDirection: "column",
                        alignItems: isUser ? "flex-end" : "flex-start",
                        gap: 4,
                      }}
                    >
                      <div
                        style={{
                          maxWidth: "85%",
                          padding: "10px 14px",
                          borderRadius: 12,
                          background: isUser
                            ? "linear-gradient(135deg, rgba(245, 166, 35, 0.18) 0%, rgba(255, 140, 66, 0.12) 100%)"
                            : isSys
                            ? "rgba(244, 63, 94, 0.1)"
                            : "rgba(7, 17, 31, 0.8)",
                          border: `1px solid ${
                            isUser
                              ? "rgba(245, 166, 35, 0.4)"
                              : isSys
                              ? "rgba(244, 63, 94, 0.3)"
                              : "var(--border-subtle)"
                          }`,
                          fontSize: 13,
                          lineHeight: 1.55,
                          color: "#F4F7FC",
                        }}
                      >
                        {renderFormattedContent(m.content)}
                      </div>

                      {/* Message Footer: Actions & Timestamp */}
                      <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 10.5, color: "var(--text-muted)", padding: "0 4px" }}>
                        <span>{new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                        {!isUser && !isSys && (
                          <>
                            <button
                              onClick={() => speakMessage(m.content)}
                              style={{ background: "transparent", border: "none", color: "var(--accent-cyan)", cursor: "pointer", fontSize: 10.5 }}
                              title="Synthesize Voice"
                            >
                              🔊 Listen
                            </button>
                            <button
                              onClick={() => copyToClipboard(m.content, m.id)}
                              style={{ background: "transparent", border: "none", color: "var(--text-secondary)", cursor: "pointer", fontSize: 10.5 }}
                              title="Copy Message"
                            >
                              {copiedId === m.id ? "Copied" : "Copy"}
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })
              )}

              {isSending && (
                <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 12px", borderRadius: 8, background: "rgba(0, 217, 255, 0.08)", border: "1px solid rgba(0, 217, 255, 0.2)", width: "fit-content" }}>
                  <span className="sidebar-pulse-dot" />
                  <span style={{ fontSize: 12, color: "#00D9FF" }}>Synthesizing intelligence...</span>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Bottom Composer */}
            <form onSubmit={handleSendMessage} style={{ marginTop: 14, display: "flex", gap: 8, alignItems: "flex-end" }}>
              <div
                style={{
                  flex: 1,
                  display: "flex",
                  alignItems: "center",
                  borderRadius: 12,
                  background: "rgba(7, 17, 31, 0.85)",
                  border: "1px solid var(--border-subtle)",
                  padding: "6px 12px",
                }}
              >
                <textarea
                  rows={2}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleSendMessage();
                    }
                  }}
                  placeholder="Transmit directive to FUSION-AI... (Enter to send, Shift+Enter for newline)"
                  style={{
                    flex: 1,
                    background: "transparent",
                    border: "none",
                    outline: "none",
                    color: "var(--text-primary)",
                    fontSize: 13,
                    fontFamily: "inherit",
                    resize: "none",
                  }}
                />
              </div>

              <button
                type="submit"
                disabled={!inputText.trim() || isSending}
                className="fusion-btn-primary"
                style={{ height: 44, padding: "0 18px" }}
              >
                <span>Send</span>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="22" y1="2" x2="11" y2="13" />
                  <polygon points="22 2 15 22 11 13 2 9 22 2" />
                </svg>
              </button>
            </form>
          </div>
        </div>
      </div>
      <audio ref={audioRef} style={{ display: "none" }} />
    </div>
  );
}
