# FedericoAI

Asistente IA modular con arquitectura de plugins.

## v0.8.0 — Base híbrida Odoo MCP + JSON-2

Se incorpora el cliente del servidor MCP nativo de Odoo 20 y se conserva la integración JSON-2 existente.

- **MCP:** descubrimiento dinámico e invocación de herramientas expuestas por Odoo.
- **JSON-2:** se mantiene como conexión especializada del cotizador y para las reglas de negocio determinísticas.
- **Agente IA:** `Agent.process_ai()` utiliza OpenAI tool-calling para interpretar instrucciones en lenguaje natural.
- **Aprobaciones:** las herramientas MCP sin `readOnlyHint=true` quedan bloqueadas hasta una aprobación explícita. Las aprobaciones pendientes vencen a los 10 minutos.
- **Compatibilidad:** `Agent.process()` y los plugins `cotizar`, `mail` y `whatsapp` se conservan.

## Configuración

1. Conservá tu archivo `.env` actual. El actualizador no lo reemplaza.
2. Agregá estas variables a `.env`:

```dotenv
ODOO_MCP_URL=https://tu-instancia.odoo.com/mcp
ODOO_MCP_API_KEY=API_KEY_CON_AMBITO_MCP
ODOO_MCP_TIMEOUT=30
ODOO_MCP_SSE_READ_TIMEOUT=300
OPENAI_API_KEY=API_KEY_OPENAI
OPENAI_MODEL=MODELO_DISPONIBLE
```

La API Key MCP debe crearse en Odoo con el ámbito **MCP**. No reutilices automáticamente la API Key JSON-2: ambas conexiones mantienen credenciales separadas. El endpoint MCP es la URL de la base de datos seguida de `/mcp`.

En Odoo, habilitá en Ajustes → Técnico → Acciones de servidor las herramientas que querés exponer mediante MCP. Por defecto Odoo expone herramientas de consulta; las herramientas de escritura deben habilitarse expresamente.

La marca `Readonly Tool` de Odoo se publica como `readOnlyHint`. FedericoAI la utiliza para decidir si puede ejecutar una herramienta sin pedir aprobación; verificá cuidadosamente esa marca en cada acción expuesta. Los permisos del usuario/API Key de Odoo siguen siendo la barrera de autorización del servidor.

## Ejecutar el agente conversacional

Desde PowerShell, en la raíz del proyecto y con el entorno virtual activo:

```powershell
.\.venv\Scripts\Activate.ps1
python agent_console.py
```

Ejemplos:

- `Mostrame las órdenes de compra pendientes de recepción.`
- `Buscá el proveedor que vende el producto ...`
- `Creá un contacto de prueba ...`
- `Necesito cotizar 15 caños PVC 110 mm.`

Cuando el modelo proponga una herramienta que pueda modificar Odoo, la consola muestra el nombre y los argumentos. La operación solo se ejecuta si escribís exactamente `APROBAR`.

## Arquitectura

```text
Usuario
  ↓ lenguaje natural
Agent (OpenAI tool-calling)
  ↓
Router / Plugins
  ├── cotizar → QuotationService → OdooService → JSON-2
  └── odoo → OdooMCPClient → Odoo /mcp (Streamable HTTP)
```

El cliente MCP de esta versión utiliza el SDK Python `mcp` 1.x; la dependencia queda acotada a `<2.0.0` para mantener la API Streamable HTTP usada por esta implementación.

## Validación

```powershell
python -m compileall app
python -m pytest -q
```

Las pruebas nuevas usan dobles de prueba y no ejecutan operaciones reales en Odoo. La validación de conectividad real requiere completar las credenciales MCP y OpenAI en `.env`.

## Alcance de esta entrega

Esta versión deja operativo el punto de partida del agente conversacional y la capa híbrida. Las herramientas visibles dependen de cuáles estén habilitadas en la instancia Odoo. El refinamiento de permisos por operación, auditoría de acciones y flujos de aprobación específicos por módulo se puede desarrollar sobre esta base sin sustituir los plugins existentes.