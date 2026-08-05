from abc import ABC, abstractmethod

from app.domain.plugin_result import PluginResult
from app.domain.task import Task


class PluginBase(ABC):
    name = ""
    version = "1.0.0"

    @abstractmethod
    def execute(self, task: Task) -> PluginResult:
        """Ejecuta una tarea."""
        pass
