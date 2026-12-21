from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult
from app.services.quotation.quotation_service import QuotationService


class CotizarPlugin(PluginBase):
    name = "cotizar"

    def __init__(self):
        self.service = QuotationService()

    def execute(self, task):
        data = task.payload

        result = self.service.create(
            data["producto"],
            data["cantidad"],
        )

        if not result["success"]:
            return PluginResult(
                success=False,
                message=result["message"],
                data=result.get("quotation_request"),
            )

        return PluginResult(
            success=True,
            message="Cotización creada",
            data=result["quotation"],
        )