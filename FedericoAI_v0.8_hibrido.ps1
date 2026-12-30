[CmdletBinding()]
param(
    [switch]$SkipBaseCheck
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

throw 'Este actualizador v0.8 está archivado y ya no debe ejecutarse. Contiene el agente anterior con OpenAI y podría sobrescribir la versión Gemini. Usá el código actual de FedericoAI.'

$ExpectedCommit = 'c74f5687530df50db34db67c4133d37fa2fba8f2'
$Timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$BackupRoot = Join-Path $env:TEMP "FedericoAI_v0.8_backup_$Timestamp"

function Find-ProjectRoot {
    $candidates = @(
        $PSScriptRoot,
        (Get-Location).Path,
        'C:\federicoai',
        'C:\FedericoAI'
    ) | Where-Object { $_ } | Select-Object -Unique

    foreach ($candidate in $candidates) {
        $marker = Join-Path $candidate 'app\core\plugin_manager.py'
        if (Test-Path $marker) {
            return (Resolve-Path $candidate).Path
        }
    }

    throw 'No encuentro la carpeta del proyecto. Copiá este archivo en C:\federicoai o ejecutalo desde esa carpeta.'
}

function Write-Utf8NoBom {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Content
    )

    $fullPath = Join-Path $script:ProjectRoot $Path
    $parent = Split-Path -Parent $fullPath
    if (!(Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }

    $encoding = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($fullPath, $Content, $encoding)
}

function Restore-Backup {
    Write-Host 'Restaurando los archivos originales...' -ForegroundColor Yellow

    foreach ($relativePath in $script:OriginalFiles.Keys) {
        $destination = Join-Path $script:ProjectRoot $relativePath
        if ($script:OriginalFiles[$relativePath]) {
            $source = Join-Path $script:BackupRoot $relativePath
            $parent = Split-Path -Parent $destination
            if (!(Test-Path $parent)) {
                New-Item -ItemType Directory -Path $parent -Force | Out-Null
            }
            Copy-Item -LiteralPath $source -Destination $destination -Force
        }
        elseif (Test-Path $destination) {
            Remove-Item -LiteralPath $destination -Force
        }
    }
}

try {
    $ProjectRoot = Find-ProjectRoot
    Set-Location $ProjectRoot
    Write-Host "Proyecto: $ProjectRoot" -ForegroundColor Cyan

    $requiredFiles = @(
        'app\core\agent.py',
        'app\plugins\odoo\plugin.py',
        'app\plugins\odoo\plugin.yaml',
        'app\services\odoo\odoo_service.py',
        'requirements.txt',
        'config.yaml'
    )

    foreach ($file in $requiredFiles) {
        if (!(Test-Path (Join-Path $ProjectRoot $file))) {
            throw "Falta el archivo requerido: $file"
        }
    }

    if (!(Test-Path (Join-Path $ProjectRoot '.git'))) {
        throw 'La carpeta no parece ser un repositorio Git.'
    }

    if (!$SkipBaseCheck) {
        $branch = (& git branch --show-current).Trim()
        if ($LASTEXITCODE -ne 0) { throw 'No pude consultar la rama Git.' }
        if ($branch -ne 'master') {
            throw "La rama actual es '$branch'. Este actualizador fue preparado para master. No se modificó ningún archivo."
        }

        $head = (& git rev-parse HEAD).Trim()
        if ($LASTEXITCODE -ne 0) { throw 'No pude consultar el commit actual.' }
        if ($head -ne $ExpectedCommit) {
            throw "El commit local ($head) no coincide con la base validada ($ExpectedCommit). Actualizá/revisá el proyecto antes de aplicar el parche. Para omitir esta protección existe -SkipBaseCheck."
        }

        $gitStatus = @(& git status --porcelain)
        if ($LASTEXITCODE -ne 0) { throw 'No pude consultar el estado de Git.' }

        # El propio actualizador puede estar descargado en la raíz del proyecto.
        # Ignoramos solamente ese archivo cuando Git lo informa como no seguido.
        $updaterName = [System.IO.Path]::GetFileName($PSCommandPath)
        $remainingChanges = @($gitStatus | Where-Object {
            $line = [string]$_
            if ($line.Length -lt 4) { return $true }
            $status = $line.Substring(0, 2)
            $path = $line.Substring(3).Trim().Trim('"')
            -not ($status -eq '??' -and $path -eq $updaterName)
        })

        if ($remainingChanges.Count -gt 0) {
            $details = $remainingChanges -join [Environment]::NewLine
            throw "Hay otros cambios locales sin commit:`n$details`nNo se modificó ningún archivo."
        }
    }
    else {
        Write-Warning 'Se omitió la comprobación de commit/rama. Revisá que el proyecto corresponda a la arquitectura esperada.'
    }

    # Copia de seguridad de cada archivo que el actualizador va a crear o reemplazar.
    $OriginalFiles = [ordered]@{}
    $targetPaths = @(
        'app\services\odoo\odoo_mcp_client.py',
        'app\plugins\odoo\plugin.py',
        'app\plugins\odoo\plugin.yaml',
        'app\core\agent.py',
        'agent_console.py',
        'requirements.txt',
        'config.yaml',
        'README.md',
        '.env.example',
        'tests\test_odoo_mcp.py'
    )

    foreach ($relativePath in $targetPaths) {
        $existingPath = Join-Path $ProjectRoot $relativePath
        $exists = Test-Path $existingPath
        $OriginalFiles[$relativePath] = $exists
        if ($exists) {
            $backupPath = Join-Path $BackupRoot $relativePath
            $backupParent = Split-Path -Parent $backupPath
            New-Item -ItemType Directory -Path $backupParent -Force | Out-Null
            Copy-Item -LiteralPath $existingPath -Destination $backupPath -Force
        }
    }

    # 1. Cliente MCP nativo de Odoo. Se mantiene JSON-2 en OdooService para el cotizador.
    $content = @'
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

        read_only = annotations.get(
            "readOnlyHint",
            annotations.get("read_only_hint", False),
        ) is True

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
            sse_read_timeout=timedelta(
                seconds=self.sse_read_timeout_seconds
            ),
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
            content_items.append(
                {
                    "type": getattr(item, "type", "unknown"),
                    "text": getattr(item, "text", None),
                    "data": getattr(item, "data", None),
                    "mime_type": getattr(item, "mimeType", None),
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

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict | None = None,
        approved: bool = False,
    ) -> dict:
        if not tool_name:
            return {"success": False, "message": "Falta el nombre de la herramienta MCP."}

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
                        "message": f"La herramienta '{tool_name}' no está disponible en Odoo MCP.",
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
'@
    Write-Utf8NoBom 'app\services\odoo\odoo_mcp_client.py' $content

    # 2. Plugin Odoo híbrido: MCP para herramientas generales; JSON-2 para la consulta especializada actual.
    $content = @'
import asyncio

from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult
from app.services.odoo.odoo_mcp_client import OdooMCPClient
from app.services.odoo.odoo_service import OdooService


class OdooPlugin(PluginBase):
    name = "odoo"
    version = "0.8.0"

    def __init__(self):
        # JSON-2 se conserva para procesos determinísticos del cotizador.
        self.service = OdooService()
        # MCP se incorpora para descubrir e invocar herramientas de Odoo.
        self.mcp_client = OdooMCPClient()

    @staticmethod
    def _run_async(factory):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(factory())
        raise RuntimeError(
            "OdooPlugin.execute() no puede ejecutarse dentro de un event loop. "
            "Usá execute_async() desde código asíncrono."
        )

    def execute(self, task):
        operation = (task.payload or {}).get("operation", "pending_purchase_orders")
        if operation in {"mcp_list_tools", "mcp_call_tool"}:
            return self._run_async(lambda: self.execute_async(task))
        return self._execute_json2(operation)

    async def execute_async(self, task):
        operation = (task.payload or {}).get("operation", "pending_purchase_orders")

        if operation == "mcp_list_tools":
            result = await self.mcp_client.list_tools()
            return self._to_plugin_result(result)

        if operation == "mcp_call_tool":
            payload = task.payload or {}
            result = await self.mcp_client.call_tool(
                tool_name=payload.get("tool_name", ""),
                arguments=payload.get("arguments") or {},
                approved=payload.get("approved") is True,
            )
            return self._to_plugin_result(result)

        return self._execute_json2(operation)

    @staticmethod
    def _to_plugin_result(result):
        return PluginResult(
            success=bool(result.get("success")),
            message=result.get("message", "Operación Odoo finalizada."),
            data=result.get("data") or result.get("tools") or result,
        )

    def _execute_json2(self, operation):
        if operation != "pending_purchase_orders":
            return PluginResult(
                success=False,
                message=f"Operación Odoo desconocida: {operation}",
            )

        result = self.service.search_read(
            "purchase.order",
            [
                ["state", "=", "purchase"],
                "|",
                ["receipt_status", "=", "pending"],
                ["receipt_status", "=", "partial"],
            ],
            [
                "id",
                "name",
                "partner_id",
                "date_order",
                "amount_total",
                "receipt_status",
            ],
            100,
        )

        if not result["success"]:
            return PluginResult(
                success=False,
                message=result["message"],
            )

        orders = result["data"]
        return PluginResult(
            success=True,
            message=f"Se encontraron {len(orders)} órdenes con recepción pendiente.",
            data={"ordenes": orders},
        )
'@
    Write-Utf8NoBom 'app\plugins\odoo\plugin.py' $content

    $content = @'
name: odoo
version: 0.8.0
author: Federico
description: Integración híbrida con Odoo 20 mediante MCP y JSON-2
enabled: true
'@
    Write-Utf8NoBom 'app\plugins\odoo\plugin.yaml' $content

    # 3. Agente IA: OpenAI tool-calling + herramientas dinámicas de Odoo MCP + cotizador JSON-2.
    $content = @'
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
'@
    Write-Utf8NoBom 'app\core\agent.py' $content

    # 4. Consola interactiva para probar instrucciones naturales y aprobar escrituras.
    $content = @'
import asyncio
import json

from app.core.agent import Agent
from app.core.plugin_manager import PluginManager
from app.core.router import Router


def print_result(result):
    print("\nFedericoAI:")
    print(result.get("message", ""))
    if result.get("data") is not None:
        print(json.dumps(result["data"], ensure_ascii=False, indent=2, default=str))


async def main():
    manager = PluginManager()
    manager.initialize()
    agent = Agent(Router(manager))

    print("\nFedericoAI v0.8 — Agente Odoo MCP + JSON-2")
    print("Escribí 'salir' para terminar.\n")

    while True:
        try:
            message = input("Vos: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCerrando FedericoAI.")
            break

        if message.lower() in {"salir", "exit", "quit"}:
            break
        if not message:
            continue

        result = await agent.process_ai(message)

        if result.get("status") == "approval_required":
            print("\nOPERACIÓN PENDIENTE DE APROBACIÓN")
            print(f"Herramienta: {result.get('tool_name')}")
            print(f"Descripción: {result.get('description')}")
            print(json.dumps(result.get("arguments", {}), ensure_ascii=False, indent=2))
            confirmation = input("Para ejecutar exactamente esta operación escribí APROBAR: ").strip()

            if confirmation == "APROBAR":
                result = await agent.approve_pending(result["approval_id"])
            else:
                result = {
                    "status": "cancelled",
                    "message": "Operación cancelada. No se modificó Odoo.",
                }

        print_result(result)
        print()


if __name__ == "__main__":
    asyncio.run(main())
'@
    Write-Utf8NoBom 'agent_console.py' $content

    # 5. Dependencias: SDK MCP 1.x fijado para la API Streamable HTTP utilizada en este código.
    $content = @'
# ==========================
# Aplicación
# ==========================
openai
python-dotenv
pyyaml
loguru
requests
pandas
openpyxl
reportlab
beautifulsoup4
mcp>=1.26.0,<2.0.0

# ==========================
# Calidad
# ==========================
black
ruff
pytest
pre-commit
'@
    Write-Utf8NoBom 'requirements.txt' $content

    # 6. Versión general de la aplicación.
    $content = @'
application:

  name: FedericoAI

  version: 0.8.0

  language: es

logging:

  level: INFO

  folder: logs

database:

  engine: sqlite

  file: data/database/federico.db

plugins:

  folder: app/plugins
'@
    Write-Utf8NoBom 'config.yaml' $content

    # 7. Variables nuevas documentadas. No se toca el .env real del usuario.
    $content = @'
# Odoo JSON-2 (se conserva para el cotizador especializado)
ODOO_URL=https://tu-instancia.odoo.com
ODOO_API_KEY=PEGAR_API_KEY_JSON2_EXISTENTE

# Odoo MCP nativo: usar una API Key independiente con ámbito MCP
ODOO_MCP_URL=https://tu-instancia.odoo.com/mcp
ODOO_MCP_API_KEY=PEGAR_API_KEY_CON_AMBITO_MCP
ODOO_MCP_TIMEOUT=30
ODOO_MCP_SSE_READ_TIMEOUT=300

# Agente de lenguaje natural
OPENAI_API_KEY=PEGAR_API_KEY_OPENAI
OPENAI_MODEL=CONFIGURAR_MODELO_DISPONIBLE
'@
    Write-Utf8NoBom '.env.example' $content

    # 8. Pruebas nuevas, sin llamadas reales a Odoo ni a OpenAI.
    $content = @'
from types import SimpleNamespace

import asyncio

from app.core.agent import Agent
from app.core.router import Router
from app.domain.task import Task
from app.plugins.odoo.plugin import OdooPlugin
from app.services.odoo.odoo_mcp_client import OdooMCPClient


class FakeMCPClient:
    def __init__(self):
        self.calls = []

    async def list_tools(self):
        return {
            "success": True,
            "tools": [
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
                    "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}},
                    "read_only_hint": False,
                    "annotations": {"readOnlyHint": False},
                },
            ],
        }

    async def call_tool(self, tool_name, arguments=None, approved=False):
        self.calls.append((tool_name, arguments or {}, approved))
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


class FakeCompletions:
    def __init__(self, tool_name, arguments):
        self.tool_name = tool_name
        self.arguments = arguments

    async def create(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=FakeMessage(self.tool_name, self.arguments)
                )
            ]
        )


