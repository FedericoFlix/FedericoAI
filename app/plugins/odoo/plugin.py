from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult
from app.services.odoo.odoo_service import OdooService


class OdooPlugin(PluginBase):
    name = "odoo"

    def __init__(self):
        self.service = OdooService()

    def execute(self, task):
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
