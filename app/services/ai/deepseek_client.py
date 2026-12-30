from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


class DeepSeekClient:
    """Cliente de chat completions de DeepSeek compatible con function calling."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        timeout: float = 120,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @staticmethod
    def _json_value(value):
        if isinstance(value, dict):
            return value
        try:
            return json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}

    @classmethod
    def _convert_messages(cls, messages):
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
                    "content": message.get("content"),
                }
                tool_calls = []
                for call in message.get("tool_calls", []) or []:
                    function = call.get("function", {})
                    tool_calls.append(
                        {
                            "id": call.get("id") or str(uuid4()),
                            "type": "function",
                            "function": {
                                "name": function.get("name", ""),
                                "arguments": json.dumps(
                                    cls._json_value(function.get("arguments")),
                                    ensure_ascii=False,
                                ),
                            },
                        }
                    )
                if tool_calls:
                    converted_message["tool_calls"] = tool_calls
                converted.append(converted_message)
            elif role == "tool":
                converted.append(
                    {
                        "role": "tool",
                        "tool_call_id": message.get("tool_call_id", ""),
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
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"DeepSeek respondió HTTP {error.code}: {details}"
            ) from error
        except URLError as error:
            raise RuntimeError("No se pudo conectar con la API de DeepSeek.") from error
        except TimeoutError as error:
            raise RuntimeError(
                "DeepSeek excedió el tiempo de espera configurado."
            ) from error

    @staticmethod
    def _normalize_response(response):
        choices = response.get("choices") or []
        if not choices:
            raise RuntimeError("DeepSeek devolvió una respuesta sin opciones.")
        raw_message = choices[0].get("message") or {}
        tool_calls = []
        for call in raw_message.get("tool_calls", []) or []:
            function = call.get("function") or {}
            arguments = function.get("arguments") or "{}"
            if not isinstance(arguments, str):
                arguments = json.dumps(arguments, ensure_ascii=False)
            tool_calls.append(
                SimpleNamespace(
                    id=call.get("id") or str(uuid4()),
                    function=SimpleNamespace(
                        name=function.get("name", ""),
                        arguments=arguments,
                    ),
                )
            )

        content = raw_message.get("content")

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
            "max_tokens": kwargs.get("max_completion_tokens", 2048),
        }
        tools = self._convert_tools(kwargs.get("tools", []))
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        response = await asyncio.to_thread(self._request, payload)
        return self._normalize_response(response)
