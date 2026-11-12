"use client";

import React, { useState, useEffect, useCallback } from "react";
import { mcpApi } from "@/lib/fusionApi";

interface McpServer {
  id: string;
  name: string;
  description: string;
  transport_type: string;
  endpoint_or_command: string;
  args: string[];
  trust_status: string;
  is_enabled: boolean;
  health_status: string;
  is_connected: boolean;
  last_connected_at: string | null;
}

interface McpTool {
  id: string;
  name: string;
  original_name: string;
  description: string;
  schema: any;
  risk_level: string;
  requires_confirmation: boolean;
}

interface McpResource {
  id: string;
  name: string;
  uri: string;
  description: string;
  mime_type: string;
}

interface McpAuditLog {
  id: string;
  server_id: string;
  event_type: string;
  risk_level: string;
  details: any;
  timestamp: string;
}

interface McpPanelProps {
  onClose: () => void;
}

export default function McpPanel({ onClose }: McpPanelProps) {
  const [activeTab, setActiveTab] = useState<"servers" | "tools" | "resources" | "audit" | "add">("servers");
  const [servers, setServers] = useState<McpServer[]>([]);
  const [selectedServerId, setSelectedServerId] = useState<string | null>(null);
  const [tools, setTools] = useState<McpTool[]>([]);
  const [resources, setResources] = useState<McpResource[]>([]);
  const [auditLogs, setAuditLogs] = useState<McpAuditLog[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  // Form states for adding server
  const [formId, setFormId] = useState("");
  const [formName, setFormName] = useState("");
  const [formDesc, setFormDesc] = useState("");
  const [formTransport, setFormTransport] = useState<"stdio" | "sse">("stdio");
  const [formEndpoint, setFormEndpoint] = useState("");
  const [formArgs, setFormArgs] = useState("");

  const fetchServers = useCallback(async () => {
    try {
      setLoading(true);
      const data = await mcpApi.listServers();
      setServers(data.servers || []);
      if (data.servers?.length > 0 && !selectedServerId) {
        setSelectedServerId(data.servers[0].id);
      }
    } catch {
    } finally {
      setLoading(false);
    }
  }, [selectedServerId]);

  const fetchServerDetails = useCallback(async (serverId: string) => {
    try {
      const [tData, rData] = await Promise.all([
        mcpApi.listTools(serverId),
        mcpApi.listResources(serverId),
      ]);
      setTools(tData.tools || []);
      setResources(rData.resources || []);
    } catch {}
  }, []);

  const fetchAuditLogs = useCallback(async () => {
    try {
      const data = await mcpApi.listAuditLogs(undefined, 30);
      setAuditLogs(data.logs || []);
    } catch {}
  }, []);

  useEffect(() => {
    fetchServers();
    fetchAuditLogs();
  }, [fetchServers, fetchAuditLogs]);

  useEffect(() => {
    if (selectedServerId) {
      fetchServerDetails(selectedServerId);
    }
  }, [selectedServerId, fetchServerDetails]);

  const handleConnect = async (serverId: string) => {
    try {
      setActionMessage(`Connecting to ${serverId}...`);
      await mcpApi.connect(serverId);
      setActionMessage(`Connected to ${serverId} successfully.`);
      fetchServers();
      fetchServerDetails(serverId);
    } catch (e: any) {
      setActionMessage(`Connect error: ${e.message}`);
    }
  };

  const handleDisconnect = async (serverId: string) => {
    try {
      await mcpApi.disconnect(serverId);
      setActionMessage(`Disconnected ${serverId}.`);
      fetchServers();
    } catch (e: any) {
      setActionMessage(`Disconnect error: ${e.message}`);
    }
  };

  const handleTrustChange = async (serverId: string, targetStatus: string) => {
    try {
      await mcpApi.updateTrust(serverId, targetStatus, "Operator manual approval from Cockpit");
      setActionMessage(`Server ${serverId} trust updated to ${targetStatus}.`);
      fetchServers();
      fetchAuditLogs();
    } catch (e: any) {
      setActionMessage(`Trust error: ${e.message}`);
    }
  };

  const handleAddServer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formId || !formName || !formEndpoint) return;
    try {
      const parsedArgs = formArgs.trim() ? formArgs.split(" ") : [];
      await mcpApi.registerServer({
        id: formId,
        name: formName,
        description: formDesc,
        transport_type: formTransport,
        endpoint_or_command: formEndpoint,
        args: parsedArgs,
        env: {},
      });
      setActionMessage(`Server '${formId}' registered successfully in UNTRUSTED state.`);
      setFormId("");
      setFormName("");
      setFormDesc("");
      setFormEndpoint("");
      setFormArgs("");
      fetchServers();
      setActiveTab("servers");
    } catch (e: any) {
      setActionMessage(`Registration error: ${e.message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-md">
      <div className="flex flex-col w-full max-w-5xl h-[85vh] bg-[#0c121e]/90 border border-cyan-500/30 rounded-2xl shadow-2xl overflow-hidden font-sans">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-cyan-500/20 bg-slate-900/40">
          <div className="flex items-center gap-3">
            <div className="w-3 h-3 rounded-full bg-emerald-400 animate-pulse shadow-[0_0_8px_#34d399]" />
            <h2 className="text-xl font-bold tracking-wide text-white">
              MCP INTEGRATIONS & CONTROLLED AGENTS <span className="text-xs px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">PHASE 7</span>
            </h2>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition"
          >
            ✕
          </button>
        </div>

        {/* Action feedback bar */}
        {actionMessage && (
          <div className="px-6 py-2 text-xs font-mono bg-cyan-950/60 border-b border-cyan-500/30 text-cyan-300 flex justify-between items-center">
            <span>[*] {actionMessage}</span>
            <button onClick={() => setActionMessage(null)} className="text-slate-400 hover:text-white">✕</button>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="flex border-b border-white/10 bg-slate-950/60 px-6 gap-2 pt-2">
          {[
            { id: "servers", label: `Servers (${servers.length})` },
            { id: "tools", label: `Discovered Tools (${tools.length})` },
            { id: "resources", label: `Resources (${resources.length})` },
            { id: "audit", label: "Security Audit" },
            { id: "add", label: "+ Add Server" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`px-4 py-2.5 text-xs font-semibold uppercase tracking-wider transition border-b-2 ${
                activeTab === tab.id
                  ? "border-cyan-400 text-cyan-400 bg-cyan-500/10"
                  : "border-transparent text-slate-400 hover:text-slate-200 hover:bg-white/5"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto p-6 bg-gradient-to-b from-slate-900/30 to-black/40">
          {activeTab === "servers" && (
            <div className="space-y-4">
              {servers.length === 0 ? (
                <div className="py-16 text-center text-slate-400">
                  <p className="text-sm">No external MCP servers configured yet.</p>
                  <button
                    onClick={() => setActiveTab("add")}
                    className="mt-4 px-4 py-2 bg-cyan-600/30 border border-cyan-400 text-cyan-300 rounded-lg text-xs hover:bg-cyan-600/50 transition"
                  >
                    + Register Your First MCP Server
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {servers.map((srv) => (
                    <div
                      key={srv.id}
                      onClick={() => setSelectedServerId(srv.id)}
                      className={`p-4 rounded-xl border transition cursor-pointer ${
                        selectedServerId === srv.id
                          ? "bg-cyan-950/40 border-cyan-400 shadow-[0_0_15px_rgba(6,182,212,0.15)]"
                          : "bg-slate-900/40 border-white/10 hover:border-white/20"
                      }`}
                    >
                      <div className="flex items-start justify-between">
                        <div>
                          <h3 className="text-sm font-bold text-white flex items-center gap-2">
                            {srv.name}
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                              {srv.transport_type}
                            </span>
                          </h3>
                          <p className="text-xs text-slate-400 mt-1">{srv.description || "No description provided."}</p>
                          <p className="text-[11px] font-mono text-cyan-300 mt-2 truncate max-w-sm">
                            {srv.endpoint_or_command} {srv.args?.join(" ")}
                          </p>
                        </div>
                        <div className="text-right">
                          <span
                            className={`text-[10px] px-2 py-0.5 rounded font-bold uppercase tracking-wider border ${
                              srv.trust_status === "APPROVED"
                                ? "bg-emerald-950/80 border-emerald-500 text-emerald-400"
                                : srv.trust_status === "UNTRUSTED"
                                ? "bg-amber-950/80 border-amber-500 text-amber-400"
                                : "bg-rose-950/80 border-rose-500 text-rose-400"
                            }`}
                          >
                            {srv.trust_status}
                          </span>
                          <div className="mt-2 text-[10px] flex items-center justify-end gap-1 text-slate-400">
                            <span
                              className={`w-2 h-2 rounded-full ${
                                srv.is_connected ? "bg-emerald-400 shadow-[0_0_6px_#34d399]" : "bg-slate-600"
                              }`}
                            />
                            {srv.is_connected ? "Online" : "Disconnected"}
                          </div>
                        </div>
                      </div>

                      {/* Control buttons */}
                      <div className="mt-4 pt-3 border-t border-white/5 flex flex-wrap gap-2 justify-end">
                        {srv.is_connected ? (
                          <button
                            onClick={(e) => { e.stopPropagation(); handleDisconnect(srv.id); }}
                            className="px-2.5 py-1 text-xs rounded bg-slate-800 border border-slate-700 text-slate-300 hover:bg-slate-700"
                          >
                            Disconnect
                          </button>
                        ) : (
                          <button
                            onClick={(e) => { e.stopPropagation(); handleConnect(srv.id); }}
                            className="px-2.5 py-1 text-xs rounded bg-cyan-900/50 border border-cyan-500 text-cyan-300 hover:bg-cyan-800"
                          >
                            Connect & Probe
                          </button>
                        )}

                        {srv.trust_status !== "APPROVED" ? (
                          <button
                            onClick={(e) => { e.stopPropagation(); handleTrustChange(srv.id, "APPROVED"); }}
                            className="px-2.5 py-1 text-xs rounded bg-emerald-900/40 border border-emerald-500 text-emerald-300 hover:bg-emerald-800"
                          >
                            Approve Server
                          </button>
                        ) : (
                          <button
                            onClick={(e) => { e.stopPropagation(); handleTrustChange(srv.id, "REVOKED"); }}
                            className="px-2.5 py-1 text-xs rounded bg-rose-900/40 border border-rose-500 text-rose-300 hover:bg-rose-800"
                          >
                            Revoke Trust
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "tools" && (
            <div className="space-y-4">
              <div className="flex justify-between items-center mb-2">
                <span className="text-xs text-slate-400">
                  Target Server: <strong className="text-white">{selectedServerId || "None"}</strong>
                </span>
                <span className="text-xs text-slate-400">Total Capabilities: {tools.length}</span>
              </div>
              {tools.length === 0 ? (
                <div className="py-12 text-center text-slate-500 text-sm">
                  No tools discovered for this server. Connect to discover available capabilities.
                </div>
              ) : (
                <div className="space-y-3">
                  {tools.map((t) => (
                    <div key={t.id} className="p-4 rounded-xl bg-slate-900/50 border border-white/10">
                      <div className="flex items-start justify-between">
                        <div>
                          <span className="text-sm font-mono font-bold text-cyan-400">{t.name}</span>
                          <span className="text-xs text-slate-500 ml-2 font-mono">({t.original_name})</span>
                          <p className="text-xs text-slate-300 mt-1">{t.description}</p>
                        </div>
                        <div className="flex items-center gap-2">
                          <span
                            className={`text-[10px] px-2 py-0.5 rounded font-bold uppercase ${
                              t.risk_level === "CRITICAL"
                                ? "bg-rose-950 text-rose-400 border border-rose-800"
                                : t.risk_level === "MEDIUM"
                                ? "bg-amber-950 text-amber-400 border border-amber-800"
                                : "bg-emerald-950 text-emerald-400 border border-emerald-800"
                            }`}
                          >
                            {t.risk_level}
                          </span>
                          {t.requires_confirmation && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-purple-950 text-purple-300 border border-purple-800 font-bold">
                              CONFIRMATION REQUIRED
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="mt-3 bg-black/40 p-2.5 rounded-lg border border-white/5">
                        <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block mb-1">
                          Parameters Schema:
                        </span>
                        <pre className="text-[11px] font-mono text-slate-300 overflow-x-auto max-h-32">
                          {JSON.stringify(t.schema, null, 2)}
                        </pre>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "resources" && (
            <div className="space-y-3">
              {resources.length === 0 ? (
                <div className="py-12 text-center text-slate-500 text-sm">
                  No resources discovered for server {selectedServerId || "None"}.
                </div>
              ) : (
                resources.map((r) => (
                  <div key={r.id} className="p-4 rounded-xl bg-slate-900/50 border border-white/10 flex justify-between items-center">
                    <div>
                      <h4 className="text-sm font-bold text-white">{r.name}</h4>
                      <p className="text-xs text-slate-400 font-mono mt-0.5">{r.uri}</p>
                      <p className="text-xs text-slate-500 mt-1">{r.description}</p>
                    </div>
                    <span className="text-xs font-mono text-cyan-400 px-2 py-1 bg-cyan-950/60 rounded border border-cyan-800">
                      {r.mime_type}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "audit" && (
            <div className="space-y-2">
              {auditLogs.length === 0 ? (
                <div className="py-12 text-center text-slate-500 text-sm">No MCP audit logs recorded yet.</div>
              ) : (
                auditLogs.map((log) => (
                  <div key={log.id} className="p-3 rounded-lg bg-slate-950/80 border border-white/5 text-xs font-mono flex items-center justify-between">
                    <div>
                      <span className="text-cyan-400 font-bold">[{log.event_type}]</span>
                      <span className="text-slate-300 ml-2">Server: {log.server_id}</span>
                      <span className="text-slate-500 ml-2">({JSON.stringify(log.details)})</span>
                    </div>
                    <span className="text-[10px] text-slate-500">{new Date(log.timestamp).toLocaleTimeString()}</span>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "add" && (
            <form onSubmit={handleAddServer} className="max-w-xl mx-auto space-y-4 bg-slate-900/60 p-6 rounded-2xl border border-white/10">
              <h3 className="text-base font-bold text-white mb-2">Register New MCP Capability Server</h3>
              <div>
                <label className="text-xs text-slate-400 block mb-1">Server ID (Unique Slug)</label>
                <input
                  type="text"
                  value={formId}
                  onChange={(e) => setFormId(e.target.value)}
                  placeholder="e.g. filesystem-server, github-mcp"
                  className="w-full px-3 py-2 bg-black/50 border border-white/10 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                  required
                />
              </div>
              <div>
                <label className="text-xs text-slate-400 block mb-1">Display Name</label>
                <input
                  type="text"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  placeholder="e.g. Local Filesystem Provider"
                  className="w-full px-3 py-2 bg-black/50 border border-white/10 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                  required
                />
              </div>
              <div>
                <label className="text-xs text-slate-400 block mb-1">Transport Type</label>
                <select
                  value={formTransport}
                  onChange={(e) => setFormTransport(e.target.value as any)}
                  className="w-full px-3 py-2 bg-black/50 border border-white/10 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                >
                  <option value="stdio">Local Standard I/O (stdio)</option>
                  <option value="sse">Remote HTTP / Server-Sent Events (sse)</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-slate-400 block mb-1">
                  {formTransport === "stdio" ? "Executable / Command (must be in allowed list)" : "Endpoint URL (http/https)"}
                </label>
                <input
                  type="text"
                  value={formEndpoint}
                  onChange={(e) => setFormEndpoint(e.target.value)}
                  placeholder={formTransport === "stdio" ? "python or node" : "http://localhost:8080/mcp"}
                  className="w-full px-3 py-2 bg-black/50 border border-white/10 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                  required
                />
              </div>
              {formTransport === "stdio" && (
                <div>
                  <label className="text-xs text-slate-400 block mb-1">Command Arguments (space-separated)</label>
                  <input
                    type="text"
                    value={formArgs}
                    onChange={(e) => setFormArgs(e.target.value)}
                    placeholder="-m my_mcp_package --port 0"
                    className="w-full px-3 py-2 bg-black/50 border border-white/10 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400"
                  />
                </div>
              )}
              <div>
                <label className="text-xs text-slate-400 block mb-1">Description (Optional)</label>
                <textarea
                  value={formDesc}
                  onChange={(e) => setFormDesc(e.target.value)}
                  placeholder="What capabilities does this MCP server provide?"
                  className="w-full px-3 py-2 bg-black/50 border border-white/10 rounded-lg text-sm text-white focus:outline-none focus:border-cyan-400 h-20"
                />
              </div>
              <button
                type="submit"
                className="w-full py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold rounded-lg text-sm shadow-lg transition"
              >
                Register MCP Server
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
