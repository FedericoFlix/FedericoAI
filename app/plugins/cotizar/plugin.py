from app.core.plugin_base import PluginBase


class CotizarPlugin(PluginBase):
    name = "cotizar"
    version = "1.0.0"

    def initialize(self) -> None:
        print("Plugin Cotizar inicializado")

    def execute(self, context: dict) -> dict:
        return {"status": "ok", "message": "Cotización procesada"}

    def shutdown(self) -> None:
        print("Plugin Cotizar detenido")
