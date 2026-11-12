"""
FUSION-AI — Group 1: AI Core, Intelligence & Interaction Test Suite
Verifies:
1. Unified Model Gateway and provider implementations (Builtin, Ollama, OpenAI-compatible).
2. Honest connection testing for AI providers (/api/settings/ai/test).
3. Multi-turn conversation context propagation and message history.
4. Memory context integration and flexible title/key storage.
5. Bilingual prompt execution (English & Marathi).
"""

import asyncio
import unittest
from backend.core.database import init_db
from backend.core.llm.provider import (
    UnifiedModelGateway,
    BuiltinHeuristicEngine,
    OllamaProvider,
    OpenAICompatibleProvider,
    LANG_EN,
    LANG_MR,
)
from backend.core.commander import MasterAICommander
from backend.api.settings import test_ai_provider as api_test_ai_provider, AIProviderTestRequest
from backend.api.conversations import (
    create_conversation,
    get_conversation,
    send_message,
    delete_conversation,
    CreateConversationRequest,
    SendMessageRequest,
)
from backend.api.memory import (
    create_memory,
    list_memories,
    update_memory,
    delete_memory_item,
    MemoryItemRequest,
)


class MockClient:
    def __init__(self, host: str = "127.0.0.1"):
        self.host = host


class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000", host: str = "127.0.0.1"):
        self.headers = {"origin": origin}
        self.client = MockClient(host)


USER_MOCK = {"id": "usr_test_operator", "username": "Operator", "role": "admin"}


def run_coro(coro):
    """Runs a coroutine synchronously without creating a Windows Proactor event loop."""
    try:
        return coro.send(None)
    except StopIteration as stop:
        return stop.value


