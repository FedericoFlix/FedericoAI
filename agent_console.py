import asyncio
import json

from app.core.agent import Agent
from app.core.plugin_manager import PluginManager
from app.core.router import Router


def print_result(result):
    print("\nFedericoAI:")
    print(result.get("message", ""))
    if result.get("data") is not None:
        print(json.dumps(result["data"], ensure_ascii=False, indent=2, default=str))


async def main():
    manager = PluginManager()
    manager.initialize()
    agent = Agent(Router(manager))

    print("\nFedericoAI v0.9 — Agente Odoo MCP + JSON-2 + WhatsApp")
    print("Escribí 'salir' para terminar.\n")

    while True:
        try:
            message = input("Vos: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCerrando FedericoAI.")
            break

        if message.lower() in {"salir", "exit", "quit"}:
            break
        if not message:
            continue

        result = await agent.process_ai(message)

        while result.get("status") == "approval_required":
            print("\nOPERACIÓN PENDIENTE DE APROBACIÓN")
            print(f"Herramienta: {result.get('tool_name')}")
            print(f"Descripción: {result.get('description')}")
            print(json.dumps(result.get("arguments", {}), ensure_ascii=False, indent=2))
            confirmation = input(
                "Para ejecutar exactamente esta operación escribí APROBAR: "
            ).strip()

            if confirmation == "APROBAR":
                result = await agent.approve_pending(result["approval_id"])
            else:
                result = {
                    "status": "cancelled",
                    "message": "Operación cancelada. No se ejecutó.",
                }

        print_result(result)
        print()


if __name__ == "__main__":
    asyncio.run(main())
