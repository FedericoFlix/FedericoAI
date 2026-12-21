import os

import requests
from dotenv import load_dotenv

from app.core.paths import PROJECT_ROOT


class OdooService:
    def __init__(self):
        load_dotenv(PROJECT_ROOT / ".env")

        self.url = os.getenv("ODOO_URL", "").rstrip("/")
        self.api_key = os.getenv("ODOO_API_KEY", "")

        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "FedericoAI/0.7",
        })

    def _request(self, model, method, payload):
        if not self.url or not self.api_key:
            return {
                "success": False,
                "message": "Configuración de Odoo incompleta",
            }

        endpoint = f"{self.url}/json/2/{model}/{method}"

        try:
            response = self.session.post(
                endpoint,
                json=payload,
                timeout=30,
            )

            response.raise_for_status()

            return {
                "success": True,
                "data": response.json(),
            }

        except requests.exceptions.Timeout:
            return {
                "success": False,
                "message": "Tiempo de espera agotado al conectar con Odoo",
            }

        except requests.exceptions.HTTPError as error:
            return {
                "success": False,
                "message": f"Error HTTP de Odoo: {error.response.status_code}",
            }

        except requests.exceptions.RequestException:
            return {
                "success": False,
                "message": "No se pudo establecer conexión con Odoo",
            }

        except ValueError:
            return {
                "success": False,
                "message": "Odoo devolvió una respuesta no válida",
            }

    def search_read(self, model, domain=None, fields=None, limit=10):
        return self._request(
            model,
            "search_read",
            {
                "domain": domain or [],
                "fields": fields or ["id"],
                "limit": limit,
            },
        )
    def search_products(self, search_term, limit=10):
        return self.search_read(
            "product.template",
            [
                "|",
                ["name", "ilike", search_term],
                ["default_code", "ilike", search_term],
            ],
            [
                "id",
                "name",
                "default_code",
                "standard_price",
                "write_date",
                "seller_ids",
                "uom_id",
            ],
            limit,
        )
    def search_product_suppliers(self, product_id, limit=50):
        return self.search_read(
            "product.supplierinfo",
            [["product_tmpl_id", "=", product_id]],
            [
                "id",
                "partner_id",
                "product_id",
                "product_tmpl_id",
                "price",
                "currency_id",
                "min_qty",
                "date_start",
                "date_end",
                "company_id",
                "delay",
                "last_purchase_date",
            ],
            limit,
        )
