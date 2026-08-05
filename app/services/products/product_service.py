import yaml

from app.core.paths import PROJECT_ROOT


class ProductService:
    def __init__(self):
        self.file = PROJECT_ROOT / "app" / "data" / "products.yaml"

        self.products = self._load()

    def _load(self):
        with open(self.file, encoding="utf-8") as file:
            data = yaml.safe_load(file)

        return data["products"]

    def find(self, description):
        description = description.lower()

        for product in self.products:
            if description in product["descripcion"].lower():
                return product

        return None
