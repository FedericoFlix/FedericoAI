# Estado del proyecto

## Estado actual

FedericoAI mantiene la arquitectura híbrida MCP + JSON-2 y los cuatro plugins
existentes. El agente puede descubrir herramientas MCP, recuperar contexto inicial,
mantener memoria durante la sesión y continuar después de una aprobación simple.
El agente usa Gemini mediante el SDK `google-genai` y conserva llamadas manuales
a funciones para que FedericoAI gestione sus propias aprobaciones.
También puede normalizar una tabla de productos y cantidades como solicitud de
cotización u orden de compra preliminar, sin escribir en Odoo.
El agente ya está instruido para resolver referencias reales antes de una creación
y detenerse ante cualquier dato faltante.
Un PDF binario devuelto por MCP puede guardarse en la sesión y ofrecerse para envío
por WhatsApp después de una aprobación independiente. La consola admite aprobaciones
encadenadas.

## Validación local

- Pruebas: 30 aprobadas.
- Compilación del código fuente: correcta.
- Ruff en los archivos modificados: correcto.
- El entorno virtual está operativo.

## Limitaciones conocidas

- La memoria se pierde al reiniciar el proceso.
- La conectividad MCP real debe validarse desde una red que resuelva Odoo.
- La integración Gemini requiere una clave de Google AI Studio en `.env` para
  pruebas reales.
- Las escrituras se procesan en turnos secuenciales. Se rechazan los lotes que
  mezclan varias herramientas con una escritura en la misma llamada.
- La creación real de órdenes debe validarse contra los esquemas MCP publicados
  por la instancia Odoo.
- El extractor de PDFs debe comprobarse con el formato exacto que devuelve Odoo
  para las herramientas de reportes disponibles.
- El envío por WhatsApp requiere definir `WHATSAPP_API_VERSION`, `WHATSAPP_PHONE_NUMBER_ID`
  y `WHATSAPP_ACCESS_TOKEN` en `.env`.
- La API de WhatsApp puede aceptar una solicitud de envío antes de que llegue el
  estado de entrega por webhooks, que todavía no están implementados.

## Próxima tarea

Validar desde PowerShell la creación real de una PO, captura de su PDF y envío
de prueba por WhatsApp cuando estén disponibles la cuota, las credenciales y las
herramientas MCP necesarias.
