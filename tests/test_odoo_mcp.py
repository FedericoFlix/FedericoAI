import asyncio
import json
from types import SimpleNamespace

from app.core.agent import Agent
from app.core.router import Router
from app.domain.task import Task
from app.plugins.odoo.plugin import OdooPlugin
from app.services.odoo.odoo_mcp_client import OdooMCPClient
from app.services.purchasing.purchase_request_service import PurchaseRequestService
from app.services.whatsapp.document_store import GeneratedDocumentStore


class FakeMCPClient:
    def __init__(self, include_context=False):
        self.calls = []
        self.list_tools_calls = 0
        self.include_context = include_context

    async def list_tools(self):
        self.list_tools_calls += 1
        tools = [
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
                "input_schema": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}},
                },
                "read_only_hint": False,
                "annotations": {"readOnlyHint": False},
            },
        ]
        if self.include_context:
            tools.insert(
                0,
                {
                    "name": "ai_tool_mcp_retrieve_initial_context",
                    "description": "Recupera el contexto inicial",
                    "input_schema": {"type": "object", "properties": {}},
                    "read_only_hint": True,
                    "annotations": {"readOnlyHint": True},
                },
            )
        return {
            "success": True,
            "tools": tools,
        }

    async def call_tool(self, tool_name, arguments=None, approved=False):
        self.calls.append((tool_name, arguments or {}, approved))
        if tool_name == "ai_tool_mcp_retrieve_initial_context":
            return {
                "success": True,
                "message": "Contexto recuperado",
                "structured_content": {"models": ["res.partner"]},
            }
        if tool_name == "search_records":
            return {
                "success": True,
                "message": "Consulta ejecutada",
                "structured_content": {"records": []},
            }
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


class FakeModel:
    def __init__(self, tool_name, arguments):
        self.tool_name = tool_name
        self.arguments = arguments

    async def generate(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=FakeMessage(self.tool_name, self.arguments))
            ]
        )


class FakeGemini:
    pass


class FakeGeminiWithFinal(FakeGemini):
    def __init__(self, tool_name, arguments):
        self.tool_name = tool_name
        self.arguments = arguments
        self.calls = 0
        self.requests = []

    async def generate(self, **kwargs):
        self.calls += 1
        self.requests.append(kwargs)
        if self.calls == 1:
            return await FakeModel(self.tool_name, self.arguments).generate(**kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Consulta finalizada", tool_calls=[]
                    )
                )
            ]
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


def test_ollama_read_queries_only_receive_readonly_mcp_tools():
    plugin = OdooPlugin()
    agent = Agent(Router(FakeManager(plugin)))
    catalog = {
        "success": True,
        "tools": [
            {
                "name": "ai_tool_search",
                "description": "Search for records",
                "input_schema": {"type": "object", "properties": {}},
                "read_only_hint": True,
            },
            {
                "name": "ai_tool_create_records",
                "description": "Create records",
                "input_schema": {"type": "object", "properties": {}},
                "read_only_hint": False,
            },
            {
                "name": "ai_tool_mcp_retrieve_initial_context",
                "description": "Retrieve initial context",
                "input_schema": {"type": "object", "properties": {}},
                "read_only_hint": True,
            },
        ],
    }

    tools, tool_map = asyncio.run(
        agent._build_ai_tools(plugin, catalog, read_only_only=True)
    )
    names = {tool["function"]["name"] for tool in tools}

    assert "odoo_ai_tool_search" in names
    assert "odoo_ai_tool_create_records" not in names
    assert "odoo_ai_tool_create_records" not in tool_map
    assert "cotizar_producto" in names
    assert "preparar_compra" in names


def test_write_intent_detection_for_ollama_tool_filtering():
    assert Agent._requires_write_tools("Creá una orden de compra")
    assert Agent._requires_write_tools("Enviá el documento al proveedor")
    assert Agent._requires_write_tools("Necesito una orden de compra para papel")
    assert not Agent._requires_write_tools("¿Cuál es la última orden de compra?")
    assert not Agent._requires_write_tools("Mostrame el saldo de la cuenta banco")