class FakeOpenAI:
    def __init__(self, tool_name, arguments):
        self.chat = SimpleNamespace(
            completions=FakeCompletions(tool_name, arguments)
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
    agent._get_ai_client = lambda: (
        FakeOpenAI("odoo_create_records", '{"name": "Proveedor de prueba"}'),
        "test-model",
    )

    result = asyncio.run(agent.process_ai("Creá un contacto de prueba"))

    assert result["status"] == "approval_required"
    assert result["tool_name"] == "create_records"
    assert fake_mcp.calls == []

    approved = asyncio.run(agent.approve_pending(result["approval_id"]))

    assert approved["status"] == "completed"
    assert fake_mcp.calls == [
        ("create_records", {"name": "Proveedor de prueba"}, True)
    ]
'@
    Write-Utf8NoBom 'tests\test_odoo_mcp.py' $content

    # 9. Documentación operativa y límites de esta primera fase híbrida.
    $content = @'
# FedericoAI

Asistente IA modular con arquitectura de plugins.

## v0.8.0 — Base híbrida Odoo MCP + JSON-2

Se incorpora el cliente del servidor MCP nativo de Odoo 20 y se conserva la integración JSON-2 existente.

- **MCP:** descubrimiento dinámico e invocación de herramientas expuestas por Odoo.
- **JSON-2:** se mantiene como conexión especializada del cotizador y para las reglas de negocio determinísticas.
- **Agente IA:** `Agent.process_ai()` utiliza OpenAI tool-calling para interpretar instrucciones en lenguaje natural.
- **Aprobaciones:** las herramientas MCP sin `readOnlyHint=true` quedan bloqueadas hasta una aprobación explícita. Las aprobaciones pendientes vencen a los 10 minutos.
- **Compatibilidad:** `Agent.process()` y los plugins `cotizar`, `mail` y `whatsapp` se conservan.

## Configuración

1. Conservá tu archivo `.env` actual. El actualizador no lo reemplaza.
2. Agregá estas variables a `.env`:

```dotenv
ODOO_MCP_URL=https://tu-instancia.odoo.com/mcp
ODOO_MCP_API_KEY=API_KEY_CON_AMBITO_MCP
ODOO_MCP_TIMEOUT=30
ODOO_MCP_SSE_READ_TIMEOUT=300
OPENAI_API_KEY=API_KEY_OPENAI
OPENAI_MODEL=MODELO_DISPONIBLE
```

La API Key MCP debe crearse en Odoo con el ámbito **MCP**. No reutilices automáticamente la API Key JSON-2: ambas conexiones mantienen credenciales separadas. El endpoint MCP es la URL de la base de datos seguida de `/mcp`.

En Odoo, habilitá en Ajustes → Técnico → Acciones de servidor las herramientas que querés exponer mediante MCP. Por defecto Odoo expone herramientas de consulta; las herramientas de escritura deben habilitarse expresamente.

La marca `Readonly Tool` de Odoo se publica como `readOnlyHint`. FedericoAI la utiliza para decidir si puede ejecutar una herramienta sin pedir aprobación; verificá cuidadosamente esa marca en cada acción expuesta. Los permisos del usuario/API Key de Odoo siguen siendo la barrera de autorización del servidor.

## Ejecutar el agente conversacional

Desde PowerShell, en la raíz del proyecto y con el entorno virtual activo:

```powershell
.\.venv\Scripts\Activate.ps1
python agent_console.py
```

Ejemplos:

- `Mostrame las órdenes de compra pendientes de recepción.`
- `Buscá el proveedor que vende el producto ...`
- `Creá un contacto de prueba ...`
- `Necesito cotizar 15 caños PVC 110 mm.`

Cuando el modelo proponga una herramienta que pueda modificar Odoo, la consola muestra el nombre y los argumentos. La operación solo se ejecuta si escribís exactamente `APROBAR`.

## Arquitectura

```text
Usuario
  ↓ lenguaje natural
Agent (OpenAI tool-calling)
  ↓
Router / Plugins
  ├── cotizar → QuotationService → OdooService → JSON-2
  └── odoo → OdooMCPClient → Odoo /mcp (Streamable HTTP)
```

El cliente MCP de esta versión utiliza el SDK Python `mcp` 1.x; la dependencia queda acotada a `<2.0.0` para mantener la API Streamable HTTP usada por esta implementación.

## Validación

```powershell
python -m compileall app
python -m pytest -q
```

Las pruebas nuevas usan dobles de prueba y no ejecutan operaciones reales en Odoo. La validación de conectividad real requiere completar las credenciales MCP y OpenAI en `.env`.

## Alcance de esta entrega

Esta versión deja operativo el punto de partida del agente conversacional y la capa híbrida. Las herramientas visibles dependen de cuáles estén habilitadas en la instancia Odoo. El refinamiento de permisos por operación, auditoría de acciones y flujos de aprobación específicos por módulo se puede desarrollar sobre esta base sin sustituir los plugins existentes.
'@
    Write-Utf8NoBom 'README.md' $content

    # 10. Instalar solamente el SDK adicional. No actualizar indiscriminadamente todo el entorno.
    $venvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    if (Test-Path $venvPython) {
        $Python = $venvPython
    }
    else {
        $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
        if (!$pythonCommand) { throw 'No encuentro Python. Activá el entorno virtual o instalá Python.' }
        $Python = $pythonCommand.Source
    }

    Write-Host 'Instalando SDK MCP compatible...' -ForegroundColor Cyan
    & $Python -m pip install 'mcp>=1.26.0,<2.0.0' openai
    if ($LASTEXITCODE -ne 0) { throw 'Falló la instalación del SDK MCP.' }

    Write-Host 'Verificando compilación...' -ForegroundColor Cyan
    & $Python -m compileall -q app
    if ($LASTEXITCODE -ne 0) { throw 'Falló compileall.' }
    & $Python -m py_compile agent_console.py
    if ($LASTEXITCODE -ne 0) { throw 'Falló la compilación de agent_console.py.' }

    Write-Host 'Ejecutando pruebas...' -ForegroundColor Cyan
    & $Python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw 'Fallaron las pruebas de pytest.' }

    Write-Host 'Comprobando whitespace del diff...' -ForegroundColor Cyan
    & git diff --check
    if ($LASTEXITCODE -ne 0) { throw 'git diff --check detectó errores.' }

    Write-Host ''
    Write-Host 'ACTUALIZACIÓN COMPLETADA' -ForegroundColor Green
    Write-Host "Backup: $BackupRoot" -ForegroundColor Green
    Write-Host 'Archivos actualizados: cliente MCP, plugin Odoo, agente IA, consola, dependencias, configuración, README y pruebas.' -ForegroundColor Green
    Write-Host ''
    Write-Host 'Siguiente paso: configurar ODOO_MCP_API_KEY, OPENAI_API_KEY y OPENAI_MODEL en tu .env.' -ForegroundColor Yellow
    Write-Host 'No se creó ningún commit ni se hizo push a GitHub.' -ForegroundColor Yellow

}
catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    if ($OriginalFiles -and $BackupRoot -and (Test-Path $BackupRoot)) {
        try {
            Restore-Backup
            Write-Host 'Los archivos del proyecto quedaron restaurados. La instalación de paquetes que haya alcanzado a completarse no se revierte.' -ForegroundColor Yellow
        }
        catch {
            Write-Host "No se pudo completar la restauración automática: $($_.Exception.Message)" -ForegroundColor Red
            Write-Host "Revisá el backup: $BackupRoot" -ForegroundColor Yellow
        }
    }
    exit 1
}
