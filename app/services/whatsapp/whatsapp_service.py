from __future__ import annotations

import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv

from app.core.paths import PROJECT_ROOT


class WhatsAppService:
    """Envío de documentos mediante WhatsApp Business Cloud API."""

    def __init__(self):
        load_dotenv(PROJECT_ROOT / ".env")
        self.api_url = os.getenv(
            "WHATSAPP_API_URL", "https://graph.facebook.com"
        ).rstrip("/")
        self.api_version = os.getenv("WHATSAPP_API_VERSION", "")
        self.phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
        self.access_token = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
        self.timeout = float(os.getenv("WHATSAPP_TIMEOUT", "30"))
        self.session = requests.Session()

    @staticmethod
    def normalize_phone(phone: str) -> str:
        value = re.sub(r"[\s().-]", "", str(phone or ""))
        if value.startswith("+"):
            value = value[1:]
        return value

    @classmethod
    def validate_phone(cls, phone: str) -> bool:
        return bool(re.fullmatch(r"[1-9]\d{7,14}", cls.normalize_phone(phone)))

    def _configuration_error(self) -> str | None:
        if not self.phone_number_id or not self.access_token or not self.api_version:
            return (
                "Configuración de WhatsApp incompleta. Definí "
                "WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_ACCESS_TOKEN y "
                "WHATSAPP_API_VERSION."
            )
        return None

    def send_pdf(
        self,
        recipient: str,
        file_path: str,
        caption: str = "",
        approved: bool = False,
    ) -> dict:
        if not approved:
            return {
                "success": True,
                "approval_required": True,
                "message": "El envío de WhatsApp requiere aprobación explícita.",
            }

        configuration_error = self._configuration_error()
        if configuration_error:
            return {"success": False, "message": configuration_error}

        normalized_recipient = self.normalize_phone(recipient)
        if not self.validate_phone(normalized_recipient):
            return {
                "success": False,
                "message": "El destinatario no tiene un teléfono internacional válido.",
            }

        path = Path(file_path)
        if not path.is_file() or path.suffix.lower() != ".pdf":
            return {
                "success": False,
                "message": "El archivo indicado no existe o no es un PDF.",
            }
        try:
            with path.open("rb") as document:
                if document.read(5) != b"%PDF-":
                    return {
                        "success": False,
                        "message": "El archivo no contiene una firma PDF válida.",
                    }
        except OSError:
            return {
                "success": False,
                "message": "No se pudo leer el archivo PDF.",
            }

        headers = {"Authorization": f"Bearer {self.access_token}"}
        version = self.api_version.strip("/")
        media_url = f"{self.api_url}/{version}/{self.phone_number_id}/media"
        message_url = f"{self.api_url}/{version}/{self.phone_number_id}/messages"

        try:
            with path.open("rb") as document:
                media_response = self.session.post(
                    media_url,
                    headers=headers,
                    data={"messaging_product": "whatsapp"},
                    files={
                        "file": (path.name, document, "application/pdf"),
                    },
                    timeout=self.timeout,
                )
            media_response.raise_for_status()
            media_id = media_response.json().get("id")
            if not media_id:
                return {
                    "success": False,
                    "message": "WhatsApp no devolvió el identificador del PDF.",
                }

            message_response = self.session.post(
                message_url,
                headers={**headers, "Content-Type": "application/json"},
                json={
                    "messaging_product": "whatsapp",
                    "to": normalized_recipient,
                    "type": "document",
                    "document": {
                        "id": media_id,
                        "filename": path.name,
                        "caption": caption or "",
                    },
                },
                timeout=self.timeout,
            )
            message_response.raise_for_status()
            response_data = message_response.json()
            messages = response_data.get("messages") or []
            if not any(message.get("id") for message in messages):
                return {
                    "success": False,
                    "message": (
                        "WhatsApp no confirmó la aceptación del mensaje con un "
                        "identificador de envío."
                    ),
                    "data": response_data,
                }
            return {
                "success": True,
                "message": "La API de WhatsApp aceptó el envío del PDF.",
                "data": response_data,
            }
        except requests.exceptions.Timeout:
            return {
                "success": False,
                "message": "Tiempo de espera agotado al enviar el PDF por WhatsApp.",
            }
        except requests.exceptions.HTTPError as error:
            status = error.response.status_code if error.response is not None else "?"
            return {
                "success": False,
                "message": f"WhatsApp devolvió un error HTTP: {status}.",
            }
        except requests.exceptions.RequestException:
            return {
                "success": False,
                "message": "No se pudo conectar con WhatsApp.",
            }