def test_extract_pdf_from_normalized_mcp_resource():
    result = OdooMCPClient._normalize_call_result(
        "report_purchase_order",
        SimpleNamespace(
            content=[
                SimpleNamespace(
                    type="resource",
                    data=b"pdf-bytes",
                    text=None,
                    mimeType="application/pdf",
                    resource=None,
                    uri=None,
                )
            ],
            structuredContent=None,
            isError=False,
        ),
    )

    pdf = OdooMCPClient.extract_pdf(result)

    assert pdf["success"] is True
    assert pdf["mime_type"] == "application/pdf"
    assert pdf["data"] == b"pdf-bytes"


def test_extract_pdf_from_mcp_embedded_resource():
    result = {
        "content": [
            {
                "type": "resource",
                "mime_type": None,
                "resource": {
                    "mimeType": "application/pdf",
                    "blob": "JVBERi0xLjQK",
                    "uri": "file://purchase-order.pdf",
                },
            }
        ]
    }

    pdf = OdooMCPClient.extract_pdf(result)
    store = GeneratedDocumentStore()
    try:
        reference = store.save_pdf(pdf["data"], "purchase-order.pdf")
        assert store.get(reference).read_bytes() == b"%PDF-1.4\n"
    finally:
        store.clear()


def test_extract_pdf_from_structured_mcp_content():
    result = {
        "structured_content": {
            "report": {
                "mime_type": "application/pdf",
                "filename": "purchase-order.pdf",
                "data": "JVBERi0xLjQK",
            }
        }
    }

    pdf = OdooMCPClient.extract_pdf(result)

    assert pdf["success"] is True
    assert pdf["filename"] == "purchase-order.pdf"
    assert pdf["data"] == "JVBERi0xLjQK"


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
    fake_gemini = FakeGeminiWithFinal(
        "odoo_create_records", '{"name": "Proveedor de prueba"}'
    )
    agent._get_ai_client = lambda: (
        fake_gemini,
        "test-model",
    )

    result = asyncio.run(agent.process_ai("Creá un contacto de prueba"))

    assert result["status"] == "approval_required"
    assert result["tool_name"] == "create_records"
    assert fake_mcp.calls == []

    approved = asyncio.run(agent.approve_pending(result["approval_id"]))

    assert approved["status"] == "completed"
    assert approved["message"] == "Consulta finalizada"
    assert fake_mcp.calls == [("create_records", {"name": "Proveedor de prueba"}, True)]


def test_agent_rejects_parallel_tool_batch_containing_write():
    plugin = OdooPlugin()
    fake_mcp = FakeMCPClient()
    plugin.mcp_client = fake_mcp
    agent = Agent(Router(FakeManager(plugin)))

    class MultiCallCompletions:
        async def generate(self, **kwargs):
            calls = [
                SimpleNamespace(
                    id="write-call",
                    function=SimpleNamespace(
                        name="odoo_create_records",
                        arguments='{"name": "Proveedor de prueba"}',
                    ),
                ),
                SimpleNamespace(
                    id="read-call",
                    function=SimpleNamespace(
                        name="odoo_search_records",
                        arguments="{}",
                    ),
                ),
            ]
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=None, tool_calls=calls)
                    )
                ]
            )

    agent._get_ai_client = lambda: (
        SimpleNamespace(chat=SimpleNamespace(completions=MultiCallCompletions())),
        "test-model",
    )

    result = asyncio.run(agent.process_ai("Creá el contacto y después listalos"))

    assert result["status"] == "error"
    assert fake_mcp.calls == []


