import json
import os
import re
import time
import unicodedata
from uuid import uuid4

from dotenv import load_dotenv

from app.core.config import Config
from app.core.paths import PROJECT_ROOT
from app.domain.enums import TaskAction
from app.domain.task import Task
from app.services.ai.deepseek_client import DeepSeekClient
from app.services.ai.gemini_client import GeminiClient
from app.services.ai.ollama_client import OllamaClient
from app.services.intent.intent_service import IntentService
from app.services.odoo.odoo_mcp_client import OdooMCPClient
from app.services.purchasing.purchase_request_service import PurchaseRequestService
from app.services.whatsapp.document_store import GeneratedDocumentStore


class Agent:
    """Agente de FedericoAI.

    process() conserva el flujo determinístico existente.
    process_ai() incorpora selección de herramientas mediante proveedores
    compatibles, consulta herramientas MCP de Odoo y mantiene las escrituras
    detrás de una aprobación explícita del usuario.
    """

    def __init__(self, router):
        self.router = router
        self.intent_service = IntentService()
        self._ai_client = None
        self._ai_model = None
        self._pending_approvals = {}
        self._initial_context_loaded = False
        self._initial_context = None
        self._conversation_messages = []
        self._tool_catalog = None
        self.purchase_request_service = PurchaseRequestService()
        self._generated_documents = GeneratedDocumentStore()

    def reset_conversation(self):
        """Inicia una conversación nueva y descarta su estado en memoria."""
        self._conversation_messages.clear()
        self._pending_approvals.clear()
        self._initial_context_loaded = False
        self._initial_context = None
        self._tool_catalog = None
        self._generated_documents.clear()
        self._generated_documents = GeneratedDocumentStore()

    async def _get_tool_catalog(self, odoo_plugin):
        if self._tool_catalog is not None:
            return self._tool_catalog

        catalog = await odoo_plugin.mcp_client.list_tools()
        if not catalog.get("success"):
            raise RuntimeError(
                catalog.get("message", "No se pudieron descubrir las herramientas MCP.")
            )
        self._tool_catalog = catalog
        return catalog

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
        ai_config = Config().get().get("ai", {})
        provider = (
            os.getenv("AI_PROVIDER", ai_config.get("provider", "gemini"))
            .strip()
            .lower()
        )
        if provider == "ollama":
            ollama_config = ai_config.get("ollama", {})
            model = os.getenv(
                "OLLAMA_MODEL", ollama_config.get("model", "qwen2.5:7b")
            ).strip()
            base_url = os.getenv(
                "OLLAMA_BASE_URL",
                ollama_config.get("base_url", "http://localhost:11434"),
            ).strip()
            try:
                timeout = float(
                    os.getenv(
                        "OLLAMA_TIMEOUT",
                        ollama_config.get("timeout", 180),
                    )
                )
            except ValueError as error:
                raise RuntimeError(
                    "OLLAMA_TIMEOUT debe ser un número de segundos."
                ) from error
            try:
                context_length = int(
                    os.getenv(
                        "OLLAMA_CONTEXT_LENGTH",
                        ollama_config.get("context_length", 16384),
                    )
                )
            except (TypeError, ValueError) as error:
                raise RuntimeError(
                    "OLLAMA_CONTEXT_LENGTH debe ser un número entero de tokens."
                ) from error
            if not model or not base_url:
                raise RuntimeError(
                    "Configurá OLLAMA_MODEL y OLLAMA_BASE_URL en el archivo .env."
                )
            self._ai_client = OllamaClient(
                base_url=base_url,
                timeout=timeout,
                context_length=context_length,
            )
            self._ai_model = model
            return self._ai_client, self._ai_model

        if provider == "deepseek":
            deepseek_config = ai_config.get("deepseek", {})
            api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
            model = os.getenv(
                "DEEPSEEK_MODEL",
                deepseek_config.get("model", "deepseek-chat"),
            ).strip()
            base_url = os.getenv(
                "DEEPSEEK_BASE_URL",
                deepseek_config.get("base_url", "https://api.deepseek.com"),
            ).strip()
            try:
                timeout = float(
                    os.getenv(
                        "DEEPSEEK_TIMEOUT",
                        deepseek_config.get("timeout", 120),
                    )
                )
            except ValueError as error:
                raise RuntimeError(
                    "DEEPSEEK_TIMEOUT debe ser un número de segundos."
                ) from error
            if not api_key or not model or not base_url:
                raise RuntimeError(
                    "Para usar DeepSeek configurá DEEPSEEK_API_KEY y "
                    "DEEPSEEK_MODEL en el archivo .env."
                )
            self._ai_client = DeepSeekClient(
                api_key=api_key,
                base_url=base_url,
                timeout=timeout,
            )
            self._ai_model = model
            return self._ai_client, self._ai_model

        if provider != "gemini":
            raise RuntimeError("AI_PROVIDER debe ser 'ollama', 'deepseek' o 'gemini'.")

        gemini_config = ai_config.get("gemini", {})
        api_key = os.getenv("GEMINI_API_KEY", "")
        model = os.getenv("GEMINI_MODEL", gemini_config.get("model", "")).strip()
        if not api_key or not model:
            raise RuntimeError(
                "Para usar Gemini configurá GEMINI_API_KEY y GEMINI_MODEL; "
                "para usar DeepSeek configurá AI_PROVIDER=deepseek."
            )

        try:
            self._ai_client = GeminiClient(api_key=api_key)
        except ImportError as error:
            raise RuntimeError(
                "No está instalado el SDK google-genai. Ejecutá "
                "pip install -r requirements.txt."
            ) from error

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

    async def _build_ai_tools(self, odoo_plugin, catalog=None, read_only_only=False):
        if catalog is None:
            catalog = await odoo_plugin.mcp_client.list_tools()
        if not catalog.get("success"):
            raise RuntimeError(
                catalog.get("message", "No se pudieron descubrir las herramientas MCP.")
            )

        tools = []
        tool_map = {}
        used_names = set()

        for mcp_tool in catalog.get("tools", []):
            original_name = mcp_tool.get("name")
            if not original_name:
                continue
            if original_name == "ai_tool_mcp_retrieve_initial_context":
                continue
            if read_only_only and not mcp_tool.get("read_only_hint", False):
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
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "preparar_compra",
                    "description": (
                        "Prepara una solicitud de cotización o una orden de compra "
                        "a partir de una lista de productos y cantidades. No crea "
                        "registros ni modifica Odoo. Usala cuando el usuario envíe "
                        "una tabla o una selección de múltiples artículos."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "tipo": {
                                "type": "string",
                                "enum": ["solicitud_cotizacion", "orden_compra"],
                            },
                            "proveedor": {
                                "type": ["string", "null"],
                                "description": "Nombre o identificador del proveedor.",
                            },
                            "items": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "producto": {"type": "string"},
                                        "cantidad": {"type": "number"},
                                        "unidad": {"type": "string"},
                                        "detalle": {"type": "string"},
                                    },
                                    "required": ["producto", "cantidad"],
                                    "additionalProperties": False,
                                },
                            },
                            "notas": {"type": "string"},
                        },
                        "required": ["tipo", "items"],
                        "additionalProperties": False,
                    },
                },
            }
        )
        tool_map["preparar_compra"] = {
            "internal": "preparar_compra",
            "read_only_hint": True,
        }
        if self._generated_documents.document_ids():
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": "enviar_pdf_whatsapp",
                        "description": (
                            "Envía por WhatsApp un PDF generado en esta conversación. "
                            "Solo podés elegir una referencia PDF devuelta por Odoo, "
                            "y debés confirmar el teléfono del destinatario. La "
                            "herramienta siempre requiere aprobación explícita."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "referencia_pdf": {
                                    "type": "string",
                                    "enum": list(
                                        self._generated_documents.document_ids()
                                    ),
                                },
                                "destinatario": {"type": "string"},
                                "leyenda": {"type": "string"},
                            },
                            "required": ["referencia_pdf", "destinatario"],
                            "additionalProperties": False,
                        },
                    },
                }
            )
            tool_map["enviar_pdf_whatsapp"] = {
                "internal": "whatsapp",
                "read_only_hint": False,
            }
        return tools, tool_map

    async def _load_initial_context(self, odoo_plugin, catalog):
        """Recupera el contexto inicial de Odoo una sola vez por conversación."""
        if self._initial_context_loaded:
            return self._initial_context

        context_tool = next(
            (
                tool
                for tool in catalog.get("tools", [])
                if tool.get("name") == "ai_tool_mcp_retrieve_initial_context"
            ),
            None,
        )
        if context_tool is None:
            self._initial_context_loaded = True
            return None

        result = await odoo_plugin.mcp_client.call_tool(
            tool_name=context_tool["name"],
            arguments={},
            approved=False,
        )
        if not result.get("success") or result.get("approval_required"):
            raise RuntimeError(
                result.get(
                    "message", "No se pudo recuperar el contexto inicial de Odoo."
                )
            )

        self._initial_context = result
        self._initial_context_loaded = True
        return result

    @staticmethod
    def _contains_write(tool_calls, tool_map):
        return any(
            call.function.name != "cotizar_producto"
            and not tool_map.get(call.function.name, {}).get("read_only_hint", False)
            for call in tool_calls
        )

    @staticmethod
    def _parallel_write_error():
        return {
            "role": "assistant",
            "content": (
                "Odoo solicitó varias herramientas en un mismo paso, incluyendo "
                "una escritura. No ejecuté ninguna. Pedime que continúe con una "
                "operación de escritura por vez."
            ),
        }

    def _capture_pdf_result(self, result):
        if not result.get("success"):
            return result
        pdf = OdooMCPClient.extract_pdf(result)
        if not pdf.get("success") or not pdf.get("data"):
            return result

        try:
            document_id = self._generated_documents.save_pdf(
                pdf["data"], pdf.get("filename") or "documento.pdf"
            )
            document_path = self._generated_documents.get(document_id)
            result["pdf_document"] = {
                "referencia": document_id,
                "filename": document_path.name,
                "message": (
                    "PDF disponible en la sesión. Para enviarlo, confirmá el "
                    "teléfono del destinatario."
                ),
            }
            for item in result.get("content", []):
                item.pop("data", None)
                resource = item.get("resource")
                if isinstance(resource, dict):
                    resource.pop("blob", None)
            result["structured_content"] = self._remove_pdf_bytes(
                result.get("structured_content")
            )
        except ValueError as error:
            result["pdf_document_error"] = str(error)
        return result

    @classmethod
    def _remove_pdf_bytes(cls, value, inside_pdf=False):
        if isinstance(value, dict):
            mime_type = str(
                value.get("mimeType")
                or value.get("mime_type")
                or value.get("content_type")
                or ""
            ).lower()
            inside_pdf = inside_pdf or mime_type == "application/pdf"
            return {
                key: cls._remove_pdf_bytes(item, inside_pdf)
                for key, item in value.items()
                if key.lower() not in {"blob", "base64", "base64_data"}
                and not (inside_pdf and key.lower() == "data")
            }
        if isinstance(value, list):
            return [cls._remove_pdf_bytes(item, inside_pdf) for item in value]
        return value

    def _stage_approval(self, function_name, tool_info, tool_call):
        arguments = json.loads(tool_call.function.arguments or "{}")
        approval_id = str(uuid4())
        tool_name = tool_info.get("name", function_name)
        self._pending_approvals[approval_id] = {
            "tool_name": tool_name,
            "kind": tool_info.get("internal", "odoo"),
            "arguments": arguments,
            "tool_call_id": tool_call.id,
            "created_at": time.time(),
        }
        return {
            "status": "approval_required",
            "approval_id": approval_id,
            "tool_name": tool_name,
            "description": tool_info.get("description", ""),
            "arguments": arguments,
            "message": (
                "La operación requiere aprobación explícita antes de ejecutarse."
            ),
        }

    @staticmethod
    def _serialize_assistant_message(assistant_message):
        if hasattr(assistant_message, "model_dump"):
            return assistant_message.model_dump(exclude_none=True)

        message = {
            "role": "assistant",
            "content": getattr(assistant_message, "content", None),
        }
        tool_calls = getattr(assistant_message, "tool_calls", None)
        if tool_calls:
            message["tool_calls"] = tool_calls
        return message

    @staticmethod
    def _build_system_message(initial_context):
        context_suffix = ""
        if initial_context is not None:
            context_data = (
                initial_context.get("structured_content")
                or initial_context.get("content")
                or initial_context
            )
            context_text = json.dumps(context_data, ensure_ascii=False, default=str)
            max_context_chars = 12000
            if len(context_text) > max_context_chars:
                context_text = (
                    context_text[:max_context_chars]
                    + "\n[Contexto inicial truncado por tamaño]"
                )
            context_suffix = (
                "\n\nContexto inicial de usuario, zona horaria y compañías "
                "recuperado de Odoo:\n"
                f"{context_text}"
            )

        return {
            "role": "system",
            "content": (
                "Sos FedericoAI, un asistente operativo para Odoo 20 de FLIX. "
                "Respondé en español. Usá las herramientas disponibles para "
                "consultar o ejecutar tareas; no inventes datos ni afirmes "
                "que una operación se realizó sin recibir su resultado. "
                "Para consultas de lectura en Odoo, identificá el modelo y los "
                "campos con las herramientas de metadatos cuando sea necesario; "
                "después usá ai_tool_search para obtener registros o "
                "ai_tool_read_group para agregaciones. No inventes campos. "
                "Para costos y solicitudes de proveedores, preferí "
                "cotizar_producto porque aplica las reglas de negocio propias. "
                "No envíes solicitudes a proveedores por fuera del flujo "
                "autorizado. Las operaciones que modifican Odoo serán frenadas "
                "por FedericoAI hasta que el usuario las apruebe expresamente. "
                "Cuando prepares una solicitud de cotización o una orden de compra, "
                "resolvé el proveedor y los productos mediante herramientas de "
                "consulta antes de crear registros. Nunca inventes IDs, precios, "
                "proveedores ni resultados. Si falta un dato obligatorio, preguntalo. "
                "Para crear el documento final usá la herramienta MCP de creación "
                "correspondiente. FedericoAI solicitará APROBAR antes de ejecutar "
                "esa escritura."
            )
            + context_suffix,
        }

    @staticmethod
    def _requires_write_tools(message):
        normalized = unicodedata.normalize("NFKD", message.casefold())
        normalized = "".join(
            character
            for character in normalized
            if not unicodedata.combining(character)
        )
        if re.search(
            r"\b(crea\w*|crear|registra\w*|actualiza\w*|modifica\w*|"
            r"cambia\w*|elimina\w*|borra\w*|anula\w*|confirma\w*|"
            r"envia\w*|manda\w*|aprueba\w*|genera\w*|hacer)\b",
            normalized,
        ):
            return True
        if re.search(
            r"\b(muestra\w*|mostra\w*|indica\w*|dame|pasame|busca\w*|"
            r"lista\w*|consulta\w*|decime|ver|saber|cual|que|cuanto|saldo|"
            r"ultima|ultimo|ultimos|ultimas)\b",
            normalized,
        ):
            return False
        return True

    async def process_ai(self, message: str) -> dict:
        """Resuelve una instrucción en lenguaje natural usando herramientas."""
        if not message or not message.strip():
            return {"status": "error", "message": "El mensaje está vacío."}

        try:
            client, model = self._get_ai_client()
            odoo_plugin = self._get_odoo_plugin()
            catalog = await self._get_tool_catalog(odoo_plugin)
            read_only_only = isinstance(client, OllamaClient) and not (
                self._requires_write_tools(message)
            )
            tools, tool_map = await self._build_ai_tools(
                odoo_plugin,
                catalog,
                read_only_only=read_only_only,
            )
            initial_context = await self._load_initial_context(odoo_plugin, catalog)

            if not self._conversation_messages:
                self._conversation_messages.append(
                    self._build_system_message(initial_context)
                )
            self._conversation_messages.append(
                {"role": "user", "content": message.strip()}
            )

            for _ in range(8):
                completion = await client.generate(
                    model=model,
                    messages=self._conversation_messages,
                    tools=tools,
                    tool_choice="auto",
                    max_completion_tokens=2048,
                )
                assistant_message = completion.choices[0].message
                tool_calls = assistant_message.tool_calls or []

                if not tool_calls:
                    self._conversation_messages.append(
                        self._serialize_assistant_message(assistant_message)
                    )
                    return {
                        "status": "completed",
                        "message": assistant_message.content
                        or "La consulta finalizó sin texto de respuesta.",
                    }

                if len(tool_calls) > 1 and self._contains_write(tool_calls, tool_map):
                    self._conversation_messages.append(self._parallel_write_error())
                    return {
                        "status": "error",
                        "message": self._parallel_write_error()["content"],
                    }

                # Primero se comprueba todo el lote. Si hay una escritura, no se ejecuta
                # ninguna herramienta de ese lote hasta obtener aprobación del usuario.
                for tool_call in tool_calls:
                    function_name = tool_call.function.name
                    tool_info = tool_map.get(function_name)
                    if tool_info is None:
                        return {
                            "status": "error",
                            "message": (
                                "El modelo solicitó una herramienta no registrada: "
                                f"{function_name}"
                            ),
                        }

                    if function_name != "cotizar_producto" and not tool_info.get(
                        "read_only_hint", False
                    ):
                        self._conversation_messages.append(
                            self._serialize_assistant_message(assistant_message)
                        )
                        return self._stage_approval(function_name, tool_info, tool_call)

                self._conversation_messages.append(
                    self._serialize_assistant_message(assistant_message)
                )

                for tool_call in tool_calls:
                    function_name = tool_call.function.name
                    arguments = json.loads(tool_call.function.arguments or "{}")
                    tool_info = tool_map[function_name]

                    if function_name == "cotizar_producto":
                        if (
                            not arguments.get("producto")
                            or arguments.get("cantidad") is None
                        ):
                            result = {
                                "success": False,
                                "message": (
                                    "Se requiere producto y cantidad para cotizar."
                                ),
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
                    elif function_name == "preparar_compra":
                        result = self.purchase_request_service.prepare(
                            purchase_type=arguments.get("tipo", "solicitud_cotizacion"),
                            supplier=arguments.get("proveedor"),
                            items=arguments.get("items", []),
                            notes=arguments.get("notas"),
                        )
                    else:
                        result = await odoo_plugin.mcp_client.call_tool(
                            tool_name=tool_info["name"],
                            arguments=arguments,
                            approved=False,
                        )

                        result = self._capture_pdf_result(result)
                        if result.get("pdf_document"):
                            tools, tool_map = await self._build_ai_tools(
                                odoo_plugin,
                                catalog,
                                read_only_only=read_only_only,
                            )

                    self._conversation_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": json.dumps(
                                result, ensure_ascii=False, default=str
                            ),
                        }
                    )

            return {
                "status": "error",
                "message": (
                    "Se alcanzó el límite de pasos del agente. Reformulá la "
                    "solicitud de manera más específica."
                ),
            }

        except Exception as error:
            if type(error).__name__ in {"ResourceExhausted", "TooManyRequests"} or (
                getattr(error, "code", None) == 429
            ):
                return {
                    "status": "error",
                    "message": (
                        "El proveedor de IA rechazó la solicitud por límite de uso. "
                        "Esperá a que se renueve la cuota, revisá sus límites o "
                        "conectá un proveedor disponible."
                    ),
                }
            return {
                "status": "error",
                "message": (
                    "No se pudo procesar la solicitud con IA: "
                    f"{type(error).__name__}: {error}"
                ),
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
                "message": (
                    "La solicitud de aprobación venció. Volvé a generar la "
                    "operación."
                ),
            }

        try:
            if pending.get("kind") == "whatsapp":
                arguments = pending["arguments"]
                document_path = self._generated_documents.get(
                    arguments.get("referencia_pdf", "")
                )
                if document_path is None:
                    return {
                        "status": "error",
                        "message": "El PDF ya no está disponible en esta sesión.",
                    }
                whatsapp_plugin = self.router.plugin_manager.get("whatsapp")
                if whatsapp_plugin is None:
                    raise RuntimeError("El plugin WhatsApp no está inicializado.")
                plugin_result = whatsapp_plugin.execute(
                    Task(
                        action=TaskAction.WHATSAPP,
                        payload={
                            "operation": "send_pdf",
                            "recipient": arguments["destinatario"],
                            "file_path": str(document_path),
                            "caption": arguments.get("leyenda", ""),
                            "approved": True,
                        },
                    )
                )
                result = {
                    "success": plugin_result.success,
                    "message": plugin_result.message,
                    "data": plugin_result.data,
                }
            else:
                odoo_plugin = self._get_odoo_plugin()
                result = await odoo_plugin.mcp_client.call_tool(
                    tool_name=pending["tool_name"],
                    arguments=pending["arguments"],
                    approved=True,
                )
                result = self._capture_pdf_result(result)
            self._conversation_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": pending["tool_call_id"],
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                }
            )

            client, model = self._get_ai_client()
            odoo_plugin = self._get_odoo_plugin()
            catalog = await self._get_tool_catalog(odoo_plugin)
            tools, tool_map = await self._build_ai_tools(odoo_plugin, catalog)
            completion = await client.generate(
                model=model,
                messages=self._conversation_messages,
                tools=tools,
                tool_choice="auto",
                max_completion_tokens=2048,
            )
            assistant_message = completion.choices[0].message
            if assistant_message.tool_calls:
                if len(assistant_message.tool_calls) > 1 and self._contains_write(
                    assistant_message.tool_calls, tool_map
                ):
                    self._conversation_messages.append(self._parallel_write_error())
                    return {
                        "status": "error",
                        "message": self._parallel_write_error()["content"],
                        "data": result,
                    }
                function_call = assistant_message.tool_calls[0]
                function_name = function_call.function.name
                tool_info = tool_map.get(function_name)
                if tool_info is None:
                    return {
                        "status": "error",
                        "message": (
                            "El modelo solicitó una herramienta no registrada: "
                            f"{function_name}"
                        ),
                        "data": result,
                    }
                if tool_info.get("read_only_hint", False):
                    return {
                        "status": "error",
                        "message": (
                            "La operación se ejecutó, pero quedó pendiente una "
                            "consulta adicional. Volvé a pedir el resumen."
                        ),
                        "data": result,
                    }
                self._conversation_messages.append(
                    self._serialize_assistant_message(assistant_message)
                )
                return self._stage_approval(function_name, tool_info, function_call)

            self._conversation_messages.append(
                self._serialize_assistant_message(assistant_message)
            )
            return {
                "status": "completed" if result.get("success") else "error",
                "message": assistant_message.content
                or result.get("message", "Operación procesada."),
                "data": result,
            }
        except Exception as error:
            return {
                "status": "error",
                "message": (
                    "No se pudo ejecutar la operación aprobada: "
                    f"{type(error).__name__}: {error}"
                ),
            }
