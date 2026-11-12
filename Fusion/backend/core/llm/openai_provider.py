"""
FUSION-AI — Dedicated OpenAI Cloud Intelligence Provider
Provides production-grade OpenAI integration using the official OpenAI Python SDK.
Supports both the new Responses API and Chat Completions API with structured FUSION tool calling,
budget and spending allowance guardrails, token usage tracking, and multi-turn multilingual reasoning.
"""

from typing import Any, Dict, List, Optional, Tuple, Generator
import json
import logging
import os
import time

try:
    from openai import (
        OpenAI,
        AuthenticationError,
        RateLimitError,
        APITimeoutError,
        APIConnectionError,
        BadRequestError,
        InternalServerError,
    )
except ImportError:
    OpenAI = None
    AuthenticationError = Exception
    RateLimitError = Exception
    APITimeoutError = Exception
    APIConnectionError = Exception
    BadRequestError = Exception
    InternalServerError = Exception

from backend.core.config import (
    OPENAI_API_KEY,
    OPENAI_MODEL,
    OPENAI_ENABLED,
    OPENAI_TIMEOUT_SECONDS,
    OPENAI_FREE_CREDIT_ONLY,
    OPENAI_MAX_SPEND_USD,
    OPENAI_MONTHLY_ALLOWANCE_INR,
    OPENAI_WARNING_THRESHOLD,
    OPENAI_USD_TO_INR_RATE,
    mask_api_key,
)
from backend.core.llm.pricing import (
    record_openai_usage,
    check_spending_guardrail,
    get_monthly_spending_summary,
    calculate_token_cost_usd,
    usd_to_inr,
)

logger = logging.getLogger("fusion.llm.openai")

LANG_EN = "en"
LANG_MR = "mr"
LANG_HI = "hi"


class ModelResponse:
    def __init__(
        self,
        text: str,
        structured_data: Optional[Dict[str, Any]] = None,
        provider: str = "openai",
        error: Optional[str] = None,
        tokens_used: int = 0,
        estimated_cost_inr: float = 0.0,
        request_id: Optional[str] = None,
        fallback_used: bool = False,
    ):
        self.text = text
        self.structured_data = structured_data or {}
        self.provider = provider
        self.error = error
        self.tokens_used = tokens_used
        self.estimated_cost_inr = estimated_cost_inr
        self.request_id = request_id
        self.fallback_used = fallback_used


# FUSION controlled tool definitions exposed to OpenAI
FUSION_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Launches an installed Windows desktop application (e.g., notepad, calculator, paint, explorer, or discovered app).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "The name or executable of the application (e.g., 'notepad', 'calc.exe', 'paint').",
                    }
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_app",
            "description": "Checks if an application is installed on the host computer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "The name of the application to verify.",
                    }
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_windows_status",
            "description": "Retrieves real-time Windows hardware resource metrics (CPU usage, RAM working set, disk space, node uptime).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_reminder",
            "description": "Schedules a reminder with a title, description, and optional due timestamp.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short title of the reminder."},
                    "content": {"type": "string", "description": "Detailed reminder description."},
                    "due_at": {"type": "string", "description": "Due date/time in ISO format if specified."},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_note",
            "description": "Saves a quick note into the user's private SQLite vault.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Title of the note."},
                    "content": {"type": "string", "description": "Content of the note."},
                },
                "required": ["title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_daily_briefing",
            "description": "Fetches the operator's daily operational agenda and productivity summary.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_memory",
            "description": "Queries the operator's personal long-term memories and conversation history.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search keyword or topic."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_products",
            "description": "Conducts a structured side-by-side comparison between items, technologies, or specifications.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The comparison subject or query."}
                },
                "required": ["query"],
            },
        },
    },
]


