from app.core.plugin_base import PluginBase


class MailPlugin(PluginBase):
    name = "mail"
    version = "1.0.0"

    def initialize(self) -> None:
        pass

    def execute(self, task):
        return {}

    def shutdown(self) -> None:
        pass
