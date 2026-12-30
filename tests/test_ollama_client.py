import asyncio
import json
import os
from unittest.mock import patch

from app.core import agent as agent_module
from app.core.agent import Agent
from app.services.ai.deepseek_client import DeepSeekClient
from app.services.ai.ollama_client import OllamaClient


def test_agent_selects_ollama_from_environment():
    agent = Agent(router=None)
    with (
        patch.object(agent_module, "load_dotenv"),
        patch.dict(
            os.environ,
            {
                "AI_PROVIDER": "ollama",
                "OLLAMA_MODEL": "qwen2.5:7b",
                "OLLAMA_BASE_URL": "http://localhost:11434",
                "OLLAMA_TIMEOUT": "120",
                "OLLAMA_CONTEXT_LENGTH": "8192",
            },
            clear=False,
        ),
    ):
        client, model = agent._get_ai_client()

    assert isinstance(client, OllamaClient)
    assert model == "qwen2.5:7b"
    assert client.timeout == 120
    assert client.context_length == 8192


def test_ollama_client_converts_tool_history_and_normalizes_response():
    client = OllamaClient()
    messages = [
        {"role": "system", "content": "Respondé en español"},
        {"role": "user", "content": "Buscá órdenes"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call-1",
                    "function": {
                        "name": "odoo_search",
                        "arguments": '{"limit": 1}',
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call-1",
            "content": '{"records": []}',
        },
    ]

    converted = client._convert_messages(messages)

    assert converted[0] == {"role": "system", "content": "Respondé en español"}
    assert converted[2]["tool_calls"][0]["function"] == {
        "name": "odoo_search",
        "arguments": {"limit": 1},
    }
    assert converted[3] == {
        "role": "tool",
        "name": "odoo_search",
        "content": '{"records": []}',
    }

    result = (
        OllamaClient._normalize_response(
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "odoo_search",
                                "arguments": {"limit": 1},
                            }
                        }
                    ],
                }
            }
        )
        .choices[0]
        .message
    )

    assert result.tool_calls[0].function.name == "odoo_search"
    assert json.loads(result.tool_calls[0].function.arguments) == {"limit": 1}


def test_ollama_generate_sends_tools_and_model_options():
    client = OllamaClient()
    captured = {}

    def fake_request(payload):
        captured.update(payload)
        return {"message": {"role": "assistant", "content": "Listo"}}

    client._request = fake_request
    result = asyncio.run(
        client.generate(
            model="qwen2.5:7b",
            messages=[{"role": "user", "content": "Hola"}],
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
    assert captured["model"] == "qwen2.5:7b"
    assert captured["stream"] is False
    assert captured["options"]["num_predict"] == 512
    assert captured["options"]["num_ctx"] == 16384
    assert captured["tools"][0]["function"]["name"] == "lookup"


def test_agent_selects_deepseek_from_environment():
    agent = Agent(router=None)
    with (
        patch.object(agent_module, "load_dotenv"),
        patch.dict(
            os.environ,
            {
                "AI_PROVIDER": "deepseek",
                "DEEPSEEK_API_KEY": "test-key",
                "DEEPSEEK_MODEL": "deepseek-chat",
                "DEEPSEEK_TIMEOUT": "90",
            },
            clear=False,
        ),
    ):
        client, model = agent._get_ai_client()

    assert isinstance(client, DeepSeekClient)
    assert model == "deepseek-chat"
    assert client.timeout == 90


def test_deepseek_client_converts_tool_history_and_normalizes_tool_call():
    client = DeepSeekClient(api_key="test-key")
    messages = client._convert_messages(
        [
            {"role": "user", "content": "Buscá órdenes"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-1",
                        "function": {
                            "name": "odoo_ai_tool_search",
                            "arguments": '{"model_name": "purchase.order"}',
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "call-1",
                "content": '{"records": []}',
            },
        ]
    )

    assert messages[1]["tool_calls"][0]["function"]["arguments"] == (
        '{"model_name": "purchase.order"}'
    )
    assert messages[2]["tool_call_id"] == "call-1"
    assert messages[2]["role"] == "tool"

    message = (
        DeepSeekClient._normalize_response(
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call-2",
                                    "type": "function",
                                    "function": {
                                        "name": "odoo_ai_tool_search",
                                        "arguments": '{"limit": 1}',
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        )
        .choices[0]
        .message
    )

    assert message.tool_calls[0].id == "call-2"
    assert message.tool_calls[0].function.name == "odoo_ai_tool_search"
    assert json.loads(message.tool_calls[0].function.arguments) == {"limit": 1}


def test_deepseek_generate_sends_openai_compatible_tool_payload():
    client = DeepSeekClient(api_key="test-key")
    captured = {}

    def fake_request(payload):
        captured.update(payload)
        return {"choices": [{"message": {"role": "assistant", "content": "Respuesta"}}]}

    client._request = fake_request
    result = asyncio.run(
        client.generate(
            model="deepseek-chat",
            messages=[{"role": "user", "content": "Hola"}],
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
            max_completion_tokens=300,
        )
    )

    assert result.choices[0].message.content == "Respuesta"
    assert captured["model"] == "deepseek-chat"
    assert captured["max_tokens"] == 300
    assert captured["tool_choice"] == "auto"
    assert captured["tools"][0]["function"]["name"] == "lookup"