class OpenAIProvider:
    """Dedicated provider for OpenAI API supporting gpt-4o-mini and other modern models."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
        enabled: Optional[bool] = None,
        monthly_allowance_inr: Optional[float] = None,
        warning_threshold: Optional[float] = None,
    ):
        self.api_key = (api_key or OPENAI_API_KEY).strip()
        self.model = (model or OPENAI_MODEL).strip() or "gpt-4o-mini"
        self.timeout = float(timeout if timeout is not None else OPENAI_TIMEOUT_SECONDS)
        self.enabled = enabled if enabled is not None else OPENAI_ENABLED
        self.monthly_allowance_inr = (
            monthly_allowance_inr if monthly_allowance_inr is not None else OPENAI_MONTHLY_ALLOWANCE_INR
        )
        self.warning_threshold = (
            warning_threshold if warning_threshold is not None else OPENAI_WARNING_THRESHOLD
        )
        self.quota_exhausted: bool = False
        self.free_credit_only: bool = OPENAI_FREE_CREDIT_ONLY
        self.max_spend_usd: float = OPENAI_MAX_SPEND_USD
        self._client: Optional[Any] = None

    def _get_client(self) -> Any:
        if self._client is None:
            if not OpenAI:
                raise RuntimeError("The 'openai' Python package is not installed.")
            if not self.api_key:
                raise ValueError("OpenAI API key is missing. Set OPENAI_API_KEY in .env.")
            self._client = OpenAI(api_key=self.api_key, timeout=self.timeout)
        return self._client

    def is_configured(self) -> bool:
        """Returns True if an API key is available in environment or configuration."""
        return bool(self.api_key and len(self.api_key) > 10)

    def is_active(self) -> bool:
        """Returns True if the provider is enabled and configured."""
        return self.enabled and self.is_configured()

    def get_status_info(self, user_id: str = "commander") -> Dict[str, Any]:
        """Provides a safe status descriptor without exposing secret keys."""
        spending = get_monthly_spending_summary(
            user_id,
            allowance_inr=self.monthly_allowance_inr,
            warning_threshold=self.warning_threshold,
        )
        return {
            "provider": "openai",
            "is_configured": self.is_configured(),
            "configured": self.is_configured(),
            "is_enabled": self.enabled,
            "masked_key": mask_api_key(self.api_key),
            "model": self.model,
            "timeout_seconds": self.timeout,
            "monthly_allowance_inr": self.monthly_allowance_inr,
            "quota_exhausted": self.quota_exhausted,
            "free_credit_only": self.free_credit_only,
            "max_spend_usd": self.max_spend_usd,
            "spending_summary": spending,
        }

    def _get_tools(self) -> List[Dict[str, Any]]:
        """Returns tools dynamically generated from ToolRegistry, with static fallback."""
        try:
            from backend.core.commander.tools import get_tool_registry
            reg = get_tool_registry()
            tools = reg.to_openai_tools()
            if tools:
                return tools
        except Exception as e:
            logger.debug(f"Failed to generate dynamic tools from ToolRegistry: {e}")
        return FUSION_TOOLS

    def get_status(self, user_id: str = "commander") -> Dict[str, Any]:
        """Alias for get_status_info."""
        return self.get_status_info(user_id=user_id)

    def _build_system_instructions(
        self,
        language: str = LANG_EN,
        memory_context: Optional[List[Dict[str, Any]]] = None,
        custom_system: Optional[str] = None,
    ) -> str:
        lang_note = (
            "You are fluent in Marathi (मराठी) and English. When the user speaks Marathi or Hinglish, "
            "respond natively, accurately, and naturally in Marathi Devanagari script. Do not confuse Marathi with Hindi."
            if language == LANG_MR
            else (
                "You are fluent in Hindi (हिंदी) and English. When the user speaks Hindi, "
                "respond natively, accurately, and respectfully in Hindi Devanagari script. Do not confuse Hindi with Marathi."
                if language == LANG_HI
                else "You are fluent in English, Hindi, and Marathi. Respond in clear, precise English unless directed otherwise."
            )
        )

        base_prompt = custom_system or (
            "You are FUSION-AI, a sovereign, futuristic personal AI operating environment and executive digital partner. "
            "You possess superior contextual reasoning, multi-turn dialogue retention, and deep technical and academic problem-solving abilities. "
            "Respond directly, concisely, and intelligently. Use clean markdown formatting for code and structured concepts.\n"
            f"{lang_note}\n\n"
            "OPERATING PROTOCOL:\n"
            "When the user requests an action on their Windows host computer (e.g. launching an application, checking if an app is installed, "
            "retrieving system hardware telemetry, setting a reminder, taking a note, or searching memories), "
            "call the appropriate provided tool. Never execute unauthorized operating system commands directly."
        )

        if memory_context:
            mem_lines = [
                f"- [{m.get('category', 'general')}] {m.get('title', '')}: {m.get('content', '')}"
                for m in memory_context[:6]
            ]
            base_prompt += f"\n\nOPERATOR'S RELEVANT LONG-TERM MEMORIES & PREFERENCES:\n" + "\n".join(mem_lines)

        return base_prompt

    def generate(
        self,
        prompt: str,
        user_id: str = "commander",
        language: str = LANG_EN,
        conversation_context: Optional[List[Dict[str, str]]] = None,
        memory_context: Optional[List[Dict[str, Any]]] = None,
        system_prompt: Optional[str] = None,
        allow_tools: bool = True,
    ) -> ModelResponse:
        """
        Executes an inference request via OpenAI with budget guardrail checking,
        tool-calling support, and automatic token usage accounting.
        """
        # 1. Verification of enabled state and financial guardrails
        if not self.enabled:
            return ModelResponse(
                text="",
                error="OpenAI provider is disabled in settings.",
                fallback_used=True,
            )

        if not self.is_configured():
            return ModelResponse(
                text="",
                error="OpenAI API key is not configured in backend environment.",
                fallback_used=True,
            )

        if self.quota_exhausted:
            logger.info("OpenAI call bypassed: account quota is exhausted (BLOCKED_BY_CREDENTIALS).")
            return ModelResponse(
                text="",
                error="OpenAI Quota Exhausted: No credits remaining on account (BLOCKED_BY_CREDENTIALS).",
                fallback_used=True,
            )

        # 2. Application-side Cost Guardrail Check
        allowed, reason, summary = check_spending_guardrail(
            user_id=user_id,
            allowance_inr=self.monthly_allowance_inr,
            warning_threshold=self.warning_threshold,
        )
        if not allowed:
            logger.info(f"OpenAI call blocked by spending guardrail: {reason}")
            return ModelResponse(
                text="",
                error=reason,
                fallback_used=True,
            )

        instructions = self._build_system_instructions(language, memory_context, system_prompt)

        # Build message history for multi-turn context
        messages: List[Dict[str, Any]] = [{"role": "system", "content": instructions}]
        if conversation_context:
            for msg in conversation_context[-8:]:
                role = "assistant" if msg.get("sender") == "assistant" else "user"
                messages.append({"role": role, "content": msg.get("content", "")})
        messages.append({"role": "user", "content": prompt})

        client = self._get_client()
        request_id = None
        prompt_tokens = 0
        completion_tokens = 0

        try:
            # 3. Dynamic Tool Definition from ToolRegistry
            tools_param = self._get_tools() if allow_tools else None
            kwargs: Dict[str, Any] = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.7,
            }
            if tools_param:
                kwargs["tools"] = tools_param
                kwargs["tool_choice"] = "auto"

            res = client.chat.completions.create(**kwargs)
            request_id = getattr(res, "_request_id", getattr(res, "id", None))

            choice = res.choices[0]
            message = choice.message
            content = (message.content or "").strip()

            # Accounting for token usage
            if res.usage:
                prompt_tokens = res.usage.prompt_tokens or 0
                completion_tokens = res.usage.completion_tokens or 0

            cost_record = record_openai_usage(
                user_id=user_id,
                model=self.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
                purpose="chat",
                status="success",
            )

            # 4. Parse tool calls into structured DAG steps if model requested tools
            tool_calls = getattr(message, "tool_calls", None)
            structured_data: Dict[str, Any] = {"goal": prompt, "reply": content}

            if tool_calls:
                steps = []
                for idx, tc in enumerate(tool_calls, start=1):
                    fn_name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments) if tc.function.arguments else {}
                    except Exception:
                        args = {}

                    specialist_name, action_name, requires_conf = self._map_tool_to_specialist(fn_name, args)
                    steps.append({
                        "step": idx,
                        "specialist": specialist_name,
                        "action": action_name,
                        "parameters": args,
                        "requires_confirmation": requires_conf,
                    })

                structured_data["steps"] = steps
                if not content:
                    content = f"Dispatched {len(steps)} specialist action(s) via FUSION AI Commander."

            return ModelResponse(
                text=content,
                structured_data=structured_data,
                provider=f"openai_{self.model}",
                tokens_used=prompt_tokens + completion_tokens,
                estimated_cost_inr=cost_record["estimated_cost_inr"],
                request_id=request_id,
                fallback_used=False,
            )

        except AuthenticationError as e:
            err_msg = "OpenAI Authentication Failed (401): Invalid or revoked API key."
            logger.warning(f"OpenAI Auth Error: {e}")
            record_openai_usage(user_id, self.model, 0, 0, request_id, "chat", "auth_error", str(e))
            return ModelResponse(text="", error=err_msg, fallback_used=True)

        except RateLimitError as e:
            self.quota_exhausted = True
            err_msg = "OpenAI Quota/Rate Limit (429): No credits remaining or rate limit reached on account (BLOCKED_BY_CREDENTIALS)."
            logger.warning(f"OpenAI Rate/Quota Error: {e}")
            record_openai_usage(user_id, self.model, 0, 0, request_id, "chat", "quota_exhausted", str(e))
            return ModelResponse(text="", error=err_msg, fallback_used=True)

        except APITimeoutError as e:
            err_msg = f"OpenAI Request Timeout: Exceeded {self.timeout}s response deadline."
            logger.warning(f"OpenAI Timeout: {e}")
            record_openai_usage(user_id, self.model, 0, 0, request_id, "chat", "timeout", str(e))
            return ModelResponse(text="", error=err_msg, fallback_used=True)

        except APIConnectionError as e:
            err_msg = "OpenAI Connection Error: Unable to reach api.openai.com."
            logger.warning(f"OpenAI Connection Error: {e}")
            record_openai_usage(user_id, self.model, 0, 0, request_id, "chat", "network_error", str(e))
            return ModelResponse(text="", error=err_msg, fallback_used=True)

        except BadRequestError as e:
            err_msg = f"OpenAI Bad Request (400): {str(e)}"
            logger.warning(f"OpenAI Bad Request: {e}")
            record_openai_usage(user_id, self.model, 0, 0, request_id, "chat", "bad_request", str(e))
            return ModelResponse(text="", error=err_msg, fallback_used=True)

        except InternalServerError as e:
            err_msg = "OpenAI Server Error (500/503): Provider internal outage."
            logger.warning(f"OpenAI Server Outage: {e}")
            record_openai_usage(user_id, self.model, 0, 0, request_id, "chat", "server_error", str(e))
            return ModelResponse(text="", error=err_msg, fallback_used=True)

        except Exception as e:
            err_msg = f"OpenAI Execution Error: {str(e)}"
            logger.error(f"OpenAI Unexpected Error: {e}")
            record_openai_usage(user_id, self.model, 0, 0, request_id, "chat", "unexpected_error", str(e))
            return ModelResponse(text="", error=err_msg, fallback_used=True)

    def _map_tool_to_specialist(self, tool_name: str, args: Dict[str, Any]) -> Tuple[str, str, bool]:
        """Translates high-level OpenAI tool names into FUSION specialist DAG steps."""
        # Check dynamic registry first
        try:
            from backend.core.commander.tools import get_tool_registry
            reg = get_tool_registry()
            tool_def = reg.get(tool_name)
            if tool_def:
                return (tool_def.specialist, tool_def.action, tool_def.is_confirmation_required())
        except Exception:
            pass

        # Static fallback
        if tool_name in ("open_app", "launch_application"):
            return ("SystemAutomationSpecialist", "open_app", False)
        elif tool_name in ("check_app", "is_app_installed"):
            return ("SystemAutomationSpecialist", "check_app", False)
        elif tool_name in ("get_windows_status", "get_system_telemetry", "get_system_stats"):
            return ("SystemAutomationSpecialist", "get_system_telemetry", False)
        elif tool_name == "create_reminder":
            return ("ProductivitySpecialist", "create_reminder", False)
        elif tool_name == "create_note":
            return ("ProductivitySpecialist", "create_note", False)
        elif tool_name == "get_daily_briefing":
            return ("ProductivitySpecialist", "get_daily_briefing", False)
        elif tool_name == "search_memory":
            return ("MemorySpecialist", "search_memory", False)
        elif tool_name == "compare_products":
            return ("ResearchComparisonSpecialist", "compare_products", False)
        elif tool_name == "close_app":
            return ("SystemAutomationSpecialist", "close_app", False)
        elif tool_name == "delete_file":
            return ("SystemAutomationSpecialist", "delete_file", True)
        else:
            return ("SystemAutomationSpecialist", "execute_general", False)

    def test_connection(self, user_id: str = "commander") -> Dict[str, Any]:
        """Validates credentials and network connectivity without exposing the key."""
        if not self.is_configured():
            return {
                "success": False,
                "provider": "openai",
                "error": "No API key configured. Please set OPENAI_API_KEY in .env.",
            }

        t0 = time.time()
        try:
            client = self._get_client()
            resp = client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": "Reply with just OK."}],
                max_tokens=16,
                temperature=0.0,
            )
            latency_ms = round((time.time() - t0) * 1000.0, 1)
            reply_text = (resp.choices[0].message.content or "").strip() if resp.choices else "OK"

            spending = get_monthly_spending_summary(user_id, allowance_inr=self.monthly_allowance_inr)

            return {
                "success": True,
                "provider": "openai",
                "masked_key": mask_api_key(self.api_key),
                "model": self.model,
                "model_available": True,
                "reply_preview": reply_text[:60],
                "latency_ms": latency_ms,
                "message": f"API key verified with OpenAI ({self.model}, {latency_ms}ms): responded '{reply_text[:40]}'.",
                "spending_summary": spending,
            }
        except AuthenticationError:
            return {
                "success": False,
                "provider": "openai",
                "error": "Authentication failed: The configured API key is invalid or unauthorized.",
            }
        except RateLimitError as e:
            return {
                "success": False,
                "provider": "openai",
                "error": f"Rate limit or quota exceeded: {str(e)}",
            }
        except Exception as e:
            return {
                "success": False,
                "provider": "openai",
                "error": f"Connection test failed: {str(e)}",
            }
