import asyncio
import json
from types import SimpleNamespace

from app.core.agent import Agent
from app.core.router import Router
from app.domain.plugin_result import PluginResult
from app.plugins.odoo.plugin import OdooPlugin
from app.services.whatsapp.document_store import GeneratedDocumentStore
from app.services.whatsapp.whatsapp_service import WhatsAppService


class MockResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_document_store_accepts_base64_pdf_and_cleans_session():
    store = GeneratedDocumentStore()
    document_id = store.save_pdf("JVBERi0xLjQK", "purchase.pdf")

    assert store.get(document_id).read_bytes() == b"%PDF-1.4\n"
    assert store.document_ids() == [document_id]

    store.clear()

    assert store.document_ids() == []


def test_document_store_rejects_non_pdf_content():
    store = GeneratedDocumentStore()

    try:
        store.save_pdf("bm90IGEgcGRm", "bad.pdf")
    except ValueError as error:
        assert "PDF" in str(error)
    else:
        raise AssertionError("Se esperaba rechazar contenido que no es PDF.")
    finally:
        store.clear()


def test_whatsapp_requires_approval_before_network_call(tmp_path):
    pdf = tmp_path / "orden.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    service = WhatsAppService()

    result = service.send_pdf(
        recipient="+54 9 11 5555-5555",
        file_path=str(pdf),
        approved=False,
    )

    assert result["approval_required"] is True


def test_whatsapp_normalizes_and_validates_phone():
    assert WhatsAppService.normalize_phone("+54 (9) 11-5555-5555") == ("5491155555555")
    assert WhatsAppService.validate_phone("+54 9 11 5555-5555") is True
    assert WhatsAppService.validate_phone("123") is False


def test_whatsapp_uploads_and_sends_pdf(tmp_path):
    pdf = tmp_path / "orden.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    service = WhatsAppService()
    service.phone_number_id = "phone-id"
    service.access_token = "test-token"
    service.api_version = "v25.0"
    calls = []

    def mock_post(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/media"):
            return MockResponse({"id": "media-123"})
        return MockResponse({"messages": [{"id": "message-123"}]})

    service.session.post = mock_post

    result = service.send_pdf(
        recipient="+54 9 11 5555-5555",
        file_path=str(pdf),
        caption="Orden de compra",
        approved=True,
    )

    assert result["success"] is True
    assert len(calls) == 2
    assert calls[1][1]["json"]["document"]["id"] == "media-123"


def test_whatsapp_rejects_non_pdf(tmp_path):
    text_file = tmp_path / "orden.txt"
    text_file.write_text("contenido", encoding="utf-8")
    service = WhatsAppService()
    service.phone_number_id = "phone-id"
    service.access_token = "test-token"
    service.api_version = "v25.0"

    result = service.send_pdf(
        recipient="5491155555555",
        file_path=str(text_file),
        approved=True,
    )

    assert result["success"] is False
    assert "PDF" in result["message"]


class FakeMCPClient:
    def __init__(self, with_write=False):
        self.with_write = with_write
        self.calls = []

    async def list_tools(self):
        tools = []
        if self.with_write:
            tools.append(
                {
                    "name": "create_records",
                    "description": "Crea un documento de compra",
                    "input_schema": {
                        "type": "object",
                        "properties": {"model": {"type": "string"}},
                        "required": ["model"],
                    },
                    "read_only_hint": False,
                }
            )
        return {"success": True, "tools": tools}

    async def call_tool(self, tool_name, arguments=None, approved=False):
        self.calls.append((tool_name, arguments, approved))
        if not approved:
            return {"success": True, "approval_required": True}
        return {
            "success": True,
            "message": "Orden creada",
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
            ],
        }


