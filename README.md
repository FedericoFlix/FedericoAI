# FedericoAI

Asistente IA modular con arquitectura híbrida de Odoo MCP y JSON-2.

## Estado actual

La base v0.8 se amplió con proveedores de IA locales o cloud, contexto inicial automático, memoria por sesión,
continuidad después de aprobación, preparación de solicitudes multiartículo y
envío de PDFs por WhatsApp Business Cloud API con aprobación separada.

- **MCP:** descubrimiento dinámico e invocación de herramientas expuestas por Odoo.
- **JSON-2:** se mantiene como conexión especializada del cotizador y para las reglas de negocio determinísticas.
- **Agente IA:** `Agent.process_ai()` usa Ollama local o el SDK oficial de Gemini para interpretar instrucciones y llamar herramientas.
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
AI_PROVIDER=deepseek
DEEPSEEK_API_KEY=API_KEY_DEEPSEEK
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_TIMEOUT=120
WHATSAPP_API_URL=https://graph.facebook.com
WHATSAPP_API_VERSION=VERSION_VIGENTE_DE_GRAPH_API
WHATSAPP_PHONE_NUMBER_ID=ID_DEL_NUMERO_DE_WHATSAPP_BUSINESS
WHATSAPP_ACCESS_TOKEN=TOKEN_DE_WHATSAPP_BUSINESS
WHATSAPP_TIMEOUT=30
```

DeepSeek requiere una cuenta y una API key propia. Su API cloud cobra por uso
y sus límites dependen de la cuenta; no es una opción de uso ilimitado gratuito.
FedericoAI usa sus llamadas a funciones para operar con las herramientas MCP de
Odoo y conserva la aprobación explícita para las escrituras.

Para usar Ollama local en lugar de DeepSeek, cambiá `AI_PROVIDER` y configurá:

```dotenv
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b
OLLAMA_TIMEOUT=180
OLLAMA_CONTEXT_LENGTH=16384
```

Para volver a Gemini, seleccioná `AI_PROVIDER=gemini` y configurá:

```dotenv
GEMINI_API_KEY=API_KEY_GEMINI
GEMINI_MODEL=MODELO_GEMINI_DISPONIBLE
```

Para usar el agente sin cuota de API, instalá [Ollama para Windows](https://ollama.com/download/windows), abrí PowerShell y descargá un modelo local con:

```powershell
ollama pull qwen2.5:7b
ollama list
```

FedericoAI usa Ollama en `http://localhost:11434` cuando `AI_PROVIDER=ollama`.
El modelo `qwen2.5:7b` requiere varios GB de descarga y memoria disponible; el
rendimiento depende del hardware. Ollama debe estar ejecutándose mientras usás el
agente. La inferencia local no tiene cargo por solicitud ni cuota de API. Para volver
a Gemini, cambiá `AI_PROVIDER=gemini` y configurá sus credenciales.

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

El agente puede preparar una solicitud de cotización o una orden de compra desde
una lista de productos y cantidades. Después de crear el documento por MCP, si Odoo
devuelve un PDF como recurso, queda disponible dentro de esa sesión. El envío del
PDF requiere una segunda aprobación y el número del destinatario.

El plugin de WhatsApp usa la secuencia de carga de medios y envío de documento de
WhatsApp Business Cloud API. Configurá una versión vigente de Graph API, el ID del
número y un token válido. El éxito informado corresponde a la aceptación de la API,
no a la confirmación posterior de entrega al teléfono.

## Arquitectura

```text
Usuario
  ↓ lenguaje natural
Agent (Ollama o Gemini function calling)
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

Las pruebas usan dobles locales y no ejecutan operaciones reales en Odoo, Gemini ni WhatsApp. La validación real requiere completar las credenciales Gemini y MCP en `.env`.

## Alcance de esta entrega

Esta versión deja operativo el punto de partida del agente conversacional y la capa híbrida. Las herramientas visibles dependen de cuáles estén habilitadas en la instancia Odoo. El refinamiento de permisos por operación, auditoría de acciones y flujos de aprobación específicos por módulo se puede desarrollar sobre esta base sin sustituir los plugins existentes.
