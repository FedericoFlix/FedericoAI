# Hoja de ruta

## v0.9.1 - Contexto inicial

Completada. El agente recupera `ai_tool_mcp_retrieve_initial_context` una vez
por conversación cuando la herramienta está publicada por Odoo.

## v0.9.2 - Memoria conversacional

Completada para la sesión activa. Los mensajes y resultados de herramientas se
reutilizan en turnos posteriores.

## v0.9.3 - Continuidad después de aprobación

Implementada para una operación aprobada. El resultado se agrega al historial y
el modelo genera una respuesta final contextualizada.

## v0.9.4 - Capacidades generales y documentos

Implementada en el código local. El catálogo MCP se descubre y cachea por sesión,
se pueden preparar solicitudes multiartículo, las escrituras MCP requieren
`APROBAR`, se reconocen PDFs devueltos por MCP y el agente puede ofrecer el envío
por WhatsApp con una segunda aprobación.

Falta la validación contra las herramientas y respuestas reales de la instancia Odoo,
y el envío real requiere configurar WhatsApp Business Cloud API.
Los lotes de llamadas en paralelo que incluyen escrituras se rechazan completos;
el agente procesa escrituras en pasos secuenciales con una aprobación por operación.

## Próximos trabajos

- Probar conectividad real con la instancia Odoo y Gemini.
- Validar los esquemas reales que crean documentos y devuelven sus PDFs.
- Configurar y probar WhatsApp Business Cloud API con un destinatario de prueba.
- Evaluar persistencia opcional de conversaciones.
