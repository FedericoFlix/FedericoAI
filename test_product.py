from app.services.products.product_service import ProductService

service = ProductService()

product = service.find("PVC 110")

print(product)
