from app.core.config import Config
from app.core.logger import Logger
from app.core.plugin_manager import PluginManager
from app.core.router import Router


class Application:
    def __init__(self):
        self.config = None
        self.logger = None
        self.plugin_manager = None
        self.router = None

    def start(self):
        self.logger = Logger().get()
        self.logger.info("Inicializando aplicación")

        self.config = Config().get()
        print("✓ Configuración cargada")

        self.logger = Logger().get()
        print("✓ Logger iniciado")

        self.plugin_manager = PluginManager()
        self.plugin_manager.initialize()

        print(f"✓ Plugins registrados: {self.plugin_manager.count()}")

        self.router = Router(self.plugin_manager)
        print("✓ Router iniciado")

        print("\nSistema listo.")
