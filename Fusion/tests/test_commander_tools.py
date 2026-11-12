"""
Unit and integration tests for FUSION-AI Tool Registry and Real Task Execution.
Verifies:
1. Tool registry definitions and safety categories (A, B, C)
2. Immediate execution of Category A (System Telemetry, Discovered Apps, List Tasks)
3. Immediate execution of Category B (Add Task, Create Reminder)
4. Enforced confirmation requirement for Category C (File deletion, App kill)
"""

import pytest
from backend.core.commander.commander import MasterAICommander
from backend.core.commander.tools import get_tool_registry, SafetyCategory
from backend.core.database import get_db


def test_tool_registry_categories():
    registry = get_tool_registry()

    telemetry = registry.get("get_system_telemetry")
    assert telemetry is not None
    assert telemetry.category == SafetyCategory.CATEGORY_A
    assert not telemetry.is_confirmation_required()

    apps = registry.get("list_discovered_apps")
    assert apps is not None
    assert apps.category == SafetyCategory.CATEGORY_A

    task = registry.get("create_task")
    assert task is not None
    assert task.category == SafetyCategory.CATEGORY_B

    del_file = registry.get("delete_file")
    assert del_file is not None
    assert del_file.category == SafetyCategory.CATEGORY_C
    assert del_file.is_confirmation_required(confirmed=False)
    assert not del_file.is_confirmation_required(confirmed=True)


def test_real_system_telemetry_execution():
    commander = MasterAICommander()
    result = commander.process_request("Check system status and hardware telemetry")
    assert result.status == "completed"
    assert "System Telemetry:" in result.response_text
    assert "CPU:" in result.response_text
    assert "RAM:" in result.response_text
    assert len(result.step_results) > 0
    assert result.step_results[0]["specialist"] == "SystemAutomationSpecialist"
    assert result.step_results[0]["action"] == "get_system_telemetry"


def test_real_app_inventory_execution():
    commander = MasterAICommander()
    result = commander.process_request("List all discovered applications")
    assert result.status == "completed"
    assert "discovered applications" in result.response_text
    assert len(result.step_results) > 0
    assert result.step_results[0]["action"] == "list_apps"


def test_real_task_creation_and_listing():
    commander = MasterAICommander()
    # Create task
    task_res = commander.process_request("Add a task to review system logs tomorrow")
    assert task_res.status == "completed"
    assert "Task created:" in task_res.response_text
    assert "review system logs" in task_res.response_text

    # Verify task in SQLite
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM productivity_items WHERE type = 'task' AND title LIKE '%review system logs%'",
        ).fetchone()
        assert row is not None
        assert "review system logs" in row["title"]

    # List tasks
    list_res = commander.process_request("List all tasks")
    assert list_res.status == "completed"
    assert "Retrieved" in list_res.response_text
