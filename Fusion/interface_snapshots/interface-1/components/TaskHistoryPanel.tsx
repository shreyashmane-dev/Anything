"use client";

import React, { useEffect, useState } from "react";
import { memoryApi } from "@/lib/fusionApi";

export default function TaskHistoryPanel({ onClose }: { onClose: () => void }) {
  const [conversations, setConversations] = useState<any[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<any[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const convRes = await memoryApi.getConversations();
      setConversations(convRes.conversations || []);
    } catch (err) {
      console.error("Failed to load memory history:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) {
      setSearchResults(null);
      return;
    }
    try {
      const res = await memoryApi.search(searchQuery.trim());
      setSearchResults(res.results || []);
    } catch (err: any) {
      alert(`Search failed: ${err.message}`);
    }
  };

  const handleExport = async () => {
    try {
      const res = await memoryApi.exportData();
      setExportNotice(`Exported ${res.records_count} records to ${res.download_url}`);
    } catch (err: any) {
      alert(`Export failed: ${err.message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xl animate-fadeInScale">
      <div className="w-full max-w-4xl max-h-[85vh] bg-slate-950/90 backdrop-blur-2xl border border-slate-700/40 rounded-2xl p-6 flex flex-col shadow-2xl overflow-hidden font-sans">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-violet-400" />
              <span>Neural Memory Bank & Task History</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Episodic Recall · Semantic Search · Verified Knowledge Facts · User Memory
            </p>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full border border-slate-700/50 text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 flex items-center justify-center transition"
          >
            ✕
          </button>
        </div>

        {/* Search & Export Toolbar */}
        <div className="my-3 flex items-center justify-between gap-3">
          <form onSubmit={handleSearch} className="flex-1 flex space-x-2">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search conversation history & memories (English or Marathi)..."
              className="flex-1 bg-slate-950/80 border border-slate-700/50 rounded-xl px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500/60"
            />
            <button
              type="submit"
              className="px-4 py-2 bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-400 text-xs font-medium rounded-xl transition"
            >
              Search
            </button>
            {searchResults && (
              <button
                type="button"
                onClick={() => {
                  setSearchResults(null);
                  setSearchQuery("");
                }}
                className="px-3 py-2 border border-slate-700 text-slate-400 text-xs rounded-xl hover:text-slate-200 transition"
              >
                Clear
              </button>
            )}
          </form>
          <button
            onClick={handleExport}
            className="px-4 py-2 bg-slate-900/80 hover:bg-slate-800 border border-slate-700/60 text-slate-300 text-xs font-medium rounded-xl transition"
          >
            Export Memory
          </button>
        </div>

        {exportNotice && (
          <div className="mb-2 p-3 rounded-xl bg-blue-950/40 border border-blue-500/30 text-xs text-blue-200">
            {exportNotice}
          </div>
        )}

        {/* Content Stream */}
        <div className="flex-1 overflow-y-auto space-y-2 pr-2 scrollbar-thin">
          {searchResults ? (
            <div>
              <div className="text-xs text-blue-400 font-medium mb-2">
                Search Results ({searchResults.length})
              </div>
              {searchResults.length === 0 ? (
                <div className="text-xs text-slate-500 py-6 text-center">No matching memories found.</div>
              ) : (
                searchResults.map((item, idx) => (
                  <div key={idx} className="p-3.5 rounded-xl border border-slate-800 bg-slate-900/50 mb-2">
                    <div className="text-xs font-semibold text-slate-200">{item.title || item.role}</div>
                    <div className="text-xs text-slate-400 mt-1">{item.content || item.text}</div>
                  </div>
                ))
              )}
            </div>
          ) : (
            <div>
              <div className="text-xs text-slate-400 uppercase tracking-wider mb-2 font-medium">
                Recent Conversations ({conversations.length})
              </div>
              {loading ? (
                <div className="text-center py-12 text-sm text-slate-400 animate-pulse">
                  Recalling episodic conversation stream...
                </div>
              ) : conversations.length === 0 ? (
                <div className="text-center py-12 text-sm text-slate-500">
                  No conversation logs found in persistent memory database.
                </div>
              ) : (
                conversations.map((c) => (
                  <div
                    key={c.id}
                    className="p-3.5 rounded-xl border border-slate-800 bg-slate-900/40 hover:border-slate-700/60 transition flex items-center justify-between"
                  >
                    <div>
                      <div className="font-medium text-sm text-slate-200">{c.title || "Interactive Session"}</div>
                      <div className="text-xs text-slate-500 mt-0.5">
                        ID: {c.id} · Created: {c.created_at?.slice(0, 19).replace("T", " ")}
                      </div>
                    </div>
                    <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 uppercase font-medium">
                      Active
                    </span>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
