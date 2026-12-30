from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult
from app.services.whatsapp.whatsapp_service import WhatsAppService


class WhatsAppPlugin(PluginBase):
    name = "whatsapp"

    def __init__(self):
        self.service = WhatsAppService()

    def execute(self, task):
        payload = task.payload or {}
        operation = payload.get("operation", "send_pdf")
        if operation != "send_pdf":
            return PluginResult(
                success=False,
                message=f"Operación WhatsApp desconocida: {operation}",
            )

        result = self.service.send_pdf(
            recipient=payload.get("recipient", ""),
            file_path=payload.get("file_path", ""),
            caption=payload.get("caption", ""),
            approved=payload.get("approved") is True,
        )
        return PluginResult(
            success=bool(result.get("success")),
            message=result.get("message", "Operación WhatsApp finalizada."),
            data=result.get("data") or result,
        )
