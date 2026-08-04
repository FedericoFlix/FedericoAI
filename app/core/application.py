from app.core.config import Config
from app.core.logger import Logger


class Application:

    def __init__(self):

        self.config = Config().get()

        self.logger = Logger().get()

    def start(self):

        print()

        print("=" * 40)

        print(self.config["application"]["name"])

        print(f'Versión {self.config["application"]["version"]}')

        print("=" * 40)

        print()

        self.logger.info("Aplicación iniciada.")

        print("Configuración cargada.")

        print("Logger iniciado.")

        print()

        print("Sistema listo.")