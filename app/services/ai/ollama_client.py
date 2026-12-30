from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


class OllamaClient:
    """Cliente local de Ollama compatible con el flujo de herramientas del agente."""

    def __init__(
        self,
        base_url="http://localhost:11434",
        timeout=180,
        context_length=16384,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.context_length = context_length
        self._function_names_by_id = {}

    @staticmethod
    def _json_value(value):
        if isinstance(value, dict):
            return value
        try:
            return json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}

    def _convert_messages(self, messages):
        converted = []
        for message in messages:
            role = message.get("role")
            if role in {"system", "user"}:
                converted.append(
                    {"role": role, "content": message.get("content") or ""}
                )
            elif role == "assistant":
                converted_message = {
                    "role": "assistant",
                    "content": message.get("content") or "",
                }
                tool_calls = []
                for call in message.get("tool_calls", []) or []:
                    function = call.get("function", {})
                    name = function.get("name", "")
                    call_id = call.get("id") or str(uuid4())
                    self._function_names_by_id[call_id] = name
                    tool_calls.append(
                        {
                            "function": {
                                "name": name,
                                "arguments": self._json_value(
                                    function.get("arguments")
                                ),
                            }
                        }
                    )
                if tool_calls:
                    converted_message["tool_calls"] = tool_calls
                converted.append(converted_message)
            elif role == "tool":
                call_id = message.get("tool_call_id", "")
                converted.append(
                    {
                        "role": "tool",
                        "name": self._function_names_by_id.get(call_id, "tool_result"),
                        "content": message.get("content", ""),
                    }
                )
        return converted

    @staticmethod
    def _convert_tools(tools):
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.get("function", {}).get("name", ""),
                    "description": tool.get("function", {}).get("description", ""),
                    "parameters": tool.get("function", {}).get("parameters")
                    or {"type": "object", "properties": {}},
                },
            }
            for tool in tools or []
        ]

    def _request(self, payload):
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Ollama respondió HTTP {error.code}: {details}"
            ) from error
        except URLError as error:
            raise RuntimeError(
                "No se pudo conectar con Ollama. Verificá que esté ejecutándose "
                "en la URL configurada."
            ) from error
        except TimeoutError as error:
            raise RuntimeError(
                "Ollama excedió el tiempo de espera configurado."
            ) from error

    @staticmethod
    def _normalize_response(response):
        message = response.get("message") or {}
        tool_calls = []
        for call in message.get("tool_calls", []) or []:
            function = call.get("function") or {}
            arguments = function.get("arguments") or {}
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = {}
            tool_calls.append(
                SimpleNamespace(
                    id=call.get("id") or str(uuid4()),
                    function=SimpleNamespace(
                        name=function.get("name", ""),
                        arguments=json.dumps(arguments, ensure_ascii=False),
                    ),
                )
            )

        content = message.get("content") or None

        def model_dump(exclude_none=True):
            serialized = {"role": "assistant", "content": content}
            if tool_calls:
                serialized["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in tool_calls
                ]
            return serialized

        assistant_message = SimpleNamespace(
            role="assistant",
            content=content,
            tool_calls=tool_calls,
            model_dump=model_dump,
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=assistant_message)])

    async def generate(self, **kwargs):
        payload = {
            "model": kwargs["model"],
            "messages": self._convert_messages(kwargs.get("messages", [])),
            "stream": False,
            "options": {
                "num_ctx": self.context_length,
                "num_predict": kwargs.get("max_completion_tokens", 2048),
            },
        }
        tools = self._convert_tools(kwargs.get("tools", []))
        if tools:
            payload["tools"] = tools

        response = await asyncio.to_thread(self._request, payload)
        normalized = self._normalize_response(response)
        for call in normalized.choices[0].message.tool_calls:
            self._function_names_by_id[call.id] = call.function.name
        return normalized
