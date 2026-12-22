from types import SimpleNamespace

import asyncio

from app.core.agent import Agent
from app.core.router import Router
from app.domain.task import Task
from app.plugins.odoo.plugin import OdooPlugin
from app.services.odoo.odoo_mcp_client import OdooMCPClient


class FakeMCPClient:
    def __init__(self):
        self.calls = []

    async def list_tools(self):
        return {
            "success": True,
            "tools": [
                {
                    "name": "search_records",
                    "description": "Busca registros",
                    "input_schema": {"type": "object", "properties": {}},
                    "read_only_hint": True,
                    "annotations": {"readOnlyHint": True},
                },
                {
                    "name": "create_records",
                    "description": "Crea registros",
                    "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}},
                    "read_only_hint": False,
                    "annotations": {"readOnlyHint": False},
                },
            ],
        }

    async def call_tool(self, tool_name, arguments=None, approved=False):
        self.calls.append((tool_name, arguments or {}, approved))
        if not approved:
            return {
                "success": True,
                "approval_required": True,
                "message": "Requiere aprobación",
                "data": {"tool_name": tool_name, "arguments": arguments or {}},
            }
        return {
            "success": True,
            "message": "Operación ejecutada",
            "content": [],
            "structured_content": {"created": True},
        }


class FakeManager:
    def __init__(self, plugin):
        self.plugin = plugin

    def get(self, name):
        return self.plugin if name == "odoo" else None


class FakeMessage:
    def __init__(self, tool_name, arguments):
        self.content = None
        self.tool_calls = [
            SimpleNamespace(
                id="call_123",
                function=SimpleNamespace(
                    name=tool_name,
                    arguments=arguments,
                ),
            )
        ]

    def model_dump(self, exclude_none=True):
        return {"role": "assistant", "content": None, "tool_calls": []}


class FakeCompletions:
    def __init__(self, tool_name, arguments):
        self.tool_name = tool_name
        self.arguments = arguments

    async def create(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=FakeMessage(self.tool_name, self.arguments)
                )
            ]
        )


class FakeOpenAI:
    def __init__(self, tool_name, arguments):
        self.chat = SimpleNamespace(
            completions=FakeCompletions(tool_name, arguments)
        )


def test_normalize_tool_reads_mcp_readonly_annotation():
    tool = SimpleNamespace(
        name="search_records",
        title="Search",
        description="Search data",
        inputSchema={"type": "object", "properties": {}},
        annotations={"readOnlyHint": True},
    )

    normalized = OdooMCPClient.normalize_tool(tool)

    assert normalized["name"] == "search_records"
    assert normalized["read_only_hint"] is True
    assert normalized["input_schema"]["type"] == "object"


def test_odoo_plugin_lists_mcp_tools():
    plugin = OdooPlugin()
    plugin.mcp_client = FakeMCPClient()

    result = plugin.execute(
        Task(action="odoo", payload={"operation": "mcp_list_tools"})
    )

    assert result.success is True
    assert len(result.data) == 2


def test_odoo_plugin_keeps_json2_pending_purchase_orders():
    plugin = OdooPlugin()

    class FakeJSON2:
        def search_read(self, *args, **kwargs):
            return {"success": True, "data": [{"id": 15, "name": "PO0015"}]}

    plugin.service = FakeJSON2()
    result = plugin.execute(Task(action="odoo", payload={}))

    assert result.success is True
    assert result.data["ordenes"][0]["name"] == "PO0015"


def test_agent_blocks_mcp_write_until_explicit_approval():
    plugin = OdooPlugin()
    fake_mcp = FakeMCPClient()
    plugin.mcp_client = fake_mcp
    agent = Agent(Router(FakeManager(plugin)))
    agent._get_ai_client = lambda: (
        FakeOpenAI("odoo_create_records", '{"name": "Proveedor de prueba"}'),
        "test-model",
    )

    result = asyncio.run(agent.process_ai("Creá un contacto de prueba"))

    assert result["status"] == "approval_required"
    assert result["tool_name"] == "create_records"
    assert fake_mcp.calls == []

    approved = asyncio.run(agent.approve_pending(result["approval_id"]))

    assert approved["status"] == "completed"
    assert fake_mcp.calls == [
        ("create_records", {"name": "Proveedor de prueba"}, True)
    ]