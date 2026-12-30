from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

from dotenv import load_dotenv

from app.core.paths import PROJECT_ROOT


class OdooMCPClient:
    """Cliente del servidor MCP nativo de Odoo 20 mediante Streamable HTTP.

    La API JSON-2 permanece separada en OdooService. Esta clase descubre e invoca
    herramientas MCP, y exige aprobación explícita para herramientas no marcadas
    como de solo lectura.
    """

    def __init__(self) -> None:
        load_dotenv(PROJECT_ROOT / ".env")

        import os

        base_url = os.getenv("ODOO_URL", "").rstrip("/")
        self.url = os.getenv(
            "ODOO_MCP_URL",
            f"{base_url}/mcp" if base_url else "",
        ).rstrip("/")
        self.api_key = os.getenv("ODOO_MCP_API_KEY", "")
        self.timeout_seconds = float(os.getenv("ODOO_MCP_TIMEOUT", "30"))
        self.sse_read_timeout_seconds = float(
            os.getenv("ODOO_MCP_SSE_READ_TIMEOUT", "300")
        )

    @staticmethod
    def _plain(value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, bytes):
            return value
        if isinstance(value, (dict, list, str, int, float, bool)):
            return value
        if hasattr(value, "model_dump"):
            try:
                return value.model_dump(by_alias=True, exclude_none=True)
            except TypeError:
                return value.model_dump(exclude_none=True)
        if hasattr(value, "dict"):
            try:
                return value.dict(by_alias=True, exclude_none=True)
            except TypeError:
                return value.dict(exclude_none=True)
        return str(value)

    @classmethod
    def normalize_tool(cls, tool: Any) -> dict:
        annotations = cls._plain(getattr(tool, "annotations", None)) or {}
        if not isinstance(annotations, dict):
            annotations = {}

        input_schema = getattr(tool, "inputSchema", None)
        if input_schema is None:
            input_schema = getattr(tool, "input_schema", None)
        input_schema = cls._plain(input_schema)
        if not isinstance(input_schema, dict):
            input_schema = {"type": "object", "properties": {}}

        read_only = (
            annotations.get(
                "readOnlyHint",
                annotations.get("read_only_hint", False),
            )
            is True
        )

        return {
            "name": getattr(tool, "name", ""),
            "title": getattr(tool, "title", None),
            "description": getattr(tool, "description", "") or "",
            "input_schema": input_schema,
            "annotations": annotations,
            "read_only_hint": read_only,
        }

    @asynccontextmanager
    async def _open_session(self):
        if not self.url or not self.api_key:
            raise RuntimeError(
                "Configuración MCP incompleta. Definí ODOO_MCP_URL y "
                "ODOO_MCP_API_KEY en el archivo .env. La API Key debe tener "
                "el ámbito MCP de Odoo."
            )

        try:
            from mcp import ClientSession
            from mcp.client.streamable_http import streamablehttp_client
        except ImportError as error:
            raise RuntimeError(
                "No está instalado el SDK MCP compatible. Ejecutá "
                "pip install -r requirements.txt."
            ) from error

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "FedericoAI/0.8",
        }

        async with streamablehttp_client(
            url=self.url,
            headers=headers,
            timeout=timedelta(seconds=self.timeout_seconds),
            sse_read_timeout=timedelta(seconds=self.sse_read_timeout_seconds),
        ) as (read_stream, write_stream, _get_session_id):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session

    async def list_tools(self) -> dict:
        try:
            async with self._open_session() as session:
                response = await session.list_tools()
                tools = [self.normalize_tool(tool) for tool in response.tools]

            return {
                "success": True,
                "message": f"Odoo MCP informó {len(tools)} herramientas disponibles.",
                "tools": tools,
            }
        except Exception as error:
            return {
                "success": False,
                "message": (
                    "No se pudo consultar el servidor MCP de Odoo: "
                    f"{type(error).__name__}: {error}"
                ),
            }

    @staticmethod
    def _normalize_call_result(tool_name: str, result: Any) -> dict:
        content_items = []
        for item in getattr(result, "content", []) or []:
            resource = getattr(item, "resource", None)
            resource_link = getattr(item, "uri", None)
            content_items.append(
                {
                    "type": getattr(item, "type", "unknown"),
                    "text": getattr(item, "text", None),
                    "data": getattr(item, "data", None),
                    "mime_type": getattr(item, "mimeType", None),
                    "resource": OdooMCPClient._plain(resource),
                    "uri": resource_link,
                }
            )

        structured = getattr(result, "structuredContent", None)
        if structured is None:
            structured = getattr(result, "structured_content", None)

        is_error = bool(getattr(result, "isError", False))
        return {
            "success": not is_error,
            "tool": tool_name,
            "is_error": is_error,
            "content": content_items,
            "structured_content": OdooMCPClient._plain(structured),
        }

    @staticmethod
    def extract_pdf(result: dict) -> dict:
        """Extrae el primer PDF informado por una respuesta MCP normalizada."""

        def find_embedded_pdf(value):
            if isinstance(value, dict):
                mime_type = str(
                    value.get("mimeType")
                    or value.get("mime_type")
                    or value.get("content_type")
                    or ""
                ).lower()
                if mime_type == "application/pdf":
                    return {
                        "success": True,
                        "mime_type": mime_type,
                        "data": value.get("blob") or value.get("data"),
                        "filename": value.get("filename") or value.get("name"),
                        "uri": value.get("uri"),
                    }
                for child in value.values():
                    found = find_embedded_pdf(child)
                    if found:
                        return found
            elif isinstance(value, list):
                for child in value:
                    found = find_embedded_pdf(child)
                    if found:
                        return found
            return None

        for item in result.get("content", []) or []:
            mime_type = (item.get("mime_type") or "").lower()
            resource = item.get("resource") or {}
            if not isinstance(resource, dict):
                resource = {}
            resource_mime = str(
                resource.get("mimeType") or resource.get("mime_type") or ""
            ).lower()
            if mime_type == "application/pdf" or resource_mime == "application/pdf":
                return {
                    "success": True,
                    "mime_type": "application/pdf",
                    "data": item.get("data") or resource.get("blob"),
                    "text": item.get("text") or resource.get("text"),
                    "filename": resource.get("filename") or resource.get("name"),
                    "uri": item.get("uri") or resource.get("uri"),
                }

        structured_pdf = find_embedded_pdf(result.get("structured_content"))
        if structured_pdf:
            return structured_pdf

        return {
            "success": False,
            "message": "La respuesta MCP no contiene un archivo PDF.",
        }

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict | None = None,
        approved: bool = False,
    ) -> dict:
        if not tool_name:
            return {
                "success": False,
                "message": "Falta el nombre de la herramienta MCP.",
            }

        arguments = arguments or {}

        try:
            async with self._open_session() as session:
                available = await session.list_tools()
                tool = next(
                    (item for item in available.tools if item.name == tool_name),
                    None,
                )

                if tool is None:
                    return {
                        "success": False,
                        "message": (
                            f"La herramienta '{tool_name}' no está disponible "
                            "en Odoo MCP."
                        ),
                    }

                metadata = self.normalize_tool(tool)
                if not metadata["read_only_hint"] and not approved:
                    return {
                        "success": True,
                        "approval_required": True,
                        "message": (
                            "La herramienta puede modificar Odoo y requiere "
                            "aprobación explícita antes de ejecutarse."
                        ),
                        "data": {
                            "tool_name": tool_name,
                            "description": metadata["description"],
                            "arguments": arguments,
                        },
                    }

                result = await session.call_tool(tool_name, arguments)
                normalized = self._normalize_call_result(tool_name, result)
                normalized["message"] = (
                    "Herramienta MCP ejecutada correctamente."
                    if normalized["success"]
                    else "Odoo MCP informó un error al ejecutar la herramienta."
                )
                return normalized

        except Exception as error:
            return {
                "success": False,
                "message": (
                    f"No se pudo ejecutar la herramienta MCP: "
                    f"{type(error).__name__}: {error}"
                ),
            }
