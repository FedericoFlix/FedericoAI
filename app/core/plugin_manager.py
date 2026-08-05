import importlib

import yaml

from app.core.paths import PROJECT_ROOT
from app.core.plugin_manifest import PluginManifest


class PluginManager:
    """Administrador de plugins."""

    def __init__(self) -> None:
        self.plugins: dict[str, PluginManifest] = {}
        self.instances = {}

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

            module = importlib.import_module(f"app.plugins.{manifest.name}.plugin")

            for obj in module.__dict__.values():
                if isinstance(obj, type) and obj.__name__.endswith("Plugin"):
                    self.instances[manifest.name] = obj()
                    break

            print(f"✓ {manifest.name} {manifest.version}")

    def count(self) -> int:
        return len(self.plugins)

    def get(self, name):
        return self.instances.get(str(name))
