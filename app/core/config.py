from pathlib import Path
import yaml


class Config:

    def __init__(self):

        root = Path(__file__).resolve().parents[2]

        config_file = root / "config.yaml"

        with open(config_file, "r", encoding="utf8") as f:

            self.data = yaml.safe_load(f)

    def get(self):

        return self.data