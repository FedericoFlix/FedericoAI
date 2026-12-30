# Prototipo de interfaz de FedericoAI

Interfaz web estática e independiente, pensada para una futura integración con el
agente existente. No requiere instalar paquetes, descargar modelos ni configurar
credenciales.

## Probar en Windows

Abrí `index.html` con Edge o Chrome. También podés iniciar un servidor estático
desde esta carpeta:

```powershell
py -m http.server 8000
```

Después visitá `http://localhost:8000`.

El chat y sus controles son una demostración visual: no envían información, no
consultan el modelo y no ejecutan herramientas. El indicador de memoria y los
datos del resumen son ilustrativos.
