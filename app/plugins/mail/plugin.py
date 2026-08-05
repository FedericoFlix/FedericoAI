from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult


class MailPlugin(PluginBase):
    name = "mail"

    def execute(self, task):
        return PluginResult(
            success=True,
            message="Plugin Mail ejecutado",
        )