class TestGroup1Intelligence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def test_01_builtin_heuristic_engine_bilingual(self):
        engine = BuiltinHeuristicEngine()

        # English directive
        res_en = engine.generate("Open notepad for notes", language=LANG_EN)
        self.assertEqual(res_en.provider, "builtin_heuristic")
        self.assertIn("Notepad", res_en.text)
        self.assertEqual(len(res_en.structured_data.get("steps", [])), 2)
        self.assertEqual(res_en.structured_data["steps"][0]["specialist"], "SystemAutomationSpecialist")

        # Marathi directive
        res_mr = engine.generate("नोंदवही उघडा", language=LANG_MR)
        self.assertEqual(res_mr.provider, "builtin_heuristic")
        self.assertTrue("नोटपॅड" in res_mr.text or "उघडत" in res_mr.text)
        self.assertEqual(res_mr.structured_data["language"], "mr")

    def test_02_ollama_provider_offline_handling(self):
        provider = OllamaProvider(base_url="http://127.0.0.1:54321")
        self.assertFalse(provider.is_available())

        test_res = provider.test_connection()
        self.assertFalse(test_res["success"])
        self.assertIn("Ollama connection refused or unreachable", test_res["error"])

        # Fallback to builtin heuristic without crashing
        gen_res = provider.generate("Open calculator")
        self.assertTrue("Calculator" in gen_res.text or "कॅल्क्युलेटर" in gen_res.text)
        self.assertIsNotNone(gen_res.error)

    def test_03_openai_compatible_provider_offline_and_key_handling(self):
        # Missing key for remote endpoint
        provider_no_key = OpenAICompatibleProvider(base_url="https://api.openai.com/v1", api_key="")
        test_res = provider_no_key.test_connection()
        self.assertFalse(test_res["success"])
        self.assertEqual(test_res["error"], "MISSING_API_KEY")

        # Local host URL without key (e.g. local LM Studio) handles connection failure cleanly
        local_provider = OpenAICompatibleProvider(base_url="http://127.0.0.1:54322/v1", api_key="", timeout=1.0)
        local_test = local_provider.test_connection()
        self.assertFalse(local_test["success"])
        self.assertIn(local_test["error"], ("NETWORK_ERROR", "CONNECTION_FAILED"))

    def test_04_unified_gateway_with_context(self):
        gateway = UnifiedModelGateway()

        # Builtin test
        test_builtin = gateway.test_provider("builtin")
        self.assertTrue(test_builtin["success"])
        self.assertIn("Built-in", test_builtin["message"])

        # Multi-turn context
        history = [
            {"sender": "user", "content": "Hello"},
            {"sender": "assistant", "content": "Welcome"},
        ]
        memories = [{"title": "Fav Tool", "content": "Notepad", "category": "preference"}]
        plan = gateway.plan_task(
            prompt="Launch notepad",
            language=LANG_EN,
            conversation_context=history,
            memory_context=memories,
        )
        self.assertIsNotNone(plan)
        self.assertIn("Notepad", plan.text)

    def test_05_settings_ai_test_endpoint(self):
        req = MockRequest()
        body_builtin = AIProviderTestRequest(provider="builtin")
        res_builtin = run_coro(api_test_ai_provider(req, body_builtin, USER_MOCK))
        self.assertTrue(res_builtin["success"])

        body_ollama = AIProviderTestRequest(provider="ollama", base_url="http://127.0.0.1:54321")
        res_ollama = run_coro(api_test_ai_provider(req, body_ollama, USER_MOCK))
        self.assertFalse(res_ollama["success"])
        self.assertIn("unreachable", res_ollama["error"])

    def test_06_multi_turn_conversations_flow(self):
        req = MockRequest()

        # 1. Create conversation
        create_body = CreateConversationRequest(title="Multi-turn Intelligence Session")
        create_res = run_coro(create_conversation(req, create_body, USER_MOCK))
        self.assertTrue(create_res["success"])
        conv_id = create_res["conversation"]["id"]

        # 2. First message
        msg1_body = SendMessageRequest(content="Open calculator", language="en")
        msg1_res = run_coro(send_message(req, conv_id, msg1_body, USER_MOCK))
        self.assertEqual(msg1_res["user_message"]["content"], "Open calculator")
        self.assertIn("Calculator", msg1_res["assistant_message"]["content"])

        # 3. Second message in Marathi
        msg2_body = SendMessageRequest(content="नोंदवही उघडा", language="mr")
        msg2_res = run_coro(send_message(req, conv_id, msg2_body, USER_MOCK))
        self.assertTrue(
            "नोटपॅड" in msg2_res["assistant_message"]["content"]
            or "उघडत" in msg2_res["assistant_message"]["content"]
        )

        # 4. Fetch thread
        get_res = run_coro(get_conversation(conv_id, USER_MOCK))
        self.assertEqual(len(get_res["messages"]), 4)

        # 5. Delete conversation
        del_res = run_coro(delete_conversation(req, conv_id, USER_MOCK))
        self.assertTrue(del_res["success"])

    def test_07_memory_crud_with_key_and_title(self):
        req = MockRequest()

        # 1. Create with key
        create_body = MemoryItemRequest(
            key="Operator Name",
            content="Callsign is Commander Alpha",
            category="preference",
            privacy="private",
        )
        create_res = run_coro(create_memory(req, create_body, USER_MOCK))
        self.assertTrue(create_res["success"])
        mem_id = create_res["memory"]["id"]
        self.assertEqual(create_res["memory"]["key"], "Operator Name")

        # 2. List memories
        list_res = run_coro(list_memories(query="Operator", user=USER_MOCK))
        items = list_res["memories"]
        self.assertTrue(any(i["id"] == mem_id for i in items))

        # 3. Update memory
        update_body = MemoryItemRequest(
            title="Operator Callsign",
            content="Callsign is Commander Prime",
            category="preference",
        )
        update_res = run_coro(update_memory(req, mem_id, update_body, USER_MOCK))
        self.assertTrue(update_res["success"])

        # 4. Delete memory
        del_res = run_coro(delete_memory_item(req, mem_id, USER_MOCK))
        self.assertTrue(del_res["success"])
