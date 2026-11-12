"use client";

import React, { useEffect, useState } from "react";
import { productivityApi } from "@/lib/fusionApi";

export default function ProductivityPanel({
  language,
  onClose,
}: {
  language: "en" | "mr";
  onClose: () => void;
}) {
  const [items, setItems] = useState<any[]>([]);
  const [dailyBriefing, setDailyBriefing] = useState<any>(null);
  const [newTitle, setNewTitle] = useState("");
  const [itemType, setItemType] = useState<"task" | "reminder" | "note">("task");
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    try {
      const itemsRes = await productivityApi.getItems();
      const briefRes = await productivityApi.getDailyBriefing(language);
      setItems(itemsRes.items || []);
      setDailyBriefing(briefRes);
    } catch (err) {
      console.error("Failed to load productivity items:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [language]);

  const handleCreateItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    try {
      await productivityApi.createItem({
        title: newTitle.trim(),
        item_type: itemType,
      });
      setNewTitle("");
      loadData();
    } catch (err: any) {
      alert(`Create error: ${err.message}`);
    }
  };

  const handleToggleStatus = async (item: any) => {
    const nextStatus = item.status === "completed" ? "pending" : "completed";
    try {
      await productivityApi.updateStatus(item.id, nextStatus);
      loadData();
    } catch (err: any) {
      alert(`Update error: ${err.message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xl animate-fadeInScale">
      <div className="w-full max-w-3xl max-h-[85vh] bg-slate-950/90 backdrop-blur-2xl border border-slate-700/40 rounded-2xl p-6 flex flex-col shadow-2xl overflow-hidden font-sans">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-blue-400" />
              <span>{language === "mr" ? "दैनंदिन उत्पादकता व कार्यसूची" : "Productivity Hub & Daily Briefing"}</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Tasks · Reminders · Notes · Marathi & English Language Support
            </p>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full border border-slate-700/50 text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 flex items-center justify-center transition"
          >
            ✕
          </button>
        </div>

        {/* Daily Briefing Banner */}
        {dailyBriefing && (
          <div className="my-3 p-4 rounded-xl border border-slate-800 bg-slate-900/50 space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="text-blue-400 font-medium">
                {language === "mr" ? "आजचा संक्षिप्त आढावा (Daily Briefing)" : "Today's Executive Briefing"}
              </span>
              <span className="text-slate-500">{dailyBriefing.date}</span>
            </div>
            <p className="text-xs text-slate-300 leading-relaxed">{dailyBriefing.summary}</p>
          </div>
        )}

        {/* Create Item Bar */}
        <form onSubmit={handleCreateItem} className="my-2 flex space-x-2">
          <select
            value={itemType}
            onChange={(e) => setItemType(e.target.value as any)}
            className="bg-slate-950/80 border border-slate-700/50 rounded-xl px-3 py-2 text-xs text-slate-200 focus:outline-none focus:border-blue-500/60"
          >
            <option value="task">Task</option>
            <option value="reminder">Reminder</option>
            <option value="note">Note</option>
          </select>
          <input
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder={
              language === "mr"
                ? "नवीन कार्य किंवा स्मरणपत्र जोडा..."
                : "Add new task, reminder, or note..."
            }
            className="flex-1 bg-slate-950/80 border border-slate-700/50 rounded-xl px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500/60"
          />
          <button
            type="submit"
            disabled={!newTitle.trim()}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium rounded-xl transition disabled:opacity-40"
          >
            Add Item
          </button>
        </form>

        {/* Items Stream */}
        <div className="flex-1 overflow-y-auto space-y-2 pr-2 scrollbar-thin">
          {loading ? (
            <div className="text-center py-12 text-sm text-slate-400 animate-pulse">
              Syncing productivity timeline...
            </div>
          ) : items.length === 0 ? (
            <div className="text-center py-12 text-sm text-slate-500">
              No pending productivity items found. Add one above or tell FUSION-AI via voice.
            </div>
          ) : (
            items.map((item) => (
              <div
                key={item.id}
                className={`p-3.5 rounded-xl border transition flex items-center justify-between ${
                  item.status === "completed"
                    ? "border-slate-800/50 bg-slate-950/40 opacity-60"
                    : "border-slate-800 bg-slate-900/40 hover:border-slate-700/60"
                }`}
              >
                <div className="flex items-center space-x-3">
                  <button
                    onClick={() => handleToggleStatus(item)}
                    className={`w-4 h-4 rounded border flex items-center justify-center transition ${
                      item.status === "completed"
                        ? "border-emerald-500 bg-emerald-500/20 text-emerald-400"
                        : "border-slate-600 hover:border-slate-400"
                    }`}
                  >
                    {item.status === "completed" && "✓"}
                  </button>
                  <div>
                    <div
                      className={`text-sm ${
                        item.status === "completed" ? "line-through text-slate-500" : "text-slate-200"
                      }`}
                    >
                      {item.title}
                    </div>
                    <div className="text-xs text-slate-500">
                      Type: {item.item_type?.toUpperCase()} · Due: {item.due_date || "Open"}
                    </div>
                  </div>
                </div>
                <span className="text-[11px] px-2 py-0.5 rounded-full border border-slate-700 text-slate-400 uppercase">
                  {item.status}
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
