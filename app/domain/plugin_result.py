from dataclasses import dataclass


@dataclass
class PluginResult:
    success: bool
    message: str
    data: dict | None = None
