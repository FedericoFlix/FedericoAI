from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path
from uuid import uuid4


class GeneratedDocumentStore:
    """Guarda PDFs devueltos por MCP durante la sesión actual del agente."""

    def __init__(self, max_bytes: int = 50_000_000):
        self.max_bytes = max_bytes
        self._directory = tempfile.TemporaryDirectory(prefix="federicoai-pdf-")
        self._root = Path(self._directory.name)
        self._documents: dict[str, Path] = {}

    def save_pdf(self, data: bytes | str, filename: str = "documento.pdf") -> str:
        if isinstance(data, str):
            try:
                raw = base64.b64decode(data, validate=True)
            except (binascii.Error, ValueError):
                raw = data.encode("utf-8")
        elif isinstance(data, bytes):
            raw = data
        else:
            raise ValueError("El contenido del documento no tiene formato válido.")

        if len(raw) > self.max_bytes:
            raise ValueError("El PDF supera el tamaño máximo permitido para la sesión.")
        if not raw.startswith(b"%PDF-"):
            raise ValueError("El contenido recibido no tiene una firma PDF válida.")

        safe_name = Path(filename).name
        if not safe_name.lower().endswith(".pdf"):
            safe_name = f"{safe_name}.pdf"
        document_id = str(uuid4())
        path = self._root / f"{document_id}-{safe_name}"
        path.write_bytes(raw)
        self._documents[document_id] = path
        return document_id

    def get(self, document_id: str) -> Path | None:
        return self._documents.get(document_id)

    def document_ids(self) -> list[str]:
        return list(self._documents)

    def clear(self):
        self._documents.clear()
        self._directory.cleanup()
