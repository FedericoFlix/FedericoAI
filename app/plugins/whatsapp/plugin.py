from app.core.plugin_base import PluginBase


class WhatsAppPlugin(PluginBase):
    name = "whatsapp"
    version = "1.0.0"

    def initialize(self) -> None:
        pass

    def execute(self, task):
        return {}

    def shutdown(self) -> None:
        pass
