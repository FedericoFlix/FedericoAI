from dataclasses import dataclass
from pathlib import Path


@dataclass
class PluginManifest:
    """Información descriptiva de un plugin."""

    name: str
    version: str
    author: str
    description: str
    path: Path
    enabled: bool = True
