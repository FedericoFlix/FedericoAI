import asyncio

from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult
from app.services.odoo.odoo_mcp_client import OdooMCPClient
from app.services.odoo.odoo_service import OdooService


class OdooPlugin(PluginBase):
    name = "odoo"
    version = "0.9.0"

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
