from abc import ABC, abstractmethod


class PluginBase(ABC):
    """Clase base para todos los plugins."""

    name: str = ""
    version: str = "0.0.1"

    @abstractmethod
    def initialize(self) -> None:
        """Inicializa el plugin."""

    @abstractmethod
    def shutdown(self) -> None:
        """Libera recursos."""

    @abstractmethod
    def execute(self, task: dict) -> dict:
        """Ejecuta una tarea."""
