# FedericoAI - Instrucciones para Codex

## Alcance

FedericoAI es un agente conversacional para Odoo con arquitectura híbrida.
Construir sobre el código existente y conservar los plugins actuales.
Los proveedores de IA admitidos son Gemini mediante `google-genai` y Ollama
mediante su API HTTP local.

## Reglas permanentes

- Mantener separadas las integraciones Odoo MCP y JSON-2.
- El cotizador utiliza JSON-2 y permanece sin rediseños salvo indicación explícita.
- Las operaciones MCP que no sean de solo lectura requieren `APROBAR`.
- No ejecutar escrituras, correos o WhatsApp sin autorización explícita.
- No exponer valores de `.env`.
- No realizar commits ni pushes sin autorización del propietario.
- Ejecutar pruebas y compilación después de cada cambio relevante.

## Comandos de validación

```powershell
python -m pytest -q
python -m compileall -q app tests agent_console.py
```

## Estado actual

El agente tiene contexto inicial automático, memoria conversacional en la sesión,
continuidad básica después de una aprobación y catálogo MCP cacheado por conversación.
La persistencia entre procesos todavía no está implementada.
