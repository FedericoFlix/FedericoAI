from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult


class WhatsAppPlugin(PluginBase):
    name = "whatsapp"

    def execute(self, task):
        return PluginResult(
            success=True,
            message="Plugin WhatsApp ejecutado",
        )
