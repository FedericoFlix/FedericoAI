# Prototipo de interfaz de FedericoAI

Interfaz web independiente con un servidor local liviano y conexión opcional a
Ollama. No requiere paquetes Python adicionales ni descarga de dependencias.

## Probar en Windows

Abrí `index.html` con Edge o Chrome. También podés iniciar un servidor estático
desde esta carpeta:

1. Confirmá que Ollama esté ejecutándose:
   `ollama list`
2. Confirmá que el modelo esté disponible:
   `ollama pull qwen2.5:7b`
3. Desde la raíz del proyecto iniciá:
   `py web_server.py`
4. Visitá `http://127.0.0.1:8765`.

El servidor escucha solamente en este equipo. El modelo puede cambiar con
`OLLAMA_MODEL`, por ejemplo:

```powershell
$env:OLLAMA_MODEL="qwen2.5:3b"
py web_server.py
```

El chat y sus controles son una demostración visual: no envían información, no
consultan el modelo y no ejecutan herramientas. El indicador de memoria y los
datos del resumen son ilustrativos.
