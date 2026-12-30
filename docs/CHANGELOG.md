# Historial de cambios

## En desarrollo - v0.9

- Migrado el proveedor del agente de OpenAI a Gemini con `google-genai`.
- Desactivado el instalador histórico `FedericoAI_v0.8_hibrido.ps1` para impedir
  que restaure dependencias y código de OpenAI.
- Retirados los parámetros específicos de OpenAI durante el cambio de proveedor.
- Agregado contexto inicial automático de Odoo.
- Agregada memoria conversacional por sesión.
- Agregada continuidad básica después de aprobar una escritura.
- Agregado cacheo del catálogo MCP por conversación.
- Agregado `reset_conversation()`.
- Agregado manejo amigable de errores de cuota de Gemini.
- Limitado el contexto inicial y la salida de cada llamada para reducir consumo.
- Agregada preparación de solicitudes multiartículo mediante `preparar_compra`.
- Agregadas instrucciones para resolver proveedores y productos antes de crear
  órdenes reales mediante MCP.
- Agregada extracción y almacenamiento temporal de PDFs devueltos por MCP.
- Agregado envío de PDFs por WhatsApp Business Cloud API tras una segunda aprobación.
- Agregado soporte de aprobaciones encadenadas en la consola.
- Agregado rechazo seguro de lotes paralelos que mezclan herramientas de lectura
  y escritura.

## v0.8

- Arquitectura híbrida Odoo MCP + JSON-2.
- Descubrimiento e invocación dinámica de herramientas MCP.
- Aprobación explícita para herramientas que pueden modificar Odoo.
