from app.domain.plugin_result import PluginResult


class Router:
    def __init__(self, plugin_manager):
        self.plugin_manager = plugin_manager

    def dispatch(self, task):
        plugin = self.plugin_manager.get(task.action)

        if plugin is None:
            return PluginResult(
                success=False,
                message=f"No existe el plugin '{task.action}'",
            )

        return plugin.execute(task)
