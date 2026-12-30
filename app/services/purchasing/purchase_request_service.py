from __future__ import annotations


class PurchaseRequestService:
    """Prepara solicitudes de compra sin modificar Odoo."""

    ALLOWED_TYPES = {"solicitud_cotizacion", "orden_compra"}

    def prepare(
        self,
        purchase_type: str,
        supplier: str | None,
        items: list[dict],
        notes: str | None = None,
    ) -> dict:
        purchase_type = (purchase_type or "solicitud_cotizacion").strip().lower()
        if purchase_type not in self.ALLOWED_TYPES:
            return {
                "success": False,
                "message": (
                    "El tipo debe ser 'solicitud_cotizacion' u 'orden_compra'."
                ),
            }

        if not isinstance(items, list) or not items:
            return {
                "success": False,
                "message": "La solicitud debe contener al menos un artículo.",
            }

        lines = []
        errors = []
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                errors.append(f"La línea {index} no tiene formato válido.")
                continue

            product = str(
                item.get("producto")
                or item.get("descripcion")
                or item.get("nombre")
                or ""
            ).strip()
            if not product:
                errors.append(f"La línea {index} no tiene producto.")
                continue

            try:
                quantity = float(item.get("cantidad"))
            except (TypeError, ValueError):
                errors.append(f"La línea {index} tiene una cantidad inválida.")
                continue

            if quantity <= 0:
                errors.append(
                    f"La línea {index} debe tener una cantidad mayor que cero."
                )
                continue

            if quantity.is_integer():
                quantity = int(quantity)

            line = {
                "linea": index,
                "producto": product,
                "cantidad": quantity,
            }
            unit = str(item.get("unidad") or "").strip()
            description = str(item.get("detalle") or "").strip()
            if unit:
                line["unidad"] = unit
            if description:
                line["detalle"] = description
            lines.append(line)

        if errors:
            return {
                "success": False,
                "message": "No se pudo preparar la solicitud.",
                "errors": errors,
            }

        supplier = str(supplier or "").strip() or None
        status = "pendiente_aprobacion" if supplier else "requiere_proveedor"
        request = {
            "tipo": purchase_type,
            "proveedor": supplier,
            "estado": status,
            "lineas": lines,
            "cantidad_lineas": len(lines),
            "notas": str(notes or "").strip() or None,
            "modifica_odoo": False,
            "modelo_documento": "purchase.order",
            "modelo_linea": "purchase.order.line",
            "siguiente_paso": (
                "Resolver proveedor y productos en Odoo, revisar líneas y pedir "
                "APROBAR antes de crear el documento."
            ),
        }

        if supplier:
            message = (
                "Se preparó la solicitud. Revisá las líneas antes de crearla "
                "en Odoo."
            )
        else:
            message = (
                "Se prepararon las líneas, pero falta indicar el proveedor "
                "antes de crearla en Odoo."
            )

        return {"success": True, "message": message, "data": request}
