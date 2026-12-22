import json
import os
import re
import time
from uuid import uuid4

from dotenv import load_dotenv

from app.core.paths import PROJECT_ROOT
from app.domain.task import Task
from app.domain.enums import TaskAction
from app.services.intent.intent_service import IntentService


class Agent:
    """Agente de FedericoAI.

    process() conserva el flujo determinístico existente.
    process_ai() incorpora selección de herramientas mediante un modelo OpenAI,
    consulta herramientas MCP de Odoo y mantiene las escrituras detrás de una
    aprobación explícita del usuario.
    """

    def __init__(self, router):
        self.router = router
        self.intent_service = IntentService()
        self._ai_client = None
        self._ai_model = None
        self._pending_approvals = {}

    def process(self, message: str):
        intent = self.intent_service.analyze(message)

        if not intent["success"]:
            raise ValueError(intent["message"])

        task = Task(
            action=intent["action"],
            payload={
                "producto": intent["producto"],
                "cantidad": intent["cantidad"],
            },
        )

        return self.router.dispatch(task)

    def _get_ai_client(self):
        if self._ai_client is not None:
            return self._ai_client, self._ai_model

        load_dotenv(PROJECT_ROOT / ".env")
        api_key = os.getenv("OPENAI_API_KEY", "")
        model = os.getenv("OPENAI_MODEL", "")
        if not api_key or not model:
            raise RuntimeError(
                "Para usar el agente por IA configurá OPENAI_API_KEY y "
                "OPENAI_MODEL en el archivo .env."
            )

        try:
            from openai import AsyncOpenAI
        except ImportError as error:
            raise RuntimeError(
                "No está instalado el paquete openai. Ejecutá "
                "pip install -r requirements.txt."
            ) from error

        self._ai_client = AsyncOpenAI(api_key=api_key)
        self._ai_model = model
        return self._ai_client, self._ai_model

    def _get_odoo_plugin(self):
        manager = getattr(self.router, "plugin_manager", None)
        plugin = manager.get("odoo") if manager else None
        if plugin is None:
            raise RuntimeError("El plugin Odoo no está inicializado.")
        return plugin

    @staticmethod
    def _function_name(tool_name, used_names):
        base = "odoo_" + re.sub(r"[^a-zA-Z0-9_-]", "_", tool_name)
        base = base[:64]
        candidate = base
        counter = 2
        while candidate in used_names or candidate == "cotizar_producto":
            suffix = f"_{counter}"
            candidate = base[: 64 - len(suffix)] + suffix
            counter += 1
        return candidate

    async def _build_ai_tools(self, odoo_plugin):
        catalog = await odoo_plugin.mcp_client.list_tools()
        if not catalog.get("success"):
            raise RuntimeError(catalog.get("message", "No se pudieron descubrir las herramientas MCP."))

        tools = []
        tool_map = {}
        used_names = set()

        for mcp_tool in catalog.get("tools", []):
            original_name = mcp_tool.get("name")
            if not original_name:
                continue

            function_name = self._function_name(original_name, used_names)
            used_names.add(function_name)
            schema = mcp_tool.get("input_schema") or {
                "type": "object",
                "properties": {},
            }
            if not isinstance(schema, dict) or schema.get("type") != "object":
                schema = {"type": "object", "properties": {}}

            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": function_name,
                        "description": (
                            mcp_tool.get("description")
                            or mcp_tool.get("title")
                            or original_name
                        )[:1024],
                        "parameters": schema,
                    },
                }
            )
            tool_map[function_name] = mcp_tool

        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "cotizar_producto",
                    "description": (
                        "Consulta el cotizador especializado de FedericoAI. "
                        "Busca costos en Odoo mediante JSON-2 y aplica las reglas "
                        "de antigüedad de costos. Si corresponde, prepara solicitudes "
                        "individuales para proveedores; nunca las envía."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "producto": {
                                "type": "string",
                                "description": "Nombre o descripción del producto.",
                            },
                            "cantidad": {
                                "type": "number",
                                "description": "Cantidad solicitada.",
                            },
                        },
                        "required": ["producto", "cantidad"],
                        "additionalProperties": False,
                    },
                },
            }
        )
        tool_map["cotizar_producto"] = {"internal": "cotizar"}
        return tools, tool_map

    async def process_ai(self, message: str) -> dict:
        """Resuelve una instrucción en lenguaje natural usando herramientas."""
        if not message or not message.strip():
            return {"status": "error", "message": "El mensaje está vacío."}

        try:
            client, model = self._get_ai_client()
            odoo_plugin = self._get_odoo_plugin()
            tools, tool_map = await self._build_ai_tools(odoo_plugin)

            messages = [
                {
                    "role": "system",
                    "content": (
                        "Sos FedericoAI, un asistente operativo para Odoo 20 de FLIX. "
                        "Respondé en español. Usá las herramientas disponibles para "
                        "consultar o ejecutar tareas; no inventes datos ni afirmes que "
                        "una operación se realizó sin recibir su resultado. Para costos "
                        "y solicitudes de proveedores, preferí cotizar_producto porque "
                        "aplica las reglas de negocio propias. No envíes solicitudes a "
                        "proveedores por fuera del flujo autorizado. Las operaciones "
                        "que modifican Odoo serán frenadas por FedericoAI hasta que el "
                        "usuario las apruebe expresamente."
                    ),
                },
                {"role": "user", "content": message.strip()},
            ]

            for _ in range(8):
                completion = await client.chat.completions.create(
                    model=model,
                    messages=messages,
                    tools=tools,
                    tool_choice="auto",
                )
                assistant_message = completion.choices[0].message
                tool_calls = assistant_message.tool_calls or []

                if not tool_calls:
                    return {
                        "status": "completed",
                        "message": assistant_message.content or "La consulta finalizó sin texto de respuesta.",
                    }

                # Primero se comprueba todo el lote. Si hay una escritura, no se ejecuta
                # ninguna herramienta de ese lote hasta obtener aprobación del usuario.
                for tool_call in tool_calls:
                    function_name = tool_call.function.name
                    tool_info = tool_map.get(function_name)
                    if tool_info is None:
                        return {
                            "status": "error",
                            "message": f"El modelo solicitó una herramienta no registrada: {function_name}",
                        }

                    if function_name != "cotizar_producto" and not tool_info.get("read_only_hint", False):
                        arguments = json.loads(tool_call.function.arguments or "{}")
                        approval_id = str(uuid4())
                        self._pending_approvals[approval_id] = {
                            "tool_name": tool_info["name"],
                            "arguments": arguments,
                            "created_at": time.time(),
                        }
                        return {
                            "status": "approval_required",
                            "approval_id": approval_id,
                            "tool_name": tool_info["name"],
                            "description": tool_info.get("description", ""),
                            "arguments": arguments,
                            "message": "Odoo requiere autorización antes de ejecutar esta operación.",
                        }

                messages.append(assistant_message.model_dump(exclude_none=True))

                for tool_call in tool_calls:
                    function_name = tool_call.function.name
                    arguments = json.loads(tool_call.function.arguments or "{}")
                    tool_info = tool_map[function_name]

                    if function_name == "cotizar_producto":
                        if not arguments.get("producto") or arguments.get("cantidad") is None:
                            result = {
                                "success": False,
                                "message": "Se requiere producto y cantidad para cotizar.",
                            }
                        else:
                            task = Task(
                                action=TaskAction.COTIZAR,
                                payload={
                                    "producto": arguments["producto"],
                                    "cantidad": arguments["cantidad"],
                                },
                            )
                            plugin_result = self.router.dispatch(task)
                            result = {
                                "success": plugin_result.success,
                                "message": plugin_result.message,
                                "data": plugin_result.data,
                            }
                    else:
                        result = await odoo_plugin.mcp_client.call_tool(
                            tool_name=tool_info["name"],
                            arguments=arguments,
                            approved=False,
                        )

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": json.dumps(result, ensure_ascii=False, default=str),
                        }
                    )

            return {
                "status": "error",
                "message": "Se alcanzó el límite de pasos del agente. Reformulá la solicitud de manera más específica.",
            }

        except Exception as error:
            return {
                "status": "error",
                "message": f"No se pudo procesar la solicitud con IA: {type(error).__name__}: {error}",
            }

    async def approve_pending(self, approval_id: str) -> dict:
        """Ejecuta una operación pendiente solo después de aprobación del usuario."""
        pending = self._pending_approvals.pop(approval_id, None)
        if pending is None:
            return {
                "status": "error",
                "message": "La aprobación no existe, ya fue procesada o venció.",
            }

        if time.time() - pending["created_at"] > 600:
            return {
                "status": "expired",
                "message": "La solicitud de aprobación venció. Volvé a generar la operación.",
            }

        try:
            odoo_plugin = self._get_odoo_plugin()
            result = await odoo_plugin.mcp_client.call_tool(
                tool_name=pending["tool_name"],
                arguments=pending["arguments"],
                approved=True,
            )
            return {
                "status": "completed" if result.get("success") else "error",
                "message": result.get("message", "Operación procesada."),
                "data": result,
            }
        except Exception as error:
            return {
                "status": "error",
                "message": f"No se pudo ejecutar la operación aprobada: {type(error).__name__}: {error}",
            }