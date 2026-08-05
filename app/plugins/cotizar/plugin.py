from app.core.plugin_base import PluginBase
from app.domain.plugin_result import PluginResult


class CotizarPlugin(PluginBase):
    name = "cotizar"

    version = "1.0.0"

    def execute(self, task):
        cliente = task.payload.get("cliente")

        producto = task.payload.get("producto")

        cantidad = task.payload.get("cantidad")

        return PluginResult(
            success=True,
            message=f"Cotización creada para {cliente}",
            data={
                "producto": producto,
                "cantidad": cantidad,
            },
        )