class FakeModel:
    def __init__(self, tool_name, arguments):
        self.tool_name = tool_name
        self.arguments = arguments
        self.calls = 0

    async def generate(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            message = SimpleNamespace(
                content=None,
                tool_calls=[
                    SimpleNamespace(
                        id="whatsapp-call",
                        function=SimpleNamespace(
                            name=self.tool_name,
                            arguments=self.arguments,
                        ),
                    )
                ],
                model_dump=lambda **kwargs: {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "whatsapp-call",
                            "type": "function",
                            "function": {
                                "name": self.tool_name,
                                "arguments": self.arguments,
                            },
                        }
                    ],
                },
            )
        else:
            message = SimpleNamespace(
                content="WhatsApp aceptó el envío",
                tool_calls=[],
                model_dump=lambda **kwargs: {
                    "role": "assistant",
                    "content": "WhatsApp aceptó el envío",
                },
            )
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class SequenceCompletions:
    def __init__(self, calls):
        self.calls = calls
        self.index = 0

    async def generate(self, **kwargs):
        response = self.calls[self.index]
        self.index += 1
        if response is None:
            message = SimpleNamespace(
                content="Orden creada y PDF enviado",
                tool_calls=[],
                model_dump=lambda **kwargs: {
                    "role": "assistant",
                    "content": "Orden creada y PDF enviado",
                },
            )
        else:
            tool_name, arguments, call_id = response
            if callable(arguments):
                arguments = arguments()
            message = SimpleNamespace(
                content=None,
                tool_calls=[
                    SimpleNamespace(
                        id=call_id,
                        function=SimpleNamespace(
                            name=tool_name,
                            arguments=json.dumps(arguments),
                        ),
                    )
                ],
                model_dump=lambda **kwargs: {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": tool_name,
                                "arguments": json.dumps(arguments),
                            },
                        }
                    ],
                },
            )
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeWhatsAppPlugin:
    def __init__(self):
        self.calls = []

    def execute(self, task):
        self.calls.append(task.payload)
        return PluginResult(
            success=True,
            message="WhatsApp aceptó el envío",
            data={"messages": [{"id": "message-123"}]},
        )


class FakeManager:
    def __init__(self, odoo_plugin, whatsapp_plugin):
        self.plugins = {"odoo": odoo_plugin, "whatsapp": whatsapp_plugin}

    def get(self, name):
        return self.plugins.get(name)


def test_agent_requires_separate_approval_to_send_generated_pdf():
    odoo_plugin = OdooPlugin()
    odoo_plugin.mcp_client = FakeMCPClient()
    whatsapp_plugin = FakeWhatsAppPlugin()
    agent = Agent(Router(FakeManager(odoo_plugin, whatsapp_plugin)))
    document_id = agent._generated_documents.save_pdf(
        b"%PDF-1.4\n", "purchase-order.pdf"
    )
    arguments = json.dumps(
        {
            "referencia_pdf": document_id,
            "destinatario": "+54 9 11 5555-5555",
            "leyenda": "Orden de compra",
        }
    )
    fake_model = FakeModel("enviar_pdf_whatsapp", arguments)
    agent._get_ai_client = lambda: (fake_model, "test-model")

    pending = asyncio.run(agent.process_ai("Enviá el PDF al proveedor"))

    assert pending["status"] == "approval_required"
    assert whatsapp_plugin.calls == []

    result = asyncio.run(agent.approve_pending(pending["approval_id"]))

    assert result["status"] == "completed"
    assert len(whatsapp_plugin.calls) == 1
    assert whatsapp_plugin.calls[0]["approved"] is True
    agent._generated_documents.clear()


def test_purchase_pdf_and_whatsapp_require_two_approvals():
    odoo_plugin = OdooPlugin()
    fake_mcp = FakeMCPClient(with_write=True)
    odoo_plugin.mcp_client = fake_mcp
    whatsapp_plugin = FakeWhatsAppPlugin()
    agent = Agent(Router(FakeManager(odoo_plugin, whatsapp_plugin)))
    fake_model = SequenceCompletions(
        [
            (
                "odoo_create_records",
                {"model": "purchase.order"},
                "purchase-call",
            ),
            (
                "enviar_pdf_whatsapp",
                lambda: {
                    "referencia_pdf": agent._generated_documents.document_ids()[0],
                    "destinatario": "+54 9 11 5555-5555",
                    "leyenda": "Orden de compra",
                },
                "whatsapp-call",
            ),
            None,
        ]
    )
    agent._get_ai_client = lambda: (
        fake_model,
        "test-model",
    )

    first = asyncio.run(agent.process_ai("Creá la orden de compra"))
    assert first["status"] == "approval_required"
    assert whatsapp_plugin.calls == []

    second = asyncio.run(agent.approve_pending(first["approval_id"]))
    assert second["status"] == "approval_required"
    assert second["tool_name"] == "enviar_pdf_whatsapp"
    assert whatsapp_plugin.calls == []

    third = asyncio.run(agent.approve_pending(second["approval_id"]))
    assert third["status"] == "completed"
    assert len(fake_mcp.calls) == 1
    assert len(whatsapp_plugin.calls) == 1
    agent._generated_documents.clear()
