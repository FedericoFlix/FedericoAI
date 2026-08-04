from app.core.config import Config
from app.core.logger import Logger
from app.core.plugin_manager import PluginManager


class Application:
    def __init__(self):
        self.config = Config().get()
        self.logger = Logger().get()
        self.plugin_manager = PluginManager()

    def start(self):
        print()
        print("=" * 45)
        print(
            f"{self.config['application']['name']} "
            f"{self.config['application']['version']}"
        )
        print("=" * 45)

        self.logger.info("Inicializando aplicación")

        print("✓ Configuración cargada")
        print("✓ Logger iniciado")

        self.plugin_manager.initialize()

        print(f"✓ Plugins registrados: {self.plugin_manager.count()}")

        print()
        print("Sistema listo.")
