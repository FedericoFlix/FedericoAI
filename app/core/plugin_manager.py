from app.core.paths import PROJECT_ROOT


class PluginManager:
    """Administrador de plugins."""

    def __init__(self) -> None:
        self.plugins = {}

        self.plugins_path = PROJECT_ROOT / "app" / "plugins"

    def initialize(self) -> None:
        self.plugins_path.mkdir(exist_ok=True)

        print(f"Buscando plugins en: {self.plugins_path}")

    def count(self) -> int:
        return len(self.plugins)
