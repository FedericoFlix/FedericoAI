import yaml

from app.core.paths import PROJECT_ROOT
from app.core.plugin_manifest import PluginManifest


class PluginManager:
    """Administrador de plugins."""

    def __init__(self) -> None:
        self.plugins: dict[str, PluginManifest] = {}

        self.plugins_path = PROJECT_ROOT / "app" / "plugins"

    def initialize(self) -> None:
        self.plugins_path.mkdir(exist_ok=True)

        print(f"Buscando plugins en: {self.plugins_path}")

        self.discover()

    def discover(self) -> None:
        for folder in self.plugins_path.iterdir():
            if not folder.is_dir():
                continue

            manifest_file = folder / "plugin.yaml"

            if not manifest_file.exists():
                continue

            with open(manifest_file, encoding="utf-8") as file:
                data = yaml.safe_load(file)

            manifest = PluginManifest(
                name=data["name"],
                version=data["version"],
                author=data["author"],
                description=data["description"],
                path=folder,
                enabled=data.get("enabled", True),
            )

            self.plugins[manifest.name] = manifest

            print(f"✓ {manifest.name} {manifest.version}")

    def count(self) -> int:
        return len(self.plugins)
