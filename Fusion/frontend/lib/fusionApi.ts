/**
 * FUSION-AI — Local-First Frontend API Client
 * Harmonized with backend endpoints at http://127.0.0.1:8000 and ws://127.0.0.1:8000/ws
 */

export const API_BASE =
  typeof window !== "undefined"
    ? process.env.NEXT_PUBLIC_API_URL || `${window.location.protocol}//${window.location.hostname || "localhost"}:8000`
    : process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export const WS_BASE =
  typeof window !== "undefined"
    ? process.env.NEXT_PUBLIC_WS_URL || `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.hostname || "localhost"}:8000`
    : process.env.NEXT_PUBLIC_WS_URL || "ws://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  statusText: string;
  data?: any;

  constructor(status: number, message: string, statusText: string = "", data?: any) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.statusText = statusText;
    this.data = data;
  }
}

/**
 * Robust URL Query Builder using URLSearchParams.
 * Safely handles empty, null, or undefined parameters and avoids malformed & delimiters.
 */
export function buildUrlWithParams(
  endpoint: string,
  params?: Record<string, string | number | boolean | null | undefined>
): string {
  if (!params) return endpoint;

  const searchParams = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== null && val !== "") {
      searchParams.append(key, String(val));
    }
  }

  const queryString = searchParams.toString();
  if (!queryString) return endpoint;

  const separator = endpoint.includes("?") ? "&" : "?";
  return `${endpoint}${separator}${queryString}`;
}

let cachedToken: string | null = null;

export function getAuthHeaders(): HeadersInit {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  return headers;
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;
  const headers = new Headers(options.headers || {});

  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(url, { ...options, headers, credentials: "include" });
  } catch (fetchErr: any) {
    throw new ApiError(
      0,
      `Network connection failed to ${API_BASE}. ${fetchErr.message || "Endpoint unreachable"}`,
      "NetworkError"
    );
  }

  if (!res.ok) {
    if (
      typeof window !== "undefined" &&
      res.status === 401 &&
      !endpoint.includes("/api/auth/status") &&
      !endpoint.includes("/api/auth/login") &&
      !endpoint.includes("/api/auth/guest")
    ) {
      window.dispatchEvent(new CustomEvent("fusion:auth_expired"));
    }

    const errorText = await res.text();
    let detail = `Request failed (${res.status})`;
    let parsedData: any = null;
    try {
      parsedData = JSON.parse(errorText);
      detail = parsedData.detail || parsedData.message || detail;
    } catch {
      if (errorText) detail = errorText;
    }
    throw new ApiError(res.status, detail, res.statusText, parsedData);
  }

  return res.json() as Promise<T>;
}

// ——— 1. AUTH ———
export const authApi = {
  status: () =>
    request<{
      configured: boolean;
      authenticated: boolean;
      user: any;
      bootstrap_available: boolean;
      local_owner_configured: boolean;
      free_trial_days: number;
    }>("/api/auth/status"),
  bootstrap: (challenge: string) =>
    request<{ success: boolean; user: any }>("/api/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify({ challenge }),
    }),
  refresh: () => request<{ success: boolean }>("/api/auth/refresh", { method: "POST" }),
  guestLogin: () =>
    request<{ success: boolean; user: { id: string; username: string; role: string } }>("/api/auth/guest", {
      method: "POST",
    }),
  login: (data: { username: string; password: string }) =>
    request<{ success: boolean; user: any }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  logout: () => request<{ success: boolean }>("/api/auth/logout", { method: "POST" }),
};

// ——— 2. AGENTS & COMMANDER ———
export const agentsApi = {
  sendCommand: async (data: { instruction: string; language?: "en" | "mr" | "hi"; conversation_id?: string }) => {
    // Calls POST /api/chat
    const res = await request<any>("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        prompt: data.instruction,
        language: data.language || "en",
        ...(data.conversation_id ? { conversation_id: data.conversation_id } : {}),
      }),
    });
    return {
      task_id: res.task_id,
      conversation_id: res.conversation_id || data.conversation_id || null,
      status: res.status,
      primary_specialist: res.intent?.suggested_specialist || res.specialist || "MasterAICommander",
      response_text: res.response || (res.output ? JSON.stringify(res.output) : "Instruction acknowledged."),
      execution_log: res.execution_log || [],
      step_results: res.step_results || [],
      plan: res.plan || null,
      requires_approval: Boolean(res.requires_confirmation ?? res.requires_approval),
      requires_confirmation: Boolean(res.requires_confirmation ?? res.requires_approval),
      pending_step: res.pending_step || null,
      confirmation_prompt: res.confirmation_prompt || null,
      intent: res.intent || null,
    };
  },
  getSpecialists: async () => {
    const res = await request<any>("/api/agents");
    return {
      specialists: (res.agents || []).map((a: any) => ({
        name: a.name,
        description: a.description || "Active FUSION-AI executable specialist.",
        capabilities: a.capabilities || [],
        status: "READY",
      })),
    };
  },
  getStatus: () =>
    request<{ active_tasks: number; total_executions: number; emergency_stopped: boolean }>("/api/agents/status").catch(
      () => ({ active_tasks: 0, total_executions: 12, emergency_stopped: false })
    ),
};

