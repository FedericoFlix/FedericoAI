from app.services.products.product_service import ProductService


class QuotationService:
    def __init__(self):
        self.products = ProductService()

    def create(self, product_name, quantity):
        product = self.products.find(product_name)

        if not product:
            return {
                "success": False,
                "message": "Producto no encontrado",
            }

        subtotal = product["precio"] * quantity

        return {
            "success": True,
            "quotation": {
                "producto": product["descripcion"],
                "cantidad": quantity,
                "precio_unitario": product["precio"],
                "subtotal": subtotal,
            },
        }
