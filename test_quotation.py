from app.services.quotation.quotation_service import QuotationService

service = QuotationService()

result = service.create("PVC 110", 20)

print(result)
