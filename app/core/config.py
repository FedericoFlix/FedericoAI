import yaml


class Config:
    def __init__(self):
        from app.core.paths import PROJECT_ROOT

        config_file = PROJECT_ROOT / "config.yaml"

        with open(config_file, encoding="utf8") as f:
            self.data = yaml.safe_load(f)

    def get(self):
        return self.data
