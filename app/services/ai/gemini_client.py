from __future__ import annotations

import json
from types import SimpleNamespace
from uuid import uuid4


def _clean_schema(schema):
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}

    cleaned = {}
    for key, value in schema.items():
        if key == "additionalProperties":
            continue
        if key == "type" and isinstance(value, list):
            cleaned[key] = next((item for item in value if item != "null"), "string")
            if "null" in value:
                cleaned["nullable"] = True
        elif key == "properties" and isinstance(value, dict):
            cleaned[key] = {name: _clean_schema(item) for name, item in value.items()}
        elif key == "items":
            cleaned[key] = _clean_schema(value)
        elif isinstance(value, dict):
            cleaned[key] = _clean_schema(value)
        elif isinstance(value, list):
            cleaned[key] = [
                _clean_schema(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            cleaned[key] = value
    return cleaned


class GeminiModel:
    """Adapta el historial interno del agente al SDK oficial google-genai."""

    def __init__(self, client):
        self.client = client
        self._function_names_by_id = {}

    @staticmethod
    def _json_value(value):
        try:
            return json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}

    def _convert_messages(self, messages):
        system_instruction = ""
        contents = []

        for message in messages:
            role = message.get("role")
            if role == "system":
                system_instruction = message.get("content") or ""
            elif role == "user":
                contents.append(
                    {"role": "user", "parts": [{"text": message.get("content", "")}]}
                )
            elif role == "assistant":
                parts = []
                if message.get("content"):
                    parts.append({"text": message["content"]})
                for call in message.get("tool_calls", []) or []:
                    function = call.get("function", {})
                    name = function.get("name", "")
                    call_id = call.get("id") or str(uuid4())
                    self._function_names_by_id[call_id] = name
                    function_call = {
                        "id": call_id,
                        "name": name,
                        "args": self._json_value(function.get("arguments")),
                    }
                    part = {"functionCall": function_call}
                    if call.get("thought_signature") is not None:
                        part["thoughtSignature"] = call["thought_signature"]
                    parts.append(part)
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                call_id = message.get("tool_call_id", "")
                name = self._function_names_by_id.get(call_id, "tool_result")
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "id": call_id,
                                    "name": name,
                                    "response": {
                                        "result": self._json_value(
                                            message.get("content", "{}")
                                        )
                                    },
                                }
                            }
                        ],
                    }
                )

        return system_instruction, contents

    @staticmethod
    def _convert_tools(tools):
        declarations = []
        for tool in tools or []:
            function = tool.get("function", {})
            declaration = {
                "name": function.get("name", ""),
                "description": function.get("description", ""),
            }
            parameters = function.get("parameters")
            if parameters and (
                parameters.get("properties") or parameters.get("required")
            ):
                declaration["parameters"] = _clean_schema(parameters)
            declarations.append(declaration)
        return [{"function_declarations": declarations}] if declarations else None

    @staticmethod
    def _normalize_response(response):
        candidate = (getattr(response, "candidates", None) or [None])[0]
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        text_parts = []
        tool_calls = []
        for part in parts:
            text = getattr(part, "text", None)
            if text:
                text_parts.append(text)
            function_call = getattr(part, "function_call", None)
            if function_call is None and isinstance(part, dict):
                function_call = part.get("functionCall") or part.get("function_call")
            if function_call is None:
                continue
            thought_signature = getattr(part, "thought_signature", None)
            if thought_signature is None and isinstance(part, dict):
                thought_signature = part.get(
                    "thoughtSignature", part.get("thought_signature")
                )
            if isinstance(function_call, dict):
                name = function_call.get("name", "")
                arguments = function_call.get("args") or {}
                call_id = function_call.get("id") or str(uuid4())
            else:
                name = getattr(function_call, "name", "")
                arguments = getattr(function_call, "args", None) or {}
                call_id = getattr(function_call, "id", None) or str(uuid4())
                if thought_signature is None:
                    thought_signature = getattr(
                        function_call, "thought_signature", None
                    )
            call = SimpleNamespace(
                id=call_id,
                function=SimpleNamespace(
                    name=name,
                    arguments=json.dumps(arguments, ensure_ascii=False),
                )
            )
            if thought_signature is not None:
                call.thought_signature = thought_signature
            tool_calls.append(call)

        text = "\n".join(text_parts)
        if not text and not tool_calls:
            try:
                text = response.text
            except (AttributeError, ValueError):
                text = None

        def model_dump(exclude_none=True):
            serialized = {"role": "assistant", "content": text}
            if tool_calls:
                serialized["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                        **(
                            {"thought_signature": call.thought_signature}
                            if hasattr(call, "thought_signature")
                            else {}
                        ),
                    }
                    for call in tool_calls
                ]
            return serialized

        message = SimpleNamespace(
            role="assistant",
            content=text,
            tool_calls=tool_calls,
            model_dump=model_dump,
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    async def generate(self, **kwargs):
        from google.genai import types

        system_instruction, contents = self._convert_messages(
            kwargs.get("messages", [])
        )
        tools = self._convert_tools(kwargs.get("tools", []))
        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
            max_output_tokens=kwargs.get("max_completion_tokens", 2048),
        )
        response = await self.client.aio.models.generate_content(
            model=kwargs["model"],
            contents=contents,
            config=config,
        )
        normalized = self._normalize_response(response)
        for call in normalized.choices[0].message.tool_calls:
            self._function_names_by_id[call.id] = call.function.name
        return normalized


class GeminiClient:
    def __init__(self, api_key: str):
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self.model = GeminiModel(self._client)

    async def generate(self, **kwargs):
        return await self.model.generate(**kwargs)
