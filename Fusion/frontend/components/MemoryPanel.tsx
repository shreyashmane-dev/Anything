"use client";

import React, { useState, useEffect } from "react";
import { memoryApi, toolsApi } from "@/lib/fusionApi";

interface MemoryItem {
  id: string;
  category: string;
  key?: string;
  title?: string;
  content: string;
  confidence?: number;
  privacy: string;
  created_at: string;
}

interface ContactItem {
  id: string;
  name: string;
  phone: string;
  raw_phone: string;
  notes?: string;
  created_at?: string;
  updated_at?: string;
}

export default function MemoryPanel({ onClose }: { onClose: () => void }) {
  const [activeTab, setActiveTab] = useState<"knowledge" | "contacts">("knowledge");
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [contacts, setContacts] = useState<ContactItem[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [selectedMemory, setSelectedMemory] = useState<MemoryItem | null>(null);
  const [selectedContact, setSelectedContact] = useState<ContactItem | null>(null);
  const [loading, setLoading] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  // New Memory Modal / Drawer State
  const [isAdding, setIsAdding] = useState(false);
  const [newKey, setNewKey] = useState("");
  const [newContent, setNewContent] = useState("");
  const [newCategory, setNewCategory] = useState("preference");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Contact Book Form & Test State
  const [isAddingContact, setIsAddingContact] = useState(false);
  const [contactName, setContactName] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [contactNotes, setContactNotes] = useState("");
  const [isEditingContact, setIsEditingContact] = useState(false);
  const [editContactName, setEditContactName] = useState("");
  const [editContactPhone, setEditContactPhone] = useState("");
  const [editContactNotes, setEditContactNotes] = useState("");
  const [testWhatsAppMsg, setTestWhatsAppMsg] = useState("Hello! Testing WhatsApp from Fusion.");
  const [sendingTest, setSendingTest] = useState(false);

  const fetchMemories = async (query = "") => {
    setLoading(true);
    try {
      const data = await memoryApi.list(undefined, query);
      const list = (data.memories || []).map((m: any) => ({
        ...m,
        key: m.key || m.title || "Memory Item",
      }));
      setMemories(list);
      if (list.length > 0 && !selectedMemory) {
        setSelectedMemory(list[0]);
      }
    } catch (err: any) {
      console.warn("Error fetching memories:", err);
    } finally {
      setLoading(false);
    }
  };

  const fetchContacts = async (query = "") => {
    try {
      const data = await memoryApi.listContacts(query);
      const list = data.contacts || [];
      setContacts(list);
      setSelectedContact((prev) => {
        if (!list.length) return null;
        if (prev) {
          const refreshed = list.find((c) => c.id === prev.id);
          if (refreshed) return refreshed;
        }
        return list[0];
      });
    } catch (err: any) {
      console.warn("Error fetching contacts:", err);
    }
  };

  useEffect(() => {
    fetchMemories(searchQuery);
    fetchContacts(searchQuery);
  }, [searchQuery]);

  const showTempStatus = (msg: string) => {
    setStatusMessage(msg);
    setTimeout(() => setStatusMessage(null), 4000);
  };

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKey.trim() || !newContent.trim()) return;

    try {
      await memoryApi.create({
        category: newCategory,
        key: newKey.trim(),
        title: newKey.trim(),
        content: newContent.trim(),
        privacy: "private",
      });

      showTempStatus("Knowledge record committed successfully.");
      setNewKey("");
      setNewContent("");
      setIsAdding(false);
      fetchMemories(searchQuery);
    } catch (err: any) {
      setStatusMessage(`Error adding memory: ${err.message}`);
    }
  };

  const handleDeleteMemory = async (id: string) => {
    try {
      await memoryApi.delete(id);
      setMemories((prev) => prev.filter((m) => m.id !== id));
      if (selectedMemory?.id === id) {
        const remaining = memories.filter((m) => m.id !== id);
        setSelectedMemory(remaining[0] || null);
      }
      setConfirmDeleteId(null);
    } catch (err: any) {
      console.warn("Delete memory error:", err);
    }
  };

  const handleSaveContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!contactName.trim() || !contactPhone.trim()) return;
    try {
      const res = await memoryApi.saveContact({
        name: contactName.trim(),
        phone: contactPhone.trim(),
        notes: contactNotes.trim(),
      });
      setContactName("");
      setContactPhone("");
      setContactNotes("");
      setIsAddingContact(false);
      await fetchContacts(searchQuery);
      setSelectedContact(res.contact);
      showTempStatus(`Saved contact '${res.contact.name}' (+${res.contact.phone}).`);
    } catch (err: any) {
      setStatusMessage(`Error saving contact: ${err.message}`);
    }
  };

  const startEditContact = (c: ContactItem) => {
    setIsEditingContact(true);
    setEditContactName(c.name);
    setEditContactPhone(c.raw_phone || c.phone);
    setEditContactNotes(c.notes || "");
  };

  const handleUpdateContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedContact) return;
    try {
      const res = await memoryApi.updateContact(selectedContact.id, {
        name: editContactName.trim(),
        phone: editContactPhone.trim(),
        notes: editContactNotes.trim(),
      });
      setIsEditingContact(false);
      await fetchContacts(searchQuery);
      setSelectedContact(res.contact);
      showTempStatus(`Updated contact '${res.contact.name}'.`);
    } catch (err: any) {
      setStatusMessage(`Error updating contact: ${err.message}`);
    }
  };

  const handleDeleteContact = async (id: string) => {
    try {
      await memoryApi.deleteContact(id);
      setConfirmDeleteId(null);
      setIsEditingContact(false);
      await fetchContacts(searchQuery);
      showTempStatus("Contact removed from Continuous Memory.");
    } catch (err: any) {
      setStatusMessage(`Error removing contact: ${err.message}`);
    }
  };

  const handleQuickTestWhatsApp = async (c: ContactItem) => {
    setSendingTest(true);
    try {
      const res = await toolsApi.execute("send_whatsapp", {
        parameters: { recipient: c.name, message: testWhatsAppMsg.trim() || "Hello!" },
        confirmed: true,
      });
      const verStatus = res.verification?.status || (res.success ? "SENT" : "FAILED");
      showTempStatus(
        res.success
          ? `WhatsApp dispatch (${verStatus}): ${res.message}`
          : `WhatsApp failed (${verStatus}): ${res.error || res.message}`
      );
    } catch (err: any) {
      showTempStatus(`WhatsApp dispatch error: ${err.message}`);
    } finally {
      setSendingTest(false);
    }
  };

  const categories = ["all", "personal", "preference", "fact", "instruction", "system"];

  const filtered = memories.filter((m) => {
    const matchesCat = selectedCategory === "all" || m.category.toLowerCase() === selectedCategory;
    const matchesQuery =
      searchQuery === "" ||
      (m.key || m.title || "").toLowerCase().includes(searchQuery.toLowerCase()) ||
      (m.content || "").toLowerCase().includes(searchQuery.toLowerCase());
    return matchesCat && matchesQuery;
  });

  return (
    <div className="fusion-modal-backdrop">
      <div className="fusion-modal-card" style={{ maxWidth: 940, height: "86vh" }}>
        {/* Workspace Top Header */}
        <div className="fusion-workspace-header">
          <div className="fusion-workspace-title-group">
            <h2 className="fusion-workspace-title">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#20E6D0" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
              </svg>
              <span>Long-Term Memory & Knowledge Base</span>
            </h2>
            <p className="fusion-workspace-subtitle">
              Persistent contextual recall, verified operator facts, behavioral preferences, and cognitive rules
            </p>
          </div>
          <div className="fusion-workspace-actions">
            {activeTab === "knowledge" ? (
              <button onClick={() => setIsAdding(!isAdding)} className="fusion-btn-primary">
                + New Knowledge Record
              </button>
            ) : (
              <button
                onClick={() => {
                  setIsAddingContact(!isAddingContact);
                  setIsEditingContact(false);
                }}
                className="fusion-btn-primary"
              >
                + Add Contact
              </button>
            )}
            <button onClick={onClose} className="fusion-modal-close-btn" title="Close Workspace">
              ✕
            </button>
          </div>
        </div>

        {/* Mode Switch Tabs */}
        <div style={{ display: "flex", gap: 8, marginBottom: 14, borderBottom: "1px solid var(--border-subtle)", paddingBottom: 10 }}>
          <button
            onClick={() => {
              setActiveTab("knowledge");
              setConfirmDeleteId(null);
            }}
            className={`fusion-btn-secondary ${activeTab === "knowledge" ? "active" : ""}`}
            style={{
              padding: "6px 14px",
              fontSize: 12,
              background: activeTab === "knowledge" ? "rgba(32, 230, 208, 0.15)" : undefined,
              borderColor: activeTab === "knowledge" ? "rgba(32, 230, 208, 0.4)" : undefined,
              color: activeTab === "knowledge" ? "#20E6D0" : undefined,
            }}
          >
            Knowledge Base ({memories.length})
          </button>
          <button
            onClick={() => {
              setActiveTab("contacts");
              setConfirmDeleteId(null);
            }}
            className={`fusion-btn-secondary ${activeTab === "contacts" ? "active" : ""}`}
            style={{
              padding: "6px 14px",
              fontSize: 12,
              background: activeTab === "contacts" ? "rgba(32, 230, 208, 0.15)" : undefined,
              borderColor: activeTab === "contacts" ? "rgba(32, 230, 208, 0.4)" : undefined,
              color: activeTab === "contacts" ? "#20E6D0" : undefined,
            }}
          >
            WhatsApp Contacts ({contacts.length})
          </button>
        </div>

        {statusMessage && (
          <div style={{ marginBottom: 12, padding: "8px 12px", borderRadius: 8, background: "rgba(0, 217, 255, 0.12)", border: "1px solid rgba(0, 217, 255, 0.3)", color: "#00D9FF", fontSize: 12 }}>
            {statusMessage}
          </div>
        )}

        {/* Search & Category Filter Toolbar */}
        <div style={{ display: "flex", gap: 10, alignItems: "center", marginBottom: 16 }}>
          <div className="fusion-search-bar" style={{ flex: 1, padding: "6px 12px" }}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ color: "var(--text-muted)" }}>
              <circle cx="11" cy="11" r="8" />
              <line x1="21" y1="21" x2="16.65" y2="16.65" />
            </svg>
            <input
              type="text"
              placeholder={activeTab === "contacts" ? "Search contact names, numbers, or notes..." : "Search knowledge keys, contents, or facts..."}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="fusion-search-input"
            />
          </div>

          {activeTab === "knowledge" && (
            <div style={{ display: "flex", gap: 4 }}>
              {categories.map((c) => (
                <button
                  key={c}
                  onClick={() => setSelectedCategory(c)}
                  className={`fusion-btn-secondary ${selectedCategory === c ? "active" : ""}`}
                  style={{
                    textTransform: "capitalize",
                    padding: "6px 10px",
                    fontSize: 11,
                    background: selectedCategory === c ? "rgba(32, 230, 208, 0.15)" : undefined,
                    borderColor: selectedCategory === c ? "rgba(32, 230, 208, 0.4)" : undefined,
                    color: selectedCategory === c ? "#20E6D0" : undefined,
                  }}
                >
                  {c}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Add Memory Inline Drawer */}
        {activeTab === "knowledge" && isAdding && (
          <form onSubmit={handleAddMemory} style={{ padding: 14, borderRadius: 10, background: "rgba(7, 17, 31, 0.8)", border: "1px solid var(--border-subtle)", marginBottom: 14, display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: "#F4F7FC" }}>Add Cognitive Knowledge Record</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 140px", gap: 10 }}>
              <input
                type="text"
                placeholder="Key / Topic (e.g., Preferred Language, Workspace Path)"
                value={newKey}
                onChange={(e) => setNewKey(e.target.value)}
                className="fusion-search-bar fusion-search-input"
                style={{ padding: "6px 10px", borderRadius: 8 }}
                required
              />
              <select
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
                style={{ background: "#07111F", border: "1px solid var(--border-subtle)", borderRadius: 8, color: "#F4F7FC", padding: "6px 8px", fontSize: 12 }}
              >
                <option value="personal">Personal</option>
                <option value="preference">Preference</option>
                <option value="fact">Fact</option>
                <option value="instruction">Instruction</option>
                <option value="system">System</option>
              </select>
            </div>
            <textarea
              rows={2}
              placeholder="Content / Fact detail..."
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
              className="fusion-search-bar fusion-search-input"
              style={{ padding: "6px 10px", borderRadius: 8, resize: "none" }}
              required
            />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" onClick={() => setIsAdding(false)} className="fusion-btn-secondary">
                Cancel
              </button>
              <button type="submit" className="fusion-btn-primary">
                Commit Memory
              </button>
            </div>
          </form>
        )}

        {/* Add Contact Inline Drawer */}
        {activeTab === "contacts" && isAddingContact && (
          <form onSubmit={handleSaveContact} style={{ padding: 14, borderRadius: 10, background: "rgba(7, 17, 31, 0.8)", border: "1px solid var(--border-subtle)", marginBottom: 14, display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: "#F4F7FC" }}>Save WhatsApp Contact</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <input
                type="text"
                placeholder="Contact Name (e.g., Me, Mom, Rahul)"
                value={contactName}
                onChange={(e) => setContactName(e.target.value)}
                className="fusion-search-bar fusion-search-input"
                style={{ padding: "6px 10px", borderRadius: 8 }}
                required
              />
              <input
                type="text"
                placeholder="Phone with Country Code (e.g., 91 91465 27077)"
                value={contactPhone}
                onChange={(e) => setContactPhone(e.target.value)}
                className="fusion-search-bar fusion-search-input"
                style={{ padding: "6px 10px", borderRadius: 8 }}
                required
              />
            </div>
            <input
              type="text"
              placeholder="Optional notes (role, relationship, preferred language)..."
              value={contactNotes}
              onChange={(e) => setContactNotes(e.target.value)}
              className="fusion-search-bar fusion-search-input"
              style={{ padding: "6px 10px", borderRadius: 8 }}
            />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" onClick={() => setIsAddingContact(false)} className="fusion-btn-secondary">
                Cancel
              </button>
              <button type="submit" className="fusion-btn-primary">
                Save Contact
              </button>
            </div>
          </form>
        )}

        {activeTab === "contacts" ? (
          <div className="fusion-split-view">
            {/* Contacts Master List */}
            <div className="fusion-split-master">
              {contacts.length === 0 ? (
                <div className="fusion-empty-state">
                  <div className="fusion-empty-title">No Saved Contacts</div>
                  <div className="fusion-empty-desc">
                    Add WhatsApp contacts here or tell Fusion in chat (e.g. &quot;save contact name is me and no. is 91 91465 27077&quot;).
                  </div>
                </div>
              ) : (
                contacts.map((c) => {
                  const isSelected = selectedContact?.id === c.id;
                  return (
                    <div
                      key={c.id}
                      onClick={() => {
                        setSelectedContact(c);
                        setIsEditingContact(false);
                        setConfirmDeleteId(null);
                      }}
                      style={{
                        padding: "10px 12px",
                        borderRadius: 8,
                        background: isSelected ? "rgba(32, 230, 208, 0.12)" : "rgba(255, 255, 255, 0.02)",
                        border: `1px solid ${isSelected ? "rgba(32, 230, 208, 0.35)" : "transparent"}`,
                        cursor: "pointer",
                        display: "flex",
                        flexDirection: "column",
                        gap: 4,
                        transition: "all 0.15s ease",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontSize: 13, fontWeight: 600, color: isSelected ? "#F4F7FC" : "var(--text-secondary)" }}>
                          {c.name}
                        </span>
                        <span className="fusion-badge cyan" style={{ fontSize: 10, fontFamily: "monospace" }}>
                          +{c.phone}
                        </span>
                      </div>
                      <div style={{ fontSize: 11, color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {c.notes || `WhatsApp direct URL ready (+${c.phone})`}
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {/* Contact Detail / Edit / Quick Test View */}
            <div className="fusion-split-detail">
              {selectedContact ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--border-subtle)", paddingBottom: 12 }}>
                    <div>
                      <h3 style={{ fontSize: 16, fontWeight: 700, color: "#F4F7FC" }}>{selectedContact.name}</h3>
                      <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                        <span className="fusion-badge cyan">+{selectedContact.phone}</span>
                        <span className="fusion-badge neutral">WHATSAPP CONTACT</span>
                      </div>
                    </div>

                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      {!isEditingContact && (
                        <button
                          onClick={() => startEditContact(selectedContact)}
                          className="fusion-btn-secondary"
                          style={{ padding: "4px 10px", fontSize: 11 }}
                        >
                          Edit
                        </button>
                      )}
                      {confirmDeleteId === selectedContact.id ? (
                        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                          <span style={{ fontSize: 11, color: "#f43f5e" }}>Confirm?</span>
                          <button
                            onClick={() => handleDeleteContact(selectedContact.id)}
                            className="fusion-btn-danger"
                            style={{ padding: "3px 8px", fontSize: 11 }}
                          >
                            Yes, Delete
                          </button>
                          <button
                            onClick={() => setConfirmDeleteId(null)}
                            className="fusion-btn-secondary"
                            style={{ padding: "3px 8px", fontSize: 11 }}
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={() => setConfirmDeleteId(selectedContact.id)}
                          className="fusion-btn-danger"
                          style={{ padding: "4px 10px", fontSize: 11 }}
                        >
                          Delete
                        </button>
                      )}
                    </div>
                  </div>

                  {isEditingContact ? (
                    <form onSubmit={handleUpdateContact} style={{ display: "flex", flexDirection: "column", gap: 10, padding: 12, borderRadius: 10, background: "rgba(0, 0, 0, 0.35)", border: "1px solid var(--border-subtle)" }}>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                        <input
                          type="text"
                          value={editContactName}
                          onChange={(e) => setEditContactName(e.target.value)}
                          placeholder="Name"
                          className="fusion-search-bar fusion-search-input"
                          style={{ padding: "6px 10px", borderRadius: 8 }}
                          required
                        />
                        <input
                          type="text"
                          value={editContactPhone}
                          onChange={(e) => setEditContactPhone(e.target.value)}
                          placeholder="Phone"
                          className="fusion-search-bar fusion-search-input"
                          style={{ padding: "6px 10px", borderRadius: 8 }}
                          required
                        />
                      </div>
                      <input
                        type="text"
                        value={editContactNotes}
                        onChange={(e) => setEditContactNotes(e.target.value)}
                        placeholder="Notes"
                        className="fusion-search-bar fusion-search-input"
                        style={{ padding: "6px 10px", borderRadius: 8 }}
                      />
                      <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                        <button type="button" onClick={() => setIsEditingContact(false)} className="fusion-btn-secondary">
                          Cancel
                        </button>
                        <button type="submit" className="fusion-btn-primary">
                          Save Changes
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                      <div style={{ padding: 12, borderRadius: 8, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)" }}>
                        <div style={{ fontSize: 10, color: "var(--text-muted)" }}>NORMALIZED PHONE</div>
                        <div style={{ fontSize: 13, fontFamily: "monospace", color: "#F4F7FC", marginTop: 2 }}>
                          +{selectedContact.phone}
                        </div>
                      </div>
                      <div style={{ padding: 12, borderRadius: 8, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)" }}>
                        <div style={{ fontSize: 10, color: "var(--text-muted)" }}>NOTES</div>
                        <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
                          {selectedContact.notes || "No notes recorded."}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Quick Test WhatsApp Action */}
                  <div style={{ padding: 14, borderRadius: 10, background: "rgba(0, 0, 0, 0.4)", border: "1px solid var(--border-subtle)", display: "flex", flexDirection: "column", gap: 10 }}>
                    <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-secondary)" }}>
                      QUICK WHATSAPP DISPATCH TEST
                    </div>
                    <div style={{ display: "flex", gap: 8 }}>
                      <input
                        type="text"
                        value={testWhatsAppMsg}
                        onChange={(e) => setTestWhatsAppMsg(e.target.value)}
                        placeholder="Message text..."
                        className="fusion-search-bar fusion-search-input"
                        style={{ flex: 1, padding: "6px 10px", borderRadius: 8 }}
                      />
                      <button
                        type="button"
                        disabled={sendingTest}
                        onClick={() => handleQuickTestWhatsApp(selectedContact)}
                        className="fusion-btn-primary"
                        style={{ whiteSpace: "nowrap" }}
                      >
                        {sendingTest ? "Dispatching..." : "Send Test Message"}
                      </button>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="fusion-empty-state">
                  <div className="fusion-empty-title">Select a Contact</div>
                  <div className="fusion-empty-desc">Choose a saved WhatsApp contact to inspect, edit, or dispatch a live verified test.</div>
                </div>
              )}
            </div>
          </div>
        ) : (
        /* Split View: List on left, details on right */
        <div className="fusion-split-view">
          {/* Master List */}
          <div className="fusion-split-master">
            {filtered.length === 0 ? (
              <div className="fusion-empty-state">
                <div className="fusion-empty-icon">
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                    <circle cx="12" cy="12" r="10" />
                    <line x1="12" y1="8" x2="12" y2="12" />
                    <line x1="12" y1="16" x2="12.01" y2="16" />
                  </svg>
                </div>
                <div className="fusion-empty-title">No Knowledge Records</div>
                <div className="fusion-empty-desc">
                  No memory records found matching your filters. Add a new record to train cognitive recall.
                </div>
              </div>
            ) : (
              filtered.map((m) => {
                const isSelected = selectedMemory?.id === m.id;
                return (
                  <div
                    key={m.id}
                    onClick={() => setSelectedMemory(m)}
                    style={{
                      padding: "10px 12px",
                      borderRadius: 8,
                      background: isSelected ? "rgba(32, 230, 208, 0.12)" : "rgba(255, 255, 255, 0.02)",
                      border: `1px solid ${isSelected ? "rgba(32, 230, 208, 0.35)" : "transparent"}`,
                      cursor: "pointer",
                      display: "flex",
                      flexDirection: "column",
                      gap: 4,
                      transition: "all 0.15s ease",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: 13, fontWeight: 600, color: isSelected ? "#F4F7FC" : "var(--text-secondary)" }}>
                        {m.key}
                      </span>
                      <span className="fusion-badge neutral" style={{ fontSize: 9.5 }}>
                        {m.category}
                      </span>
                    </div>
                    <div style={{ fontSize: 11.5, color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {m.content}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Detail View */}
          <div className="fusion-split-detail">
            {selectedMemory ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--border-subtle)", paddingBottom: 12 }}>
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 700, color: "#F4F7FC" }}>{selectedMemory.key}</h3>
                    <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                      <span className="fusion-badge cyan">{selectedMemory.category.toUpperCase()}</span>
                      <span className="fusion-badge neutral">Confidence: {Math.round((selectedMemory.confidence || 0.95) * 100)}%</span>
                      <span className="fusion-badge neutral">{selectedMemory.privacy || "private"}</span>
                    </div>
                  </div>

                  {confirmDeleteId === selectedMemory.id ? (
                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      <span style={{ fontSize: 11, color: "#f43f5e" }}>Confirm?</span>
                      <button
                        onClick={() => handleDeleteMemory(selectedMemory.id)}
                        className="fusion-btn-danger"
                        style={{ padding: "3px 8px", fontSize: 11 }}
                      >
                        Yes, Delete
                      </button>
                      <button
                        onClick={() => setConfirmDeleteId(null)}
                        className="fusion-btn-secondary"
                        style={{ padding: "3px 8px", fontSize: 11 }}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      onClick={() => setConfirmDeleteId(selectedMemory.id)}
                      className="fusion-btn-danger"
                      style={{ padding: "4px 10px", fontSize: 11 }}
                    >
                      Delete Record
                    </button>
                  )}
                </div>

                <div>
                  <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
                    KNOWLEDGE CONTENT
                  </div>
                  <div style={{ padding: 14, borderRadius: 10, background: "rgba(0, 0, 0, 0.4)", border: "1px solid var(--border-subtle)", fontSize: 13, lineHeight: 1.6, color: "#F4F7FC", whiteSpace: "pre-wrap" }}>
                    {selectedMemory.content}
                  </div>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  <div style={{ padding: 12, borderRadius: 8, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)" }}>
                    <div style={{ fontSize: 10, color: "var(--text-muted)" }}>RECORD IDENTIFIER</div>
                    <div style={{ fontSize: 12, fontFamily: "monospace", color: "var(--text-secondary)", marginTop: 2 }}>
                      {selectedMemory.id}
                    </div>
                  </div>
                  <div style={{ padding: 12, borderRadius: 8, background: "rgba(255, 255, 255, 0.02)", border: "1px solid var(--border-subtle)" }}>
                    <div style={{ fontSize: 10, color: "var(--text-muted)" }}>CREATED TIMESTAMP</div>
                    <div style={{ fontSize: 12, fontFamily: "monospace", color: "var(--text-secondary)", marginTop: 2 }}>
                      {new Date(selectedMemory.created_at || Date.now()).toLocaleString()}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="fusion-empty-state">
                <div className="fusion-empty-title">Select a Knowledge Record</div>
                <div className="fusion-empty-desc">Choose a memory from the list to inspect its associations and details.</div>
              </div>
            )}
          </div>
        </div>
        )}
      </div>
    </div>
  );
}
