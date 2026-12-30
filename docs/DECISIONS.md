# Decisiones arquitectónicas

## MCP y JSON-2 permanecen separados

MCP se utiliza para el agente generalista de Odoo. JSON-2 se conserva para el
cotizador y la lógica determinística existente.

## Aprobación basada en `APROBAR`

Las herramientas no marcadas como solo lectura no se ejecutan automáticamente.
FedericoAI muestra la operación y espera la palabra exacta `APROBAR`.

## Memoria en la instancia de `Agent`

La memoria conversacional se mantiene en memoria durante la sesión del agente.
Esto permite avanzar sin introducir todavía una base de datos de conversaciones.
La persistencia entre procesos queda como decisión futura.

## Catálogo MCP cacheado por conversación

El catálogo se descubre una vez y se reutiliza durante la conversación. Se puede
descartar mediante `reset_conversation()` para comenzar una sesión limpia.
