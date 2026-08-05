from app.core.agent import Agent
from app.core.plugin_manager import PluginManager
from app.core.router import Router


def main():
    manager = PluginManager()
    manager.initialize()

    router = Router(manager)

    agent = Agent(router)

    result = agent.process("Necesito cotizar 15 caños PVC 110mm")

    print("\nResultado")
    print("--------------------")
    print(result.success)
    print(result.message)
    print(result.data)


if __name__ == "__main__":
    main()
