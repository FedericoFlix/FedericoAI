from datetime import datetime

from app.services.odoo.odoo_service import OdooService


class QuotationService:
    def __init__(self):
        self.odoo = OdooService()

    def _prepare_request(self, product, quantity, reason):
        product = product or {}
        suppliers = []

        product_id = product.get("id")

        if product_id:
            result = self.odoo.search_product_suppliers(product_id)

            if not result["success"]:
                return {
                    "success": False,
                    "message": result["message"],
                }

            for supplier_info in result["data"]:
                partner = supplier_info.get("partner_id")

                if not partner:
                    continue

                partner_id = partner[0]

                partner_result = self.odoo.search_read(
                    "res.partner",
                    [["id", "=", partner_id]],
                    [
                        "id",
                        "name",
                        "email",
                        "phone",
                        "street",
                        "city",
                        "vat",
                    ],
                    1,
                )

                if not partner_result["success"]:
                    return {
                        "success": False,
                        "message": partner_result["message"],
                    }

                if not partner_result["data"]:
                    continue

                contact = partner_result["data"][0]

                suppliers.append({
                    "proveedor_id": contact["id"],
                    "razon_social": contact["name"],
                    "email": contact.get("email") or None,
                    "telefono": contact.get("phone") or None,
                    "domicilio": contact.get("street") or None,
                    "localidad": contact.get("city") or None,
                    "cuit": contact.get("vat") or None,
                    "precio_registrado": supplier_info.get("price", 0),
                    "moneda": supplier_info.get("currency_id"),
                    "cantidad_minima": supplier_info.get("min_qty"),
                    "plazo_entrega_dias": supplier_info.get("delay"),
                    "estado": "pendiente_aprobacion",
                })

        quotation_request = {
            "producto": product.get("name"),
            "codigo": product.get("default_code") or None,
            "odoo_id": product_id,
            "cantidad": quantity,
            "estado": (
                "pendiente_aprobacion"
                if suppliers
                else "requiere_seleccion_proveedor"
            ),
            "motivo": reason,
            "solicitudes": suppliers,
        }

        return {
            "success": False,
            "message": (
                "Se prepararon solicitudes individuales para aprobación."
                if suppliers
                else "El producto no tiene proveedores asociados. "
                     "Se requiere seleccionar un proveedor."
            ),
            "quotation_request": quotation_request,
        }

    def create(self, product_name, quantity):
        result = self.odoo.search_products(product_name)

        if not result["success"]:
            return {
                "success": False,
                "message": result["message"],
            }

        products = result["data"]

        if not products:
            return self._prepare_request(
                None,
                quantity,
                "Producto no encontrado en Odoo.",
            )

        if len(products) > 1:
            exact_matches = [
                product
                for product in products
                if product["name"].strip().lower()
                == product_name.strip().lower()
            ]

            if len(exact_matches) == 1:
                product = exact_matches[0]
            else:
                return {
                    "success": False,
                    "message": (
                        "Se encontraron varios productos posibles. "
                        "Es necesario identificar el producto exacto."
                    ),
                }
        else:
            product = products[0]

        price = product.get("standard_price", 0)
        write_date = product.get("write_date")

        if not price or not write_date:
            return self._prepare_request(
                product,
                quantity,
                "Producto sin costo válido registrado en Odoo.",
            )

        updated_at = datetime.strptime(
            write_date,
            "%Y-%m-%d %H:%M:%S",
        )

        age_days = (datetime.now() - updated_at).days

        if age_days > 60:
            return self._prepare_request(
                product,
                quantity,
                f"Costo con {age_days} días de antigüedad.",
            )

        warning = None

        if age_days > 30:
            warning = (
                f"Advertencia: el costo tiene {age_days} días "
                "de antigüedad."
            )

        subtotal = price * quantity

        return {
            "success": True,
            "quotation": {
                "producto": product["name"],
                "codigo": product.get("default_code"),
                "cantidad": quantity,
                "precio_unitario": price,
                "subtotal": subtotal,
                "antiguedad_dias": age_days,
                "advertencia": warning,
            },
        }