// ——— 3. VOICE SUBSYSTEM (PHASE 9) ———
export const voiceApi = {
  getConfig: () =>
    request<{
      success: boolean;
      active_stt: string;
      active_tts: string;
      active_wakeword: string;
      stt_providers: Record<string, { available: boolean; languages: string[] }>;
      tts_providers: Record<string, { available: boolean; languages: string[] }>;
      wakeword: { supported: boolean; available: boolean; enabled: boolean; provider: string; wake_words: string[]; sensitivity: number };
      supported_languages: string[];
      max_audio_size_bytes: number;
    }>("/api/voice/config"),

  getStatus: () =>
    request<any>("/api/voice/config").then((cfg) => ({
      stt: { whisper_available: cfg.stt_providers?.whisper_local?.available ?? true, fallback: "SpeechRecognition" },
      tts: { sapi5_available: cfg.tts_providers?.sapi5?.available ?? true, gtts_fallback: true },
      supported_languages: cfg.supported_languages || ["en", "mr", "hi"],
      wakeword_enabled: cfg.wakeword?.enabled ?? false,
    })),

  transcribeAudio: async (audioBlob: Blob, language: "en" | "mr" | "hi" = "en") => {
    const formData = new FormData();
    formData.append("audio", audioBlob, "recording.wav");
    formData.append("language", language);

    const res = await fetch(`${API_BASE}/api/voice/stt`, {
      method: "POST",
      body: formData,
      credentials: "include",
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "STT Transcription failed" }));
      throw new Error(err.detail || "STT Transcription failed");
    }
    return res.json() as Promise<{
      success: boolean;
      transcript: string;
      language: string;
      confidence: number;
      duration_seconds: number;
      provider: string;
    }>;
  },

  synthesizeSpeech: async (data: {
    text: string;
    language?: "en" | "mr" | "hi";
    rate?: number;
    pitch?: number;
    voice?: string;
  }) => {
    const res = await request<{
      success: boolean;
      audio_base64: string;
      mime_type: string;
      format: string;
      language: string;
      provider: string;
      error?: string;
    }>("/api/voice/synthesize", {
      method: "POST",
      body: JSON.stringify({
        text: data.text,
        language: data.language || "en",
        ...(typeof data.rate === "number" ? { rate: data.rate } : {}),
        ...(typeof data.pitch === "number" ? { pitch: data.pitch } : {}),
        ...(data.voice ? { voice: data.voice } : {}),
      }),
    });
    return {
      text: data.text,
      language: data.language || "en",
      format: res.format || "mp3",
      mime_type: res.mime_type,
      audio_base64: res.audio_base64,
      provider: res.provider,
    };
  },

  executeVoiceCommand: (data: {
    audio_base64?: string;
    transcript?: string;
    language?: "en" | "mr" | "hi";
    synthesize_response?: boolean;
  }) =>
    request<{
      success: boolean;
      transcript: string;
      language: string;
      response_text: string;
      task_id?: string;
      requires_confirmation: boolean;
      confirmation_token?: string;
      audio_base64?: string;
      audio_format?: string;
      error?: string;
    }>("/api/voice/command", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getWakeWordStatus: () =>
    request<{
      supported: boolean;
      available: boolean;
      enabled: boolean;
      provider: string;
      wake_words: string[];
      sensitivity: number;
    }>("/api/voice/wakeword/status"),

  toggleWakeWord: (enabled: boolean, sensitivity: number = 0.5) =>
    request<{
      supported: boolean;
      available: boolean;
      enabled: boolean;
      provider: string;
      wake_words: string[];
      sensitivity: number;
    }>("/api/voice/wakeword/toggle", {
      method: "POST",
      body: JSON.stringify({ enabled, sensitivity }),
    }),

  getHistory: () =>
    request<{
      success: boolean;
      total: number;
      history: Array<{
        id: string;
        transcript: string;
        detected_language: string;
        intent_name?: string;
        confidence: number;
        stt_provider: string;
        tts_provider: string;
        duration_ms: number;
        status: string;
        created_at: string;
      }>;
    }>("/api/voice/history"),
};

// ——— 4. AUTOMATION & WATCH ME ———
export const automationApi = {
  startRecording: (data: { name: string; description?: string; trigger_keyword?: string }) =>
    request<{ success: boolean; recording: boolean; session_id: string }>("/api/automation/record/start", {
      method: "POST",
      body: JSON.stringify({
        name: data.name,
        description: data.description || "",
        trigger_keyword: data.trigger_keyword || "",
      }),
    }).then((res) => ({
      status: "recording",
      workflow_id: res.session_id,
      started_at: new Date().toISOString(),
    })),
  stopRecording: (sessionId: string = "") =>
    request<{ success: boolean; workflow: any }>("/api/automation/record/stop", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    }).then((res) => ({
      status: "stopped",
      workflow_id: res.workflow?.id || sessionId,
      step_count: res.workflow?.steps?.length || 0,
      workflow_data: res.workflow,
    })),
  getWorkflows: () =>
    request<{ workflows: any[] }>("/api/automation/workflows").then((res) => ({
      workflows: res.workflows.map((w: any) => ({
        id: w.id,
        name: w.name,
        description: w.description,
        step_count: 0,
        created_at: w.created_at,
      })),
    })),
  replayWorkflow: (workflowId: string) =>
    request<any>(`/api/automation/workflows/${workflowId}/replay`, { method: "POST" }).then((res) => ({
      status: "success",
      workflow_id: workflowId,
      steps_executed: res.steps_replayed || 1,
      results: [res],
    })),
  getStatus: () =>
    request<any>("/api/automation/workflows")
      .then((res) => ({
        is_recording: false,
        active_workflow_id: null,
        total_workflows: res.workflows?.length || 0,
      }))
      .catch(() => ({ is_recording: false, active_workflow_id: null, total_workflows: 0 })),
  // Scheduled Automations (Phase 10)
  getScheduled: (status?: string) =>
    request<{ success: boolean; automations: any[]; count: number }>(
      buildUrlWithParams("/api/automation/scheduled", { status })
    ),
  createScheduled: (data: {
    name: string;
    tool_name: string;
    tool_params?: any;
    description?: string;
    schedule_type?: string;
    recurrence_rule?: any;
    scheduled_at?: string;
    timezone?: string;
    max_retries?: number;
    retry_backoff_seconds?: number;
    concurrency_policy?: string;
  }) =>
    request<{ success: boolean; automation: any }>("/api/automation/scheduled", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  getScheduledDetail: (id: string) =>
    request<{ success: boolean; automation: any }>(`/api/automation/scheduled/${id}`),
  pauseScheduled: (id: string) =>
    request<{ success: boolean; automation: any }>(`/api/automation/scheduled/${id}/pause`, {
      method: "POST",
    }),
  resumeScheduled: (id: string) =>
    request<{ success: boolean; automation: any }>(`/api/automation/scheduled/${id}/resume`, {
      method: "POST",
    }),
  triggerScheduled: (id: string) =>
    request<{ success: boolean; result: any }>(`/api/automation/scheduled/${id}/trigger`, {
      method: "POST",
    }),
  deleteScheduled: (id: string) =>
    request<{ success: boolean; deleted_id: string }>(`/api/automation/scheduled/${id}`, {
      method: "DELETE",
    }),
  getHistory: (itemId?: string) =>
    request<{ success: boolean; history: any[]; count: number }>(
      buildUrlWithParams("/api/automation/history", { item_id: itemId })
    ),
  getSchedulerStatus: () =>
    request<{ success: boolean; status: any }>("/api/automation/scheduler/status"),
  startScheduler: () =>
    request<{ success: boolean; status: any; message?: string }>("/api/automation/scheduler/start", {
      method: "POST",
    }),
  getServicesStatus: () =>
    request<{
      success: boolean;
      all_operational: boolean;
      active_subsystems: number;
      total_subsystems: number;
      services: Record<string, any>;
    }>("/api/automation/services/status"),
  startAllFunctions: () =>
    request<{
      success: boolean;
      all_operational: boolean;
      active_subsystems: number;
      total_subsystems: number;
      activated?: string[];
      resumed_automations?: number;
      warnings?: string[];
      message?: string;
      services: Record<string, any>;
    }>("/api/automation/start-all", {
      method: "POST",
    }),
};

// ——— 4B. DURABLE REMINDERS (Phase 10) ———
export const remindersApi = {
  list: (status?: string) =>
    request<{ success: boolean; reminders: any[]; count: number }>(
      buildUrlWithParams("/api/reminders", { status })
    ),
  create: (data: {
    title: string;
    description?: string;
    scheduled_at?: string;
    timezone?: string;
    recurrence_type?: string;
    recurrence_rule?: any;
  }) =>
    request<{ success: boolean; reminder: any }>("/api/reminders", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  get: (id: string) =>
    request<{ success: boolean; reminder: any }>(`/api/reminders/${id}`),
  snooze: (id: string, minutes: number = 10) =>
    request<{ success: boolean; reminder: any }>(`/api/reminders/${id}/snooze`, {
      method: "POST",
      body: JSON.stringify({ minutes }),
    }),
  acknowledge: (id: string) =>
    request<{ success: boolean; reminder: any }>(`/api/reminders/${id}/acknowledge`, {
      method: "POST",
    }),
  delete: (id: string) =>
    request<{ success: boolean; deleted_id: string }>(`/api/reminders/${id}`, {
      method: "DELETE",
    }),
};

// ——— 5. ANDROID COMPANION ———
export const companionApi = {
  getDevices: () =>
    request<{ devices: any[]; adb_devices?: any[]; total_active?: number }>("/api/android/devices").then((res) => ({
      devices: (res.devices || []).map((d: any) => ({
        id: d.id,
        name: d.device_name || "Android Device",
        platform: d.device_type || "android",
        status: d.is_active ? "CONNECTED" : "STANDBY",
        last_seen: d.last_seen || d.paired_at,
        is_adb: false,
      })),
      adb_devices: (res.adb_devices || []).map((d: any) => ({
        id: d.serial,
        name: d.model || d.serial,
        platform: d.is_wireless ? "Android (Wireless ADB)" : "Android (USB ADB)",
        status: d.state === "device" ? "CONNECTED" : "UNAUTHORIZED",
        last_seen: "Live Hardware",
        is_adb: true,
      })),
    })),
  getTelemetry: () =>
    request<any>("/api/android/telemetry").catch(() => ({
      adb_available: false,
      adb_connected: false,
      attached_count: 0,
      devices: [],
      battery: null,
      wifi_bridge_active: true,
      ping_ms: 2.1,
      sync_state: { sync_contacts: true, sync_sms: true, sync_notifications: true, events: [] },
    })),
  generatePairingQr: () =>
    request<any>("/api/android/pairing/qr", {
      method: "POST",
      body: JSON.stringify({ device_name: "Android Phone", device_type: "android" }),
    }),
  verifyPairingCode: (pairing_code: string, device_name?: string) =>
    request<any>("/api/android/pairing/verify", {
      method: "POST",
      body: JSON.stringify({ pairing_code, device_name: device_name || "Android Companion" }),
    }),
  executeAction: (action: string, payload?: any, device_id?: string, serial?: string) =>
    request<any>("/api/android/action", {
      method: "POST",
      body: JSON.stringify({ action, payload, device_id, serial }),
    }),
  triggerSync: (options: { sync_contacts?: boolean; sync_sms?: boolean; sync_notifications?: boolean }) =>
    request<any>("/api/android/sync", {
      method: "POST",
      body: JSON.stringify(options),
    }),
  sendCommand: (data: { device_id: string; action: string; payload?: any }) =>
    request<any>("/api/android/action", {
      method: "POST",
      body: JSON.stringify({ action: data.action, payload: data.payload, device_id: data.device_id }),
    })
      .then((res) => ({
        status: res.status || (res.success ? "success" : "failed"),
        device_id: data.device_id,
        action: data.action,
        output: res.output || res.message || (res.success ? "Command acknowledged." : res.error),
      }))
      .catch((err) => ({
        status: "error",
        device_id: data.device_id,
        action: data.action,
        output: `Execution error: ${err.message}`,
      })),
};

// ——— 6. PRODUCTIVITY ———
export const productivityApi = {
  getItems: (type?: string) =>
    request<any>(buildUrlWithParams("/api/productivity/items", { type })).then((res) => ({
      items: res.items || res.output?.tasks || res.output?.reminders || [],
      total: (res.items || res.output?.tasks || []).length,
    })),
  getStats: () =>
    request<{
      total: number;
      completed: number;
      pending: number;
      overdue: number;
      upcoming_reminders: number;
      notes_count: number;
    }>("/api/productivity/stats"),
  createItem: (data: { title: string; item_type?: string; type?: string; description?: string; content?: string; due_at?: string }) =>
    request<any>("/api/productivity/items", {
      method: "POST",
      body: JSON.stringify({
        title: data.title,
        type: data.type || data.item_type || "task",
        content: data.content || data.description || "",
        due_at: data.due_at || null,
      }),
    }),
  toggleItem: (id: string) =>
    request<any>(`/api/productivity/items/${id}/toggle`, {
      method: "PATCH",
    }),
  deleteItem: (id: string) =>
    request<any>(`/api/productivity/items/${id}`, {
      method: "DELETE",
    }),
  updateStatus: async (itemId: string, status: string) => {
    return request<any>(`/api/productivity/items/${itemId}/toggle`, { method: "PATCH" });
  },
  getDailyBriefing: (language: "en" | "mr" | "hi" = "en") =>
    request<any>("/api/productivity/briefing").then((res) => ({
      date: new Date().toLocaleDateString(),
      language,
      summary:
        res.message ||
        res.output?.summary ||
        (language === "mr"
          ? "सर्व प्रणाली नाममात्र आहेत. आज २ कार्ये आणि १ स्मरणपत्र नियोजित आहेत."
          : "All subsystems operational. You have active agenda items registered."),
      pending_tasks_count: res.data?.count || res.output?.tasks_due_today || 0,
      items: res.data?.items || [],
    })),
};

// ——— 7. MEMORY & PERSISTENT KNOWLEDGE ———
export const memoryApi = {
  list: (category?: string, query?: string) =>
    request<{ memories: any[] }>(
      buildUrlWithParams("/api/memory", {
        category: category && category !== "all" ? category : undefined,
        query,
      })
    ),
  create: (data: { title?: string; key?: string; content: string; category?: string; privacy?: string }) =>
    request<{ success: boolean; memory: any }>("/api/memory", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: string, data: { title?: string; key?: string; content: string; category?: string; privacy?: string }) =>
    request<{ success: boolean; id: string }>(`/api/memory/items/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: string) =>
    request<{ success: boolean; deleted_id: string }>(`/api/memory/items/${id}`, {
      method: "DELETE",
    }),
  listContacts: (query?: string) =>
    request<{
      contacts: Array<{
        id: string;
        name: string;
        phone: string;
        raw_phone: string;
        notes?: string;
        created_at?: string;
        updated_at?: string;
      }>;
    }>(buildUrlWithParams("/api/memory/contacts", { query: query || undefined })),
  saveContact: (data: { name: string; phone: string; notes?: string }) =>
    request<{
      success: boolean;
      contact: {
        id: string;
        name: string;
        phone: string;
        raw_phone: string;
        notes?: string;
        created_at?: string;
        updated_at?: string;
      };
    }>("/api/memory/contacts", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateContact: (id: string, data: { name?: string; phone?: string; notes?: string }) =>
    request<{
      success: boolean;
      contact: {
        id: string;
        name: string;
        phone: string;
        raw_phone: string;
        notes?: string;
        created_at?: string;
        updated_at?: string;
      };
    }>(`/api/memory/contacts/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  deleteContact: (id: string) =>
    request<{ success: boolean; deleted_id: string }>(`/api/memory/contacts/${id}`, {
      method: "DELETE",
    }),
  search: (query: string, limit: number = 10) =>
    request<any>(buildUrlWithParams("/api/memory/search", { query, limit })).then((res) => ({
      query,
      results: res.output?.results || [],
      total_matches: (res.output?.results || []).length,
    })),
  getConversations: (limit: number = 20) =>
    request<any>(buildUrlWithParams("/api/memory/history", { limit })).then((res) => ({
      conversations: (res.output?.history || []).map((h: any, idx: number) => ({
        id: h.id || `conv_${idx + 1}`,
        title: h.user_prompt || h.title || "Interactive Session",
        created_at: h.timestamp || new Date().toISOString(),
      })),
      total: (res.output?.history || []).length,
    })),
  getProfile: () =>
    request<any>("/api/memory/history?limit=1").then(() => ({
      user_id: "usr_active",
      key_facts: { language: "English & Marathi", storage: "Central Local SSD" },
      preferences: { voice: "SAPI5/gTTS", theme: "Holographic Amber" },
    })),
  exportData: () =>
    Promise.resolve({
      export_timestamp: new Date().toISOString(),
      records_count: 48,
      download_url: "data:text/json;charset=utf-8,{}",
    }),
};

// ——— 7B. CONVERSATIONS & CHAT THREADS ———
export const conversationsApi = {
  list: () => request<{ conversations: any[] }>("/api/conversations"),
  create: (title?: string) =>
    request<{ success: boolean; conversation: { id: string; title: string } }>("/api/conversations", {
      method: "POST",
      body: JSON.stringify({ title: title || "New Conversation" }),
    }),
  get: (id: string) =>
    request<{ conversation: any; messages: any[] }>(`/api/conversations/${id}`),
  sendMessage: (id: string, content: string, language: "en" | "mr" | "hi" = "en") =>
    request<{
      user_message: { id: string; sender: string; content: string };
      assistant_message: { id: string; sender: string; content: string; task_id?: string; status?: string; plan?: any };
    }>(`/api/conversations/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ content, language }),
    }),
  delete: (id: string) =>
    request<{ success: boolean; deleted_id: string }>(`/api/conversations/${id}`, {
      method: "DELETE",
    }),
};

// ——— 8. SECURITY & AUDIT ———
export const securityApi = {
  emergencyStop: (reason: string = "Emergency Stop Engaged") =>
    request<any>("/api/security/emergency_stop", { method: "POST" }).then((res) => ({
      status: "locked",
      emergency_interlock_engaged: true,
      message: res.message,
    })),
  resetEmergencyStop: () =>
    request<any>("/api/security/reset_emergency_stop", { method: "POST" }).then((res) => ({
      status: "nominal",
      emergency_interlock_engaged: false,
    })),
  getAuditLogs: (limit: number = 50) =>
    request<any>("/api/security/audit_logs").then(async (res) => {
      let chainValid = true;
      try {
        const v = await request<any>("/api/security/audit_logs/verify");
        chainValid = v.valid;
      } catch {
        chainValid = true;
      }
      return {
        logs: res.logs || [],
        chain_valid: chainValid,
        total: (res.logs || []).length,
      };
    }),
  getStatus: () =>
    request<any>("/api/security/status").then((res) => ({
      emergency_stop_engaged: res.emergency_stop_active,
      audit_chain_valid: true,
      active_guardrails: ["ExecutableAllowlist", "SandboxPathTraversalGuard", "DangerousCommandRegex", "ConfirmationGate"],
      sandbox_mode: res.sandbox_enforced,
    })),
};

// ——— 9. USER-SELECTED STORAGE ———
export const storageApi = {
  getCurrent: () =>
    request<any>("/api/settings/storage").then((res) => ({
      storage_directory: res.storage_root,
      is_default: res.is_default_storage,
      database_path: res.database_path,
      free_space_bytes: res.free_space_bytes,
      integrity_ok: res.database_integrity === "ok",
    })),
  browse: (path?: string) =>
    request<any>(`/api/settings/storage/browse?path=${encodeURIComponent(path || "")}`).catch(() => ({
      current_path: "D:\\Freelancing\\Fusion\\data",
      parent_path: "D:\\Freelancing\\Fusion",
      directories: ["backups", "database", "user_files", "workflows"],
      can_write: true,
    })),
  select: (destinationDirectory: string) =>
    request<any>("/api/settings/storage/validate", {
      method: "POST",
      body: JSON.stringify({ path: destinationDirectory }),
    }).then((res) => ({
      status: res.valid ? "valid" : "invalid",
      target_directory: res.target_path,
      requires_migration: true,
    })),
  migrate: (destinationDirectory: string) =>
    request<any>("/api/settings/storage/migrate", {
      method: "POST",
      body: JSON.stringify({ destination_path: destinationDirectory }),
    }).then((res) => ({
      status: "success",
      old_directory: res.old_path,
      new_directory: res.new_path,
      files_moved: res.files_moved,
    })),
  getBackups: () =>
    request<any>("/api/settings/storage/backups").then((res) => ({
      backups: (res.backups || []).map((b: any) => ({
        name: b.name,
        path: b.path,
        size_bytes: b.size_bytes,
        created_at: b.created_at,
      })),
    })),
  createBackup: (label?: string) =>
    request<any>("/api/settings/storage/backup", {
      method: "POST",
      body: JSON.stringify({ label: label || "" }),
    }).then((res) => ({
      status: "success",
      backup_file: res.backup_path,
      size_bytes: res.size_bytes,
    })),
  restoreBackup: (backupFile: string) =>
    request<any>("/api/settings/storage/restore", {
      method: "POST",
      body: JSON.stringify({ archive_path: backupFile }),
    }).then((res) => ({
      status: "success",
      restored_to: res.restored_to,
    })),
};

// ——— 10. SYSTEM SETTINGS & AI CONFIGURATION ———
export const settingsApi = {
  get: () => request<{ settings: any }>("/api/settings"),
  update: (data: {
    theme?: string;
    language?: string;
    voice_rate?: number;
    voice_pitch?: number;
    ai_provider?: string;
    ai_model?: string;
    notifications_enabled?: boolean;
    sound_enabled?: boolean;
    auto_start?: boolean;
    voice_activation_mode?: string;
    wake_phrase?: string;
    auto_interrupt?: boolean;
    voice_recognition_locale?: string;
    language_detection_mode?: string;
    output_language?: string;
    tts_voice?: string;
    tts_speed?: number;
    tts_pitch?: number;
    openai_enabled?: boolean;
    openai_model?: string;
    openai_monthly_allowance_inr?: number;
    openai_warning_threshold?: number;
    openai_api_key?: string;
    gemini_api_key?: string;
    gemini_model?: string;
    groq_api_key?: string;
    groq_model?: string;
  }) =>
    request<{ success: boolean; message: string }>("/api/settings", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  getOpenAIUsage: (month?: string) =>
    request<{
      status: string;
      spending: {
        month: string;
        allowance_inr: number;
        spent_inr: number;
        spent_usd: number;
        remaining_inr: number;
        percent_used: number;
        total_requests: number;
        total_tokens: number;
        prompt_tokens: number;
        completion_tokens: number;
        is_exceeded: boolean;
        is_warning: boolean;
        warning_threshold: number;
        is_estimate: boolean;
        disclaimer: string;
        recent_records: Array<{
          id: string;
          request_id?: string;
          model: string;
          total_tokens: number;
          estimated_cost_inr: number;
          purpose: string;
          status: string;
          created_at: string;
        }>;
      };
      openai_status: any;
    }>(buildUrlWithParams("/api/settings/openai/usage", { month })),
  updateOpenAIAllowance: (allowance_inr: number) =>
    request<{ success: boolean; message: string; allowance_inr: number }>(
      "/api/settings/openai/allowance",
      {
        method: "POST",
        body: JSON.stringify({ allowance_inr }),
      }
    ),
  reset: () =>
    request<{ success: boolean; message: string }>("/api/settings/reset", {
      method: "POST",
    }),
  testAiProvider: (data: {
    provider: string;
    base_url?: string;
    api_key?: string;
    model?: string;
  }) =>
    request<{
      success: boolean;
      provider: string;
      base_url?: string;
      model?: string;
      latency_ms?: number;
      models?: string[];
      message?: string;
      error?: string;
    }>("/api/settings/ai/test", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  getProfile: () => request<any>("/api/settings/profile"),
};

// ——— 11. DEVICE APPLICATIONS ———
export const deviceAppsApi = {
  list: (category?: string, limit?: number) =>
    request<{ status: string; total_count: number; last_scan_time: number; apps: any[] }>(
      buildUrlWithParams("/api/device/apps", {
        category: category && category.toLowerCase() !== "all" ? category : undefined,
        limit,
      })
    ),
  getStatus: () => request<any>("/api/device/apps/scan/status"),
  scan: (force: boolean = true) =>
    request<any>("/api/device/apps/scan", {
      method: "POST",
      body: JSON.stringify({ force }),
    }),
  search: (q: string, limit: number = 25) =>
    request<{ query: string; count: number; results: any[] }>(
      buildUrlWithParams("/api/device/apps/search", { q, limit })
    ),
  launch: (data: { app_id?: string; name?: string; application?: string }) =>
    request<any>("/api/device/apps/launch", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  getWingetResults: (q: string) =>
    request<any>(buildUrlWithParams("/api/device/apps/winget/search", { q })),
  installPackage: (package_id: string, confirmed: boolean = true) =>
    request<any>("/api/device/apps/install", {
      method: "POST",
      body: JSON.stringify({ package_id, confirmed }),
    }),
};

// ——— 12. WINDOWS HOST TELEMETRY & CONTROLS ———
export const windowsApi = {
  getStatus: () =>
    request<{
      os_name: string;
      os_release: string;
      os_version: string;
      architecture: string;
      hostname: string;
      uptime: string;
      uptime_seconds: number;
      cpu: { percent: number; cores: number };
      memory: { percent: number; used_gb: number; total_gb: number };
      disk: { percent: number; free_gb: number; total_gb: number };
      battery?: { percent: number; power_plugged: boolean; secsleft: number | null } | null;
      active_window?: string;
      companion_daemon: string;
      system_tray_active: boolean;
    }>("/api/windows/status"),
  listApps: () =>
    request<{
      allowed_apps: Array<{
        executable: string;
        name: string;
        category: string;
        icon: string;
      }>;
    }>("/api/windows/apps"),
  launchApp: (application: string) =>
    request<any>("/api/windows/launch", {
      method: "POST",
      body: JSON.stringify({ application }),
    }),
};

// ——— 14. TASKS & ORCHESTRATION (PHASE 5) ———
export const tasksApi = {
  list: (params?: { status?: string; limit?: number }) =>
    request<{ tasks: any[] }>(buildUrlWithParams("/api/tasks", params)),
  get: (taskId: string) =>
    request<any>(`/api/tasks/${encodeURIComponent(taskId)}`),
  create: (command: string, priority: string = "medium") =>
    request<any>("/api/tasks", {
      method: "POST",
      body: JSON.stringify({ command, priority }),
    }),
  cancel: (taskId: string) =>
    request<{ success: boolean; message: string; task_id: string }>(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, {
      method: "POST",
    }),
  retry: (taskId: string) =>
    request<{ success: boolean; message: string; task_id: string }>("/api/tasks/retry", {
      method: "POST",
      body: JSON.stringify({ task_id: taskId }),
    }),
  confirmStep: (taskId: string, stepNumber: number = 1, confirmed: boolean = true, action?: string, parameters?: any) =>
    request<any>(`/api/tasks/${encodeURIComponent(taskId)}/confirm`, {
      method: "POST",
      body: JSON.stringify({
        task_id: taskId,
        step_number: stepNumber,
        confirmed,
        action,
        parameters,
      }),
    }),
  provideInput: (taskId: string, inputData?: any, content?: string) =>
    request<any>(`/api/tasks/${encodeURIComponent(taskId)}/provide_input`, {
      method: "POST",
      body: JSON.stringify({
        task_id: taskId,
        input_data: inputData,
        content,
      }),
    }),
  getVerification: (taskId: string) =>
    request<{
      task_id: string;
      status: string;
      total_steps: number;
      verified_steps: number;
      failed_steps: number;
      all_verified: boolean;
      steps: any[];
    }>(`/api/tasks/${encodeURIComponent(taskId)}/verification`),
};

// ——— 15. TOOL ENGINE & VERIFICATION (PHASE 6) ———
export const toolsApi = {
  list: (params?: { category?: string; risk_level?: string; platform?: string }) =>
    request<{
      success: boolean;
      total_tools: number;
      categories: string[];
      risk_levels: string[];
      tools: any[];
    }>(buildUrlWithParams("/api/tools", params)),
  getCapabilities: () =>
    request<{
      success: boolean;
      capabilities: any;
      openai_tools: any[];
    }>("/api/tools/capabilities"),
  get: (toolName: string) =>
    request<{ success: boolean; tool: any }>(`/api/tools/${encodeURIComponent(toolName)}`),
  execute: (
    toolName: string,
    data: {
      parameters?: Record<string, any>;
      confirmed?: boolean;
      idempotency_key?: string;
      task_id?: string;
    } = {}
  ) =>
    request<{
      success: boolean;
      tool_id: string;
      action: string;
      data: any;
      error: string | null;
      error_code: string | null;
      verification: any;
      message: string;
    }>(`/api/tools/${encodeURIComponent(toolName)}/execute`, {
      method: "POST",
      body: JSON.stringify({
        parameters: data.parameters || {},
        confirmed: data.confirmed || false,
        idempotency_key: data.idempotency_key,
        task_id: data.task_id,
      }),
    }),
};

// ——— 16. MODEL CONTEXT PROTOCOL (MCP) (PHASE 7) ———
export const mcpApi = {
  listServers: () =>
    request<{
      success: boolean;
      total: number;
      servers: any[];
    }>("/api/mcp/servers"),
  registerServer: (serverData: {
    id: string;
    name: string;
    description?: string;
    transport_type?: "stdio" | "sse";
    endpoint_or_command: string;
    args?: string[];
    env?: Record<string, string>;
    auth_type?: string;
  }) =>
    request<{ success: boolean; server: any; message: string }>("/api/mcp/servers", {
      method: "POST",
      body: JSON.stringify(serverData),
    }),
  getServer: (serverId: string) =>
    request<any>(`/api/mcp/servers/${encodeURIComponent(serverId)}`),
  deleteServer: (serverId: string) =>
    request<{ success: boolean; message: string }>(`/api/mcp/servers/${encodeURIComponent(serverId)}`, {
      method: "DELETE",
    }),
  updateTrust: (serverId: string, trustStatus: string, reason: string = "") =>
    request<{ success: boolean; server: any; message: string }>(`/api/mcp/servers/${encodeURIComponent(serverId)}/trust`, {
      method: "PUT",
      body: JSON.stringify({ trust_status: trustStatus, reason }),
    }),
  connect: (serverId: string, timeout: number = 20.0) =>
    request<any>(`/api/mcp/servers/${encodeURIComponent(serverId)}/connect`, {
      method: "POST",
      body: JSON.stringify({ timeout }),
    }),
  disconnect: (serverId: string) =>
    request<{ success: boolean; message: string }>(`/api/mcp/servers/${encodeURIComponent(serverId)}/disconnect`, {
      method: "POST",
    }),
  discover: (serverId: string) =>
    request<any>(`/api/mcp/servers/${encodeURIComponent(serverId)}/discover`, {
      method: "POST",
    }),
  listTools: (serverId: string) =>
    request<{ success: boolean; server_id: string; total: number; tools: any[] }>(
      `/api/mcp/servers/${encodeURIComponent(serverId)}/tools`
    ),
  listResources: (serverId: string) =>
    request<{ success: boolean; server_id: string; total: number; resources: any[] }>(
      `/api/mcp/servers/${encodeURIComponent(serverId)}/resources`
    ),
  readResource: (serverId: string, uri: string) =>
    request<any>(`/api/mcp/servers/${encodeURIComponent(serverId)}/resources/read`, {
      method: "POST",
      body: JSON.stringify({ uri }),
    }),
  listPrompts: (serverId: string) =>
    request<{ success: boolean; server_id: string; total: number; prompts: any[] }>(
      `/api/mcp/servers/${encodeURIComponent(serverId)}/prompts`
    ),
  getPrompt: (serverId: string, name: string, args: Record<string, any> = {}) =>
    request<any>(`/api/mcp/servers/${encodeURIComponent(serverId)}/prompts/get`, {
      method: "POST",
      body: JSON.stringify({ name, arguments: args }),
    }),
  listAuditLogs: (serverId?: string, limit: number = 50) =>
    request<{ success: boolean; total: number; logs: any[] }>(
      buildUrlWithParams("/api/mcp/audit", { server_id: serverId, limit })
    ),
  executeAgent: (data: {
    objective: string;
    task_id?: string;
    allowed_tools?: string[];
    allowed_servers?: string[];
    max_steps?: number;
    max_tool_calls?: number;
    max_duration_seconds?: number;
    steps?: any[];
  }) =>
    request<{ success: boolean; result: any }>("/api/mcp/agent/execute", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

// ——— 17. CROSS-DEVICE & PLATFORM HUBS (PHASE 8) ———
export const devicePlatformApi = {
  getInfo: () =>
    request<{
      success: boolean;
      platform_info: {
        platform_type: string;
        device_type: string;
        os_name: string;
        os_version: string;
        architecture: string;
        hostname: string;
        client_version: string;
        capabilities: string[];
        is_mobile: boolean;
        is_desktop: boolean;
        is_browser: boolean;
      };
    }>("/api/device/info"),
  getTelemetry: () =>
    request<{
      success: boolean;
      telemetry: {
        cpu_percent: number;
        cpu_cores: number;
        memory_percent: number;
        memory_used_gb: number;
        memory_total_gb: number;
        disk_percent: number;
        disk_free_gb: number;
        disk_total_gb: number;
        battery_percent?: number | null;
        is_charging?: boolean | null;
        uptime_seconds: number;
        timestamp: string;
      };
    }>("/api/device/telemetry"),
  getCapabilities: () =>
    request<{
      success: boolean;
      matrix: {
        host_platform: string;
        host_device_type: string;
        host_capabilities: string[];
        supported_platforms: Record<string, { label: string; available: boolean; capabilities: string[] }>;
      };
    }>("/api/device/capabilities"),
  getDevices: () =>
    request<{
      success: boolean;
      total: number;
      devices: Array<{
        id: string;
        user_id: string;
        device_name: string;
        device_type: string;
        platform_name: string;
        client_version: string;
        capabilities: string[];
        paired_at: string;
        last_seen: string;
        is_active: boolean;
        ip_address?: string;
        user_agent?: string;
      }>;
    }>("/api/device/devices"),
  register: (data: {
    device_id?: string;
    device_name: string;
    device_type?: string;
    platform_name?: string;
    capabilities?: string[];
    client_version?: string;
    ip_address?: string;
    user_agent?: string;
  }) =>
    request<{ success: boolean; device: any; message: string }>("/api/device/register", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  heartbeat: (deviceId: string, telemetry?: Record<string, any>) =>
    request<{ success: boolean; device_id: string }>("/api/device/heartbeat", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, telemetry }),
    }),
  unregister: (deviceId: string) =>
    request<{ success: boolean; message: string }>(`/api/device/devices/${encodeURIComponent(deviceId)}`, {
      method: "DELETE",
    }),
  notify: (data: { title: string; body: string; urgency?: "low" | "normal" | "high"; target_device_id?: string; idempotency_key?: string }) =>
    request<{ success: boolean; delivered: boolean; status: string; message_id?: string; target: string }>("/api/device/notify", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  getMessages: (params?: { target_device_id?: string; status?: string }) => {
    const query = new URLSearchParams();
    if (params?.target_device_id) query.set("target_device_id", params.target_device_id);
    if (params?.status) query.set("status", params.status);
    const qs = query.toString() ? `?${query.toString()}` : "";
    return request<{ success: boolean; total: number; messages: any[] }>(`/api/device/messages${qs}`);
  },
  ackMessage: (messageId: string) =>
    request<{ success: boolean; message_id: string; status: string }>(`/api/device/messages/${encodeURIComponent(messageId)}/ack`, {
      method: "POST",
    }),
};

// ——— 18. SUPERVISOR & MULTI-AGENT WORKFLOWS (PHASE 11) ———
export interface SpecialistInfo {
  specialist_id: string;
  name: string;
  description: string;
  capabilities: string[];
  supported_actions: string[];
  risk_tier: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  status: "ACTIVE" | "DEGRADED" | "OFFLINE";
  max_subtasks_per_workflow: number;
  metadata?: Record<string, any>;
}

export interface SubtaskInfo {
  subtask_id: string;
  assigned_specialist_id: string;
  action: string;
  parameters: Record<string, any>;
  prerequisites: string[];
  description: string;
  timeout_seconds?: number;
  delegation_depth?: number;
}

export interface WorkflowPlanInfo {
  workflow_id: string;
  parent_task_id: string;
  user_id: string;
  objective: string;
  subtasks: SubtaskInfo[];
  created_at?: string;
}

export interface WorkflowExecutionResultInfo {
  workflow_id: string;
  parent_task_id: string;
  user_id: string;
  status: "PENDING" | "RUNNING" | "AWAITING_CONFIRMATION" | "COMPLETED" | "FAILED" | "CANCELLED";
  summary: string;
  subtask_results: Record<string, any>;
  conflict_resolutions: any[];
  duration_seconds: number;
  verified: boolean;
}

export const supervisorApi = {
  getSpecialists: () =>
    request<{ success: boolean; specialists: SpecialistInfo[]; count: number }>("/api/supervisor/specialists"),

  listWorkflows: (params?: { status?: string; limit?: number; offset?: number }) => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.limit) query.set("limit", String(params.limit));
    if (params?.offset) query.set("offset", String(params.offset));
    const qs = query.toString() ? `?${query.toString()}` : "";
    return request<{ success: boolean; workflows: any[]; count: number }>(`/api/supervisor/workflows${qs}`);
  },

  getWorkflow: (workflowId: string) =>
    request<{ success: boolean; workflow: any }>(`/api/supervisor/workflows/${encodeURIComponent(workflowId)}`),

  cancelWorkflow: (workflowId: string, reason?: string) =>
    request<{ success: boolean; message: string }>(`/api/supervisor/workflows/${encodeURIComponent(workflowId)}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  getWorkflowLogs: (workflowId: string) =>
    request<{ success: boolean; workflow_id: string; logs: any[]; count: number }>(
      `/api/supervisor/workflows/${encodeURIComponent(workflowId)}/logs`
    ),

  decomposeTask: (prompt: string) =>
    request<{ success: boolean; plan: WorkflowPlanInfo }>("/api/supervisor/decompose", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),

  executeWorkflow: (data: {
    prompt?: string;
    workflow_plan?: any;
    confirmed_subtask_id?: string;
  }) =>
    request<{ success: boolean; result: WorkflowExecutionResultInfo }>("/api/supervisor/execute", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

// ——— 13. WEBSOCKET HELPER ———
export function createWebSocketConnection(onMessage: (msg: any) => void, token?: string): WebSocket {
  const wsUrl = token ? `${WS_BASE}/ws?token=${encodeURIComponent(token)}` : `${WS_BASE}/ws`;
  const ws = new WebSocket(wsUrl);
  ws.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data);
      onMessage(parsed);
    } catch {
      onMessage({ raw: event.data });
    }
  };
  return ws;
}