def test_agent_loads_initial_odoo_context_only_once():
    plugin = OdooPlugin()
    fake_mcp = FakeMCPClient(include_context=True)
    plugin.mcp_client = fake_mcp
    agent = Agent(Router(FakeManager(plugin)))
    agent._get_ai_client = lambda: (
        FakeGeminiWithFinal("odoo_search_records", "{}"),
        "test-model",
    )

    first = asyncio.run(agent.process_ai("Mostrame los contactos"))
    second = asyncio.run(agent.process_ai("Mostrame también los proveedores"))

    assert first["status"] == "completed"
    assert second["status"] == "completed"
    context_calls = [
        call
        for call in fake_mcp.calls
        if call[0] == "ai_tool_mcp_retrieve_initial_context"
    ]
    assert context_calls == [("ai_tool_mcp_retrieve_initial_context", {}, False)]
    assert fake_mcp.list_tools_calls == 1


def test_agent_keeps_conversational_history_between_messages():
    plugin = OdooPlugin()
    plugin.mcp_client = FakeMCPClient()
    agent = Agent(Router(FakeManager(plugin)))
    fake_gemini = FakeGeminiWithFinal("odoo_search_records", "{}")
    agent._get_ai_client = lambda: (fake_gemini, "test-model")

    first = asyncio.run(agent.process_ai("Mostrame los contactos"))
    second = asyncio.run(agent.process_ai("Ahora filtrá los proveedores"))

    assert first["status"] == "completed"
    assert second["status"] == "completed"
    second_turn_messages = fake_gemini.requests[-2]["messages"]
    user_messages = [
        item["content"] for item in second_turn_messages if item.get("role") == "user"
    ]
    assert user_messages == [
        "Mostrame los contactos",
        "Ahora filtrá los proveedores",
    ]
    assert plugin.mcp_client.list_tools_calls == 1

    agent.reset_conversation()

    assert agent._conversation_messages == []
    assert agent._initial_context_loaded is False
    assert agent._tool_catalog is None


def test_purchase_request_service_normalizes_selection():
    result = PurchaseRequestService().prepare(
        purchase_type="orden_compra",
        supplier="Proveedor de prueba",
        items=[
            {"producto": "Cable Potencia 4x2,5mm2 armado", "cantidad": 100},
            {"producto": "Guardamotor 3RV13 21-1JC10", "cantidad": 1},
        ],
    )

    assert result["success"] is True
    assert result["data"]["estado"] == "pendiente_aprobacion"
    assert result["data"]["cantidad_lineas"] == 2
    assert result["data"]["lineas"][0]["cantidad"] == 100
    assert result["data"]["modifica_odoo"] is False


def test_purchase_request_service_requires_supplier_for_creation():
    result = PurchaseRequestService().prepare(
        purchase_type="solicitud_cotizacion",
        supplier=None,
        items=[{"producto": "Cable de señal", "cantidad": 35}],
    )

    assert result["success"] is True
    assert result["data"]["estado"] == "requiere_proveedor"


def test_agent_prepares_multi_item_purchase_selection_without_writing():
    plugin = OdooPlugin()
    plugin.mcp_client = FakeMCPClient()
    agent = Agent(Router(FakeManager(plugin)))
    arguments = json.dumps(
        {
            "tipo": "solicitud_cotizacion",
            "proveedor": None,
            "items": [
                {"producto": "Cable Potencia 4x2,5mm2 armado", "cantidad": 100},
                {"producto": "Fusible de comando PSR-2A", "cantidad": 1},
            ],
        }
    )
    fake_gemini = FakeGeminiWithFinal("preparar_compra", arguments)
    agent._get_ai_client = lambda: (fake_gemini, "test-model")

    result = asyncio.run(
        agent.process_ai(
            "Prepará una solicitud con los cables y el fusible de la tabla"
        )
    )

    assert result["status"] == "completed"
    tool_messages = [
        item for item in agent._conversation_messages if item.get("role") == "tool"
    ]
    assert len(tool_messages) == 1
    assert '"cantidad_lineas": 2' in tool_messages[0]["content"]
    assert not plugin.mcp_client.calls
