from pathlib import Path


class PluginManager:
    """Administrador de plugins."""

    def __init__(self) -> None:
        self.plugins: dict[str, object] = {}
        self.plugins_path = Path(__file__).resolve().parents[1] / "plugins"

    def initialize(self) -> None:
        self.plugins_path.mkdir(exist_ok=True)

        print(f"Buscando plugins en: {self.plugins_path}")

    def count(self) -> int:
        return len(self.plugins)
