# Arquitectura

## Flujo principal

```text
agent_console.py
    -> Agent
        -> Gemini API (google-genai)
        -> Router
            -> PluginManager
                -> odoo
                    -> OdooMCPClient (MCP Streamable HTTP)
                    -> OdooService (JSON-2)
                -> PurchaseRequestService (preparación sin escritura)
                -> WhatsAppPlugin -> WhatsAppService
                -> cotizar
                -> mail
                -> whatsapp
```

## Conversación

`Agent` mantiene el historial en `_conversation_messages`. El contexto inicial
de Odoo se recupera una sola vez por conversación y el catálogo MCP se cachea
durante esa conversación. `reset_conversation()` elimina ese estado en memoria.

Gemini se integra mediante `google-genai`, DeepSeek mediante su API de chat
compatible con function calling y Ollama mediante su API HTTP local.
FedericoAI recibe y ejecuta las llamadas después de aplicar sus controles de
aprobación. Para consultas de lectura enviadas a Ollama, solo se exponen las
herramientas MCP marcadas como read-only; las solicitudes de escritura conservan
el catálogo completo y requieren aprobación como antes.

## Seguridad

Las herramientas MCP marcadas como no solo lectura quedan pendientes de aprobación.
La operación se ejecuta únicamente cuando el usuario introduce `APROBAR`.
Las credenciales se cargan desde `.env` y no deben registrarse ni mostrarse.

## Integraciones

Odoo MCP es la integración generalista. Odoo JSON-2 se conserva para el cotizador
y procesos determinísticos existentes.

`PurchaseRequestService` normaliza selecciones tabulares en solicitudes de
cotización u órdenes de compra preliminares. No crea registros en Odoo.

Cuando una herramienta MCP devuelve un recurso PDF, el agente valida el contenido
y lo guarda en un directorio temporal de la sesión. `WhatsAppService` solo envía
una referencia de documento creada por el agente, después de una aprobación
independiente. Al reiniciar la conversación se eliminan los PDFs temporales.
