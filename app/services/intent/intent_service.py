from app.domain.enums import TaskAction


class IntentService:
    """
    Servicio encargado de interpretar mensajes del usuario.
    """

    def analyze(self, message: str):
        text = message.lower()

        if "cotizar" not in text and "cotización" not in text:
            return {
                "success": False,
                "message": "No se pudo identificar la intención",
            }

        return {
            "success": True,
            "action": TaskAction.COTIZAR,
            "producto": self.extract_product(text),
            "cantidad": self.extract_quantity(text),
        }

    def extract_product(self, text: str):
        if "caño pvc" in text or "caños pvc" in text:
            return "Caño PVC 110mm"

        return "Producto desconocido"

    def extract_quantity(self, text: str):
        words = text.split()

        for word in words:
            if word.isdigit():
                return int(word)

        return 1
