import asyncio
import json
from types import SimpleNamespace

from app.services.ai.gemini_client import GeminiModel, _clean_schema


def test_gemini_adapter_converts_tool_schemas_and_history():
    adapter = GeminiModel(client=None)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "lookup",
                "description": "Busca registros",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "optional": {"type": ["string", "null"]},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
        }
    ]

    declarations = adapter._convert_tools(tools)
    system, contents = adapter._convert_messages(
        [
            {"role": "system", "content": "Respondé en español"},
            {"role": "user", "content": "Buscá proveedores"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-a",
                        "function": {
                            "name": "lookup",
                            "arguments": '{"query":"proveedor"}',
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "call-a",
                "content": '{"records":[]}',
            },
        ]
    )

    assert system == "Respondé en español"
    assert declarations[0]["function_declarations"][0]["name"] == "lookup"
    assert declarations[0]["function_declarations"][0]["parameters"]["properties"][
        "optional"
    ] == {"type": "string", "nullable": True}
    assert contents[1]["parts"][0]["functionCall"]["args"] == {"query": "proveedor"}
    assert contents[2]["parts"][0]["functionResponse"]["name"] == "lookup"
    assert contents[2]["parts"][0]["functionResponse"]["response"]["result"] == {
        "records": []
    }


def test_gemini_adapter_normalizes_function_calls_and_text():
    response = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[
                        SimpleNamespace(text="Voy a consultar"),
                        SimpleNamespace(
                            function_call=SimpleNamespace(
                                name="lookup",
                                args={"query": "proveedores"},
                                id="gemini-call-1",
                            ),
                            thought_signature="signature-1",
                        ),
                    ]
                )
            )
        ]
    )

    message = GeminiModel._normalize_response(response).choices[0].message

    assert message.content == "Voy a consultar"
    assert message.tool_calls[0].function.name == "lookup"
    assert json.loads(message.tool_calls[0].function.arguments) == {
        "query": "proveedores"
    }
    assert message.model_dump()["tool_calls"][0]["id"] == "gemini-call-1"
    assert message.model_dump()["tool_calls"][0]["thought_signature"] == "signature-1"

    _, contents = GeminiModel(client=None)._convert_messages([message.model_dump()])
    assert contents[0]["parts"][1]["thoughtSignature"] == "signature-1"


def test_gemini_adapter_does_not_read_text_for_function_calls():
    class Response:
        candidates = [
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[
                        SimpleNamespace(
                            function_call=SimpleNamespace(
                                name="lookup",
                                args={},
                                id="gemini-call-2",
                            )
                        )
                    ]
                )
            )
        ]

        @property
        def text(self):
            raise AssertionError("text should not be read for a function call")

    message = GeminiModel._normalize_response(Response()).choices[0].message

    assert message.tool_calls[0].function.name == "lookup"


def test_clean_schema_removes_fields_unsupported_by_gemini():
    schema = _clean_schema(
        {
            "type": "object",
            "properties": {
                "name": {"type": "string", "nullable": False},
            },
            "additionalProperties": False,
        }
    )

    assert "additionalProperties" not in schema
    assert schema["properties"]["name"]["type"] == "string"


def test_gemini_tool_without_arguments_omits_empty_schema():
    declarations = GeminiModel._convert_tools(
        [
            {
                "function": {
                    "name": "get_context",
                    "description": "Obtiene contexto",
                    "parameters": {"type": "object", "properties": {}},
                }
            }
        ]
    )

    assert "parameters" not in declarations[0]["function_declarations"][0]


def test_gemini_adapter_builds_sdk_config_without_auto_executing_tools():
    class FakeModels:
        def __init__(self):
            self.kwargs = None

        async def generate_content(self, **kwargs):
            self.kwargs = kwargs
            return SimpleNamespace(
                candidates=[
                    SimpleNamespace(
                        content=SimpleNamespace(parts=[SimpleNamespace(text="Listo")])
                    )
                ]
            )

    models = FakeModels()
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    adapter = GeminiModel(client)

    result = asyncio.run(
        adapter.generate(
            model="gemini-test",
            messages=[
                {"role": "system", "content": "Respondé en español"},
                {"role": "user", "content": "Hola"},
            ],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "lookup",
                        "description": "Busca",
                        "parameters": {
                            "type": "object",
                            "properties": {"query": {"type": "string"}},
                        },
                    },
                }
            ],
            max_completion_tokens=512,
        )
    )

    assert result.choices[0].message.content == "Listo"
    config = models.kwargs["config"]
    assert config.automatic_function_calling.disable is True
    assert config.max_output_tokens == 512
    assert config.system_instruction == "Respondé en español"
