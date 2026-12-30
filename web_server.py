from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parent
UI_ROOT = PROJECT_ROOT / "ui-prototype"
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "180"))

conversation = [
    {
        "role": "system",
        "content": (
            "Sos FedericoAI, un asistente de trabajo local. Respondé con claridad "
            "en español rioplatense. No afirmes haber ejecutado acciones ni "
            "accedido a datos que no recibiste."
        ),
    }
]


def ollama_request(path: str, payload: dict | None = None) -> dict:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(
        f"{OLLAMA_URL}{path}",
        data=data,
        headers=headers,
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request, timeout=OLLAMA_TIMEOUT) as response:
        return json.load(response)


class FedericoAIHandler(BaseHTTPRequestHandler):
    server_version = "FedericoAI/1.0"

    def _headers(self, status: int = 200, content_type: str = "application/json"):
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def _json(self, status: int, payload: dict):
        self._headers(status)
        self.wfile.write(
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
        )

    def do_OPTIONS(self):
        self._headers(204)

    def do_HEAD(self):
        if self.path.split("?", 1)[0].lstrip("/") in {"", "index.html"}:
            self._headers(200, "text/html")
        else:
            self._headers(404)

    def do_GET(self):
        if self.path == "/api/status":
            self.handle_status()
            return
        self.serve_static()

    def do_POST(self):
        if self.path == "/api/chat":
            self.handle_chat()
            return
        if self.path == "/api/reset":
            global conversation
            conversation = [conversation[0]]
            self._json(200, {"status": "reset"})
            return
        self._json(404, {"status": "error", "message": "Ruta no encontrada."})

    def handle_status(self):
        try:
            result = ollama_request("/api/tags")
            models = [
                model.get("name", "")
                for model in result.get("models", [])
                if model.get("name")
            ]
            available = OLLAMA_MODEL in models
            self._json(
                200,
                {
                    "status": "ready" if available else "model_missing",
                    "provider": "ollama",
                    "model": OLLAMA_MODEL,
                    "models": models,
                },
            )
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            self._json(
                200,
                {
                    "status": "offline",
                    "provider": "ollama",
                    "model": OLLAMA_MODEL,
                    "message": f"No se pudo conectar con Ollama: {error}",
                },
            )

    def handle_chat(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            message = str(body.get("message", "")).strip()
            if not message:
                self._json(400, {"status": "error", "message": "El mensaje está vacío."})
                return

            conversation.append({"role": "user", "content": message})
            result = ollama_request(
                "/api/chat",
                {
                    "model": OLLAMA_MODEL,
                    "messages": conversation,
                    "stream": False,
                    "options": {"num_predict": 2048},
                },
            )
            reply = str((result.get("message") or {}).get("content") or "").strip()
            if not reply:
                raise RuntimeError("Ollama devolvió una respuesta vacía.")

            conversation.append({"role": "assistant", "content": reply})
            self._json(
                200,
                {
                    "status": "completed",
                    "message": reply,
                    "model": OLLAMA_MODEL,
                },
            )
        except json.JSONDecodeError:
            self._json(400, {"status": "error", "message": "JSON inválido."})
        except (HTTPError, URLError, TimeoutError, OSError, RuntimeError) as error:
            if conversation and conversation[-1].get("role") == "user":
                conversation.pop()
            self._json(
                502,
                {
                    "status": "error",
                    "message": f"No se pudo consultar Ollama: {error}",
                },
            )

    def serve_static(self):
        requested = self.path.split("?", 1)[0].lstrip("/")
        if requested in {"", "/"}:
            requested = "index.html"

        relative = Path(requested)
        target = (UI_ROOT / relative).resolve()
        if UI_ROOT.resolve() not in target.parents:
            self._json(403, {"status": "error", "message": "Ruta no permitida."})
            return
        if not target.is_file():
            self._json(404, {"status": "error", "message": "Archivo no encontrado."})
            return

        content_types = {
            ".html": "text/html",
            ".css": "text/css",
            ".js": "text/javascript",
            ".svg": "image/svg+xml",
        }
        content_type = content_types.get(target.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(target.read_bytes())

    def log_message(self, format_string: str, *args):
        print(f"[FedericoAI] {format_string % args}")


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 8765), FedericoAIHandler)
    print("FedericoAI disponible en http://127.0.0.1:8765")
    print(f"Ollama: {OLLAMA_URL}")
    print(f"Modelo: {OLLAMA_MODEL}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
