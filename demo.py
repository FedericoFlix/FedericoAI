from app.core.plugin_manager import PluginManager
from app.core.router import Router
from app.domain.enums import TaskAction
from app.domain.task import Task


def main():
    manager = PluginManager()
    manager.initialize()

    router = Router(manager)

    task = Task(
        action=TaskAction.COTIZAR,
        source="mail",
        payload={
            "cliente": "Empresa Demo",
            "producto": "Caño PVC",
            "cantidad": 20,
        },
    )

    result = router.dispatch(task)

    print()
    print("Resultado")
    print("--------------------")
    print(result.success)
    print(result.message)
    print(result.data)


if __name__ == "__main__":
    main()
