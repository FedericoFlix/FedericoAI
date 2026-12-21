from app.core.plugin_manager import PluginManager


def test_plugins_are_discovered():
    manager = PluginManager()

    manager.initialize()

    assert manager.count() == 4

