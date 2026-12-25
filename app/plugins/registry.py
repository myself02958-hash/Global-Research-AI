from __future__ import annotations
from dataclasses import dataclass
from typing import Callable

@dataclass
class PluginInfo:
    plugin_id: str
    name: str
    description: str
    enabled: bool = True

class PluginRegistry:
    """Small extension point; future search/AI/export modules register here."""
    def __init__(self):
        self._plugins: dict[str, tuple[PluginInfo, Callable | None]] = {}

    def register(self, info: PluginInfo, handler: Callable | None = None) -> None:
        if info.plugin_id in self._plugins:
            raise ValueError(f"Plugin already registered: {info.plugin_id}")
        self._plugins[info.plugin_id] = (info, handler)

    def list_plugins(self) -> list[PluginInfo]:
        return [item[0] for item in self._plugins.values()]

    def get_handler(self, plugin_id: str):
        item = self._plugins.get(plugin_id)
        return item[1] if item else None

def build_default_registry() -> PluginRegistry:
    registry = PluginRegistry()
    registry.register(PluginInfo(
        "medical_literature_search",
        "Medical Literature Search",
        "Future module for PubMed, Europe PMC, OpenAlex and other sources.",
        enabled=False
    ))
    registry.register(PluginInfo(
        "document_export",
        "Document Export",
        "Future module for editable DOCX and PDF export.",
        enabled=False
    ))
    return registry